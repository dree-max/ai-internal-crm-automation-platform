/**
 * Full-stack E2E runner.
 *
 * 1. Deletes the previous E2E database/uploads.
 * 2. Starts a tiny local SMTP sink (+ HTTP inspector) so real SMTP delivery is
 *    exercised without external credentials.
 * 3. Starts the backend on an isolated SQLite database.
 * 4. Builds the frontend into `.next-e2e` pointing at that backend, then serves
 *    it on a dedicated port (so the running dev/prod build is untouched).
 * 5. Runs the Playwright suite and tears everything down afterwards.
 *
 * Usage: node e2e/run.mjs [--no-build] [playwright test args...]
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, openSync, rmSync, writeSync, closeSync } from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(here, "..");
const rootDir = path.resolve(frontendDir, "..");
const backendDir = path.join(rootDir, "backend");
const isWin = process.platform === "win32";

const PORTS = { backend: 8010, frontend: 3100, smtp: 2525, smtpInspect: 2526 };
const ADMIN_EMAIL = "admin@e2e.example.com";

const rawArgs = process.argv.slice(2);
const skipBuild = rawArgs.includes("--no-build");
const pwArgs = rawArgs.filter((arg) => arg !== "--no-build");

const tmpDir = path.join(frontendDir, ".e2e-tmp");
rmSync(tmpDir, { recursive: true, force: true });
mkdirSync(tmpDir, { recursive: true });

const dbFile = path.join(backendDir, ".e2e-test.db");
const uploadsDir = path.join(backendDir, ".e2e-uploads");
rmSync(dbFile, { force: true });
rmSync(uploadsDir, { recursive: true, force: true });

const children = [];
let smtpServer;
let inspectServer;
let shuttingDown = false;

function log(name, text) {
  const line = `[e2e:${name}] ${text}\n`;
  process.stdout.write(line);
}

function assertPortFree(port) {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once("error", () => reject(new Error(`Port ${port} is already in use.`)));
    probe.once("listening", () => probe.close(() => resolve()));
    probe.listen(port, "127.0.0.1");
  });
}

async function waitForHttp(url, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "no response";
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
      lastError = `HTTP ${res.status}`;
    } catch (err) {
      lastError = err instanceof Error ? err.message : String(err);
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new Error(`Timed out waiting for ${url} (${lastError})`);
}

function startProcess(name, command, args, options) {
  const outPath = path.join(tmpDir, `${name}.log`);
  const errPath = path.join(tmpDir, `${name}.err.log`);
  const out = existsSync(outPath) ? "a" : "w";
  const fd = openSync(outPath, out);
  const fdErr = openSync(errPath, out);
  const child = spawn(command, args, {
    ...options,
    stdio: ["ignore", fd, fdErr],
    windowsHide: true,
  });
  children.push({ name, child });
  child.on("exit", (code) => {
    if (!shuttingDown && code !== null && code !== 0) log(name, `exited with code ${code}`);
  });
  return child;
}

function killTree(child) {
  if (!child || child.exitCode !== null) return;
  try {
    if (isWin && child.pid) {
      spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      child.kill("SIGTERM");
    }
  } catch {
    /* already gone */
  }
}

function startSmtpSink() {
  const messages = [];
  let loginStep = 0;

  const server = net.createServer((socket) => {
    let buffer = "";
    let dataMode = false;
    let current = { from: "", to: [], data: "" };

    const send = (line) => socket.write(`${line}\r\n`);
    send("220 e2e-smtp.local ESMTP ready");

    socket.on("data", (chunk) => {
      buffer += chunk.toString("utf8");
      for (;;) {
        if (dataMode) {
          const end = buffer.indexOf("\r\n.\r\n");
          if (end === -1) break;
          current.data = buffer.slice(0, end);
          buffer = buffer.slice(end + 5);
          dataMode = false;
          messages.push({
            from: current.from,
            to: [...current.to],
            data: current.data,
            receivedAt: new Date().toISOString(),
          });
          current = { from: "", to: [], data: "" };
          send("250 2.0.0 OK queued");
          continue;
        }
        const idx = buffer.indexOf("\r\n");
        if (idx === -1) break;
        const line = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        const upper = line.trim().toUpperCase();

        if (loginStep === 1) {
          loginStep = 2;
          send("334 UGFzc3dvcmQ6");
          continue;
        }
        if (loginStep === 2) {
          loginStep = 0;
          send("235 2.7.0 Authentication successful");
          continue;
        }

        if (upper.startsWith("EHLO") || upper.startsWith("HELO")) {
          send("250-e2e-smtp.local");
          send("250-AUTH PLAIN LOGIN");
          send("250 OK");
        } else if (upper.startsWith("AUTH PLAIN")) {
          send("235 2.7.0 Authentication successful");
        } else if (upper.startsWith("AUTH LOGIN")) {
          loginStep = 1;
          send("334 VXNlcm5hbWU6");
        } else if (upper.startsWith("MAIL FROM")) {
          current.from = line.slice(line.indexOf(":") + 1).trim().replace(/^<|>$/g, "");
          send("250 OK");
        } else if (upper.startsWith("RCPT TO")) {
          current.to.push(line.slice(line.indexOf(":") + 1).trim().replace(/^<|>$/g, ""));
          send("250 OK");
        } else if (upper === "DATA") {
          dataMode = true;
          send("354 End data with <CR><LF>.<CR><LF>");
        } else if (upper === "QUIT") {
          send("221 Bye");
          socket.end();
        } else if (upper === "RSET" || upper === "NOOP") {
          send("250 OK");
        } else if (!upper) {
          /* ignore blank */
        } else {
          send("250 OK");
        }
      }
    });
    socket.on("error", () => {});
  });

  const inspector = http.createServer((req, res) => {
    if (req.url === "/messages" && req.method === "GET") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify(messages));
      return;
    }
    if (req.url === "/reset" && req.method === "POST") {
      messages.length = 0;
      res.writeHead(204);
      res.end();
      return;
    }
    res.writeHead(404);
    res.end();
  });

  return Promise.all([
    new Promise((resolve, reject) => {
      server.once("error", reject);
      server.listen(PORTS.smtp, "127.0.0.1", resolve);
    }),
    new Promise((resolve, reject) => {
      inspector.once("error", reject);
      inspector.listen(PORTS.smtpInspect, "127.0.0.1", resolve);
    }),
  ]).then(() => {
    smtpServer = server;
    inspectServer = inspector;
  });
}

async function main() {
  for (const port of Object.values(PORTS)) await assertPortFree(port);
  log("run", "starting SMTP sink on ports 2525/2526");
  await startSmtpSink();

  const backendEnv = {
    ...process.env,
    ENVIRONMENT: "development",
    DATABASE_URL: "sqlite:///./.e2e-test.db",
    UPLOAD_DIR: "./.e2e-uploads",
    AUTO_MIGRATE: "true",
    SCHEDULER_ENABLED: "false",
    DISPATCH_INTERVAL_SECONDS: "3600",
    JWT_SECRET: "e2e-secret-key-that-is-long-enough-for-the-test-suite-0123456789",
    AI_PROVIDER: "local",
    OPENAI_API_KEY: "",
    ANTHROPIC_API_KEY: "",
    CORS_ORIGINS: "http://127.0.0.1:3100,http://localhost:3100",
    SMTP_HOST: "127.0.0.1",
    SMTP_PORT: String(PORTS.smtp),
    SMTP_USERNAME: "crm@e2e.example",
    SMTP_PASSWORD: "e2e-smtp-password",
    SMTP_FROM_EMAIL: "E2E CRM <crm@e2e.example>",
    SMTP_USE_TLS: "false",
    EMAIL_WEBHOOK_URL: "",
  };

  const venvPython = isWin
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");
  const python = existsSync(venvPython) ? venvPython : "python";

  log("run", "starting isolated backend on port 8010");
  startProcess(
    "backend",
    python,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(PORTS.backend)],
    { cwd: backendDir, env: backendEnv },
  );
  await waitForHttp(`http://127.0.0.1:${PORTS.backend}/health`, 60_000);

  if (!skipBuild) {
    log("run", "building frontend into .next-e2e (this takes a moment)");
    const build = spawnSync(
      process.execPath,
      [path.join(frontendDir, "node_modules", "next", "dist", "bin", "next"), "build"],
      {
        cwd: frontendDir,
        env: {
          ...process.env,
          NEXT_DIST_DIR: ".next-e2e",
          // Same-origin proxy: the browser talks to Next on 3100 and Next
          // forwards /api to the isolated backend, so cookie auth is exercised
          // exactly as it is in production.
          API_PROXY_TARGET: `http://127.0.0.1:${PORTS.backend}`,
          NEXT_TELEMETRY_DISABLED: "1",
        },
        stdio: "inherit",
      },
    );
    if (build.status !== 0) throw new Error("Frontend build failed");
  }

  log("run", "starting frontend on port 3100");
  startProcess(
    "frontend",
    process.execPath,
    [
      path.join(frontendDir, "node_modules", "next", "dist", "bin", "next"),
      "start",
      "-p",
      String(PORTS.frontend),
      "-H",
      "127.0.0.1",
    ],
    {
      cwd: frontendDir,
      env: {
        ...process.env,
        NEXT_DIST_DIR: ".next-e2e",
        API_PROXY_TARGET: `http://127.0.0.1:${PORTS.backend}`,
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  );
  await waitForHttp(`http://127.0.0.1:${PORTS.frontend}/`, 60_000);

  log("run", "running Playwright suite");
  // Spawn asynchronously (not spawnSync) so this process keeps servicing the
  // SMTP sink and inspector while the tests run.
  const pwStatus = await new Promise((resolve) => {
    const pw = spawn(
      process.execPath,
      [path.join(frontendDir, "node_modules", "@playwright", "test", "cli.js"), "test", ...pwArgs],
      {
        cwd: frontendDir,
        env: {
          ...process.env,
          E2E_BASE_URL: `http://127.0.0.1:${PORTS.frontend}`,
          E2E_API_URL: `http://127.0.0.1:${PORTS.backend}`,
          E2E_SMTP_INSPECT_URL: `http://127.0.0.1:${PORTS.smtpInspect}`,
          E2E_ADMIN_EMAIL: ADMIN_EMAIL,
          PW_TEST_HTML_REPORT_OPEN: "never",
        },
        stdio: "inherit",
        windowsHide: true,
      },
    );
    pw.on("error", () => resolve(1));
    pw.on("close", (code) => resolve(code ?? 1));
  });
  process.exitCode = pwStatus;
}

main()
  .catch((err) => {
    console.error("[e2e:error]", err instanceof Error ? err.message : err);
    process.exitCode = 1;
  })
  .finally(() => {
    shuttingDown = true;
    for (const { child } of children) killTree(child);
    smtpServer?.close();
    inspectServer?.close();
    rmSync(dbFile, { force: true });
    rmSync(uploadsDir, { recursive: true, force: true });
  });
