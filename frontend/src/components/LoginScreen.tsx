"use client";

import { useState } from "react";
import { Loader2, Lock, Mail, ShieldCheck, User } from "lucide-react";
import { ApiError, api, setToken, type User as ApiUser } from "@/lib/api";

interface Props {
  onAuthenticated: (user: ApiUser) => void;
  initialError?: string | null;
}

export default function LoginScreen({ onAuthenticated, initialError }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(initialError ?? null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "register") {
        await api.register({ email, name, password });
      }
      const session = await api.login(email, password);
      setToken(session.access_token);
      onAuthenticated(session.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-zinc-950 px-4 text-zinc-100">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600/15 ring-1 ring-indigo-500/40">
            <ShieldCheck className="h-5 w-5 text-indigo-400" />
          </div>
          <h1 className="text-lg font-semibold tracking-tight">AI Internal CRM</h1>
          <p className="mt-1 text-xs text-zinc-400">
            Pipeline, document intelligence, proposals and follow-up automation
          </p>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6">
          <div className="mb-5 grid grid-cols-2 gap-1 rounded-lg bg-zinc-950 p-1 text-xs">
            {(["login", "register"] as const).map((value) => (
              <button
                key={value}
                onClick={() => {
                  setMode(value);
                  setError(null);
                }}
                className={`rounded-md py-1.5 font-medium transition ${
                  mode === value ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                {value === "login" ? "Sign in" : "Create account"}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="space-y-3">
            {mode === "register" && (
              <label className="block">
                <span className="mb-1 block text-xs text-zinc-400">Full name</span>
                <div className="flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-950 px-3">
                  <User className="h-3.5 w-3.5 text-zinc-500" />
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full bg-transparent py-2 text-sm outline-none"
                    placeholder="Jane Doe"
                  />
                </div>
              </label>
            )}

            <label className="block">
              <span className="mb-1 block text-xs text-zinc-400">Email</span>
              <div className="flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-950 px-3">
                <Mail className="h-3.5 w-3.5 text-zinc-500" />
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full bg-transparent py-2 text-sm outline-none"
                  placeholder="you@company.com"
                />
              </div>
            </label>

            <label className="block">
              <span className="mb-1 block text-xs text-zinc-400">Password</span>
              <div className="flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-950 px-3">
                <Lock className="h-3.5 w-3.5 text-zinc-500" />
                <input
                  required
                  type="password"
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-transparent py-2 text-sm outline-none"
                  placeholder="At least 8 characters"
                />
              </div>
            </label>

            {error && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-60"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>

          <p className="mt-4 text-center text-[11px] leading-relaxed text-zinc-500">
            {mode === "register"
              ? "The first account created becomes the workspace admin. Later accounts need an admin."
              : "Accounts are created by your workspace admin."}
          </p>
        </div>
      </div>
    </div>
  );
}
