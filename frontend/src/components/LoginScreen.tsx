"use client";

import { useState } from "react";
import { Eye, EyeOff, FileText, Loader2, Lock, Mail, ShieldCheck, Sparkles, User, Zap } from "lucide-react";
import { ApiError, api, type User as ApiUser } from "@/lib/api";

interface Props {
  onAuthenticated: (user: ApiUser) => void;
  initialError?: string | null;
}

const features = [
  {
    icon: Sparkles,
    title: "AI document processing",
    text: "Upload briefs and RFPs — requirements, goals and gaps are extracted automatically.",
  },
  {
    icon: FileText,
    title: "Proposal drafting",
    text: "Generate, review and send tailored proposals straight from the lead record.",
  },
  {
    icon: Zap,
    title: "Follow-up automation",
    text: "Sequences are scheduled when proposals go out and dispatched on time.",
  },
];

export default function LoginScreen({ onAuthenticated, initialError }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(initialError ?? null);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [capsLock, setCapsLock] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "register") {
        await api.register({ email, name, password });
      }
      // Cookie session: the credential never reaches JavaScript.
      const session = await api.createSession(email, password);
      onAuthenticated(session.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  // Lightweight, local-only strength hint. The authoritative policy check runs
  // on the server, so this never blocks a submit on its own.
  const strength = (() => {
    if (!password) return { score: 0, label: "" };
    let score = 0;
    if (password.length >= 8) score += 1;
    if (password.length >= 12) score += 1;
    if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1;
    if (/\d/.test(password)) score += 1;
    if (/[^A-Za-z0-9]/.test(password)) score += 1;
    if (score <= 1) return { score: 1, label: "Too weak" };
    if (score <= 3) return { score: 2, label: "Getting better" };
    return { score: 3, label: "Strong" };
  })();

  const fieldWrap =
    "flex items-center gap-2.5 rounded-xl border border-white/[0.1] bg-white/[0.03] px-3.5 transition focus-within:border-indigo-400/70 focus-within:bg-white/[0.05]";

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      <aside className="relative hidden w-[46%] max-w-xl flex-col justify-between overflow-hidden border-r border-white/[0.06] bg-[#0c0c12] p-8 md:flex lg:p-10">
        <div className="bg-dot-grid pointer-events-none absolute inset-0 opacity-40" />
        <div className="pointer-events-none absolute -left-24 -top-24 h-80 w-80 rounded-full bg-indigo-600/20 blur-[110px]" />
        <div className="pointer-events-none absolute -bottom-32 -right-16 h-80 w-80 rounded-full bg-emerald-500/10 blur-[110px]" />

        <div className="relative flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-950/50">
            <Sparkles className="h-4.5 w-4.5 text-white" />
          </span>
          <div>
            <div className="text-sm font-semibold tracking-tight">AI Internal CRM</div>
            <div className="text-[11px] text-zinc-500">Automation workspace</div>
          </div>
        </div>

        <div className="relative max-w-md">
          <h2 className="text-3xl font-semibold leading-tight tracking-tight text-zinc-50">
            Your pipeline, documents and follow-ups in one calm workspace.
          </h2>
          <div className="mt-8 space-y-5">
            {features.map((feature) => (
              <div key={feature.title} className="flex items-start gap-3.5">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.04] text-indigo-300">
                  <feature.icon className="h-4 w-4" />
                </span>
                <div>
                  <div className="text-sm font-medium text-zinc-200">{feature.title}</div>
                  <p className="mt-0.5 text-xs leading-relaxed text-zinc-500">{feature.text}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <p className="relative flex items-center gap-1.5 text-[11px] text-zinc-600">
          <ShieldCheck className="h-3.5 w-3.5" /> Runs on your own data — local AI fallback with no keys required.
        </p>
      </aside>

      <main className="flex flex-1 items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md animate-rise">
          <div className="mb-6 flex items-center gap-2.5 md:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-950/50">
              <Sparkles className="h-4.5 w-4.5 text-white" />
            </span>
            <div>
              <div className="text-sm font-semibold tracking-tight">AI Internal CRM</div>
              <div className="text-[11px] text-zinc-500">Automation workspace</div>
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-white/[0.025] p-6 shadow-2xl shadow-black/40 sm:p-7">
            <div className="mb-5">
              <h1 className="text-lg font-semibold tracking-tight">
                {mode === "login" ? "Welcome back" : "Create your workspace"}
              </h1>
              <p className="mt-1 text-xs text-zinc-500">
                {mode === "login"
                  ? "Sign in to pick up where you left off."
                  : "The first account becomes the workspace admin."}
              </p>
            </div>

            <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl bg-white/[0.04] p-1 text-xs">
              {(["login", "register"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  data-testid={`auth-mode-${value}`}
                  aria-pressed={mode === value}
                  onClick={() => {
                    setMode(value);
                    setError(null);
                    setPassword("");
                    setShowPassword(false);
                    setCapsLock(false);
                  }}
                  className={`rounded-lg py-2 font-medium transition ${
                    mode === value
                      ? "bg-white/[0.1] text-white shadow-sm"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  {value === "login" ? "Sign in" : "Create account"}
                </button>
              ))}
            </div>

            <form onSubmit={submit} className="space-y-3.5">
              {mode === "register" && (
                <label className="block">
                  <span className="mb-1.5 block text-xs font-medium text-zinc-400">Full name</span>
                  <div className={fieldWrap}>
                    <User className="h-3.5 w-3.5 text-zinc-500" />
                    <input
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      autoComplete="name"
                      className="w-full bg-transparent py-2.5 text-sm outline-none placeholder:text-zinc-600"
                      placeholder="Jane Doe"
                    />
                  </div>
                </label>
              )}

              <label className="block">
                <span className="mb-1.5 block text-xs font-medium text-zinc-400">Email</span>
                <div className={fieldWrap}>
                  <Mail className="h-3.5 w-3.5 text-zinc-500" />
                  <input
                    required
                    type="email"
                    inputMode="email"
                    autoComplete="email"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full bg-transparent py-2.5 text-sm outline-none placeholder:text-zinc-600"
                    placeholder="you@company.com"
                  />
                </div>
              </label>

              <div className="block">
                <label
                  htmlFor="auth-password"
                  className="mb-1.5 block text-xs font-medium text-zinc-400"
                >
                  Password
                </label>
                <div className={fieldWrap}>
                  <Lock className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  <input
                    id="auth-password"
                    required
                    type={showPassword ? "text" : "password"}
                    minLength={8}
                    maxLength={200}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    onKeyUp={(e) => setCapsLock(e.getModifierState?.("CapsLock") ?? false)}
                    onBlur={() => setCapsLock(false)}
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                    autoCapitalize="none"
                    spellCheck={false}
                    className="w-full bg-transparent py-2.5 text-sm outline-none placeholder:text-zinc-600"
                    placeholder="At least 8 characters"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((current) => !current)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                    className="-mr-1 shrink-0 rounded-md p-1 text-zinc-500 transition hover:bg-white/[0.06] hover:text-zinc-200"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {capsLock && (
                  <p className="mt-1.5 text-[11px] text-amber-300" role="status">
                    Caps Lock is on.
                  </p>
                )}
                {mode === "register" && password.length > 0 && (
                  <div className="mt-2 flex items-center gap-2">
                    <div className="flex flex-1 gap-1" aria-hidden="true">
                      {[1, 2, 3].map((step) => (
                        <span
                          key={step}
                          className={`h-1 flex-1 rounded-full transition ${
                            strength.score >= step
                              ? step === 1
                                ? "bg-rose-400"
                                : step === 2
                                  ? "bg-amber-400"
                                  : "bg-emerald-400"
                              : "bg-white/[0.08]"
                          }`}
                        />
                      ))}
                    </div>
                    <span className="text-[10px] text-zinc-500">{strength.label}</span>
                  </div>
                )}
                {mode === "register" && (
                  <p className="mt-1.5 text-[11px] text-zinc-600">
                    Use 8+ characters and avoid your name, email or a common password.
                  </p>
                )}
              </div>

              {error && (
                <div
                  role="alert"
                  className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200"
                >
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-2.5 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500 disabled:opacity-60"
              >
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                {mode === "login" ? "Sign in" : "Create account"}
              </button>
            </form>

            <p className="mt-5 text-center text-[11px] leading-relaxed text-zinc-500">
              {mode === "register"
                ? "The first account created becomes the workspace admin. Later accounts need an admin."
                : "Accounts are created by your workspace admin."}
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
