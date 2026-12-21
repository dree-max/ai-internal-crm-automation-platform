"use client";

import { useState } from "react";
import { Eye, EyeOff, KeyRound, Loader2, LogOut, ShieldCheck, X } from "lucide-react";
import { ApiError, api, type User } from "@/lib/api";
import { useFocusTrap } from "@/lib/useFocusTrap";
import { useToast } from "@/components/Toast";
import { isMemorySession } from "@/lib/api";

interface Props {
  user: User;
  onClose: () => void;
  /** The refreshed profile after a successful password change. */
  onPasswordChanged: (user: User) => void;
  /** Called after revoking every session, including this one. */
  onSignedOutEverywhere: () => void;
  onSessionError: (error: unknown) => void;
}

const inputClass =
  "w-full rounded-lg border border-white/[0.1] bg-white/[0.03] px-3 py-2 text-sm text-zinc-100 outline-none transition placeholder:text-zinc-600 focus:border-indigo-400/70 focus:bg-white/[0.05]";

const labelClass = "mb-1.5 block text-[11px] font-medium text-zinc-400";

function PasswordInput({
  id,
  label,
  value,
  onChange,
  placeholder,
  autoComplete,
  autoFocus,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  autoComplete: string;
  autoFocus?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={placeholder}
          autoComplete={autoComplete}
          autoFocus={autoFocus}
          spellCheck={false}
          autoCapitalize="none"
          className={`${inputClass} pr-10`}
        />
        <button
          type="button"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-zinc-500 transition hover:text-zinc-200"
        >
          {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
    </div>
  );
}

export default function AccountModal({
  user,
  onClose,
  onPasswordChanged,
  onSignedOutEverywhere,
  onSessionError,
}: Props) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyAll, setBusyAll] = useState(false);
  const [confirmSignOutAll, setConfirmSignOutAll] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialogRef = useFocusTrap<HTMLFormElement>(true, onClose);
  const toast = useToast();

  const mismatch = confirm.length > 0 && confirm !== next;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mismatch || busy) return;
    setBusy(true);
    setError(null);
    try {
      const session = await api.changePassword(current, next);
      onPasswordChanged(session.user);
      toast.success(
        "Password updated",
        "Other devices were signed out. This session stays connected.",
      );
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onSessionError(err);
        return;
      }
      setError(err instanceof ApiError ? err.message : "Could not update the password.");
    } finally {
      setBusy(false);
    }
  }

  async function signOutEverywhere() {
    if (!confirmSignOutAll) {
      setConfirmSignOutAll(true);
      return;
    }
    setBusyAll(true);
    setError(null);
    try {
      await api.logoutAll();
      onSignedOutEverywhere();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onSessionError(err);
        return;
      }
      setError(err instanceof ApiError ? err.message : "Could not revoke the sessions.");
      setConfirmSignOutAll(false);
    } finally {
      setBusyAll(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Account and security"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <form
        ref={dialogRef}
        tabIndex={-1}
        onSubmit={submit}
        className="animate-scale-in my-6 w-full max-w-md space-y-5 rounded-2xl border border-white/[0.08] bg-[#0f0f15] p-6 shadow-2xl shadow-black/60"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-300">
                <ShieldCheck className="h-4 w-4" />
              </span>
              Account &amp; security
            </h2>
            <p className="mt-1.5 text-xs text-zinc-500">
              Signed in as <span className="text-zinc-300">{user.email}</span> · role{" "}
              <span className="capitalize text-zinc-300">{user.role}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white/[0.06] hover:text-zinc-200"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3">
          <div className="flex items-center gap-2 text-[11px] font-medium text-zinc-300">
            <KeyRound className="h-3.5 w-3.5 text-amber-300" /> Change password
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
            Use at least 8 characters and avoid your name, email or a common password. Changing it
            signs out every other device.
          </p>
        </div>

        <div className="space-y-3">
          <PasswordInput
            id="current-password"
            label="Current password"
            value={current}
            onChange={setCurrent}
            autoComplete="current-password"
            autoFocus
          />
          <PasswordInput
            id="new-password"
            label="New password"
            value={next}
            onChange={setNext}
            placeholder="At least 8 characters"
            autoComplete="new-password"
          />
          <PasswordInput
            id="confirm-password"
            label="Confirm new password"
            value={confirm}
            onChange={setConfirm}
            autoComplete="new-password"
          />
        </div>

        {mismatch && (
          <p className="text-[11px] text-rose-300" role="alert">
            The new passwords do not match.
          </p>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
          >
            {error}
          </div>
        )}

        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3">
          <div className="flex items-center gap-2 text-[11px] font-medium text-zinc-300">
            <LogOut className="h-3.5 w-3.5 text-rose-300" /> Sessions
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
            Lost a laptop or shared a screen? Revoke every signed-in device. You will need to sign
            in again.
          </p>
          <button
            type="button"
            onClick={() => void signOutEverywhere()}
            disabled={busyAll}
            className={`mt-2.5 inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition disabled:opacity-50 ${
              confirmSignOutAll
                ? "border-rose-400/50 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25"
                : "border-white/[0.1] bg-white/[0.04] text-zinc-200 hover:bg-white/[0.08]"
            }`}
          >
            {busyAll && <Loader2 className="h-3 w-3 animate-spin" />}
            {confirmSignOutAll ? "Confirm: sign out everywhere" : "Sign out of all devices"}
          </button>
          {confirmSignOutAll && (
            <button
              type="button"
              onClick={() => setConfirmSignOutAll(false)}
              className="ml-2 text-[11px] text-zinc-500 transition hover:text-zinc-300"
            >
              Cancel
            </button>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-white/[0.08] px-3.5 py-2 text-sm text-zinc-300 transition hover:bg-white/[0.06]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy || !current || !next || !confirm || mismatch}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            Update password
          </button>
        </div>
      </form>
    </div>
  );
}
