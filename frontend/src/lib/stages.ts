export interface StageDef {
  key: string;
  label: string;
  /** Legacy accent (kept for compatibility). */
  accent: string;
  /** Solid dot colour for the stage. */
  dot: string;
  /** Translucent badge styling (bg + text + inset ring). */
  badge: string;
  /** Column top bar / highlight colour. */
  bar: string;
  /** Soft text colour used for subtle accents. */
  text: string;
}

export const STAGES: StageDef[] = [
  {
    key: "new_lead",
    label: "New Lead",
    accent: "border-slate-600",
    dot: "bg-slate-400",
    badge: "bg-slate-500/15 text-slate-300 ring-1 ring-inset ring-slate-400/25",
    bar: "bg-slate-400/70",
    text: "text-slate-300",
  },
  {
    key: "qualified",
    label: "Qualified",
    accent: "border-sky-600",
    dot: "bg-sky-400",
    badge: "bg-sky-500/15 text-sky-300 ring-1 ring-inset ring-sky-400/25",
    bar: "bg-sky-400/80",
    text: "text-sky-300",
  },
  {
    key: "doc_review",
    label: "Doc Review",
    accent: "border-violet-600",
    dot: "bg-violet-400",
    badge: "bg-violet-500/15 text-violet-300 ring-1 ring-inset ring-violet-400/25",
    bar: "bg-violet-400/80",
    text: "text-violet-300",
  },
  {
    key: "proposal_draft",
    label: "Proposal Draft",
    accent: "border-amber-600",
    dot: "bg-amber-400",
    badge: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/25",
    bar: "bg-amber-400/80",
    text: "text-amber-300",
  },
  {
    key: "proposal_sent",
    label: "Proposal Sent",
    accent: "border-indigo-600",
    dot: "bg-indigo-400",
    badge: "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-400/25",
    bar: "bg-indigo-400/80",
    text: "text-indigo-300",
  },
  {
    key: "won",
    label: "Won",
    accent: "border-emerald-600",
    dot: "bg-emerald-400",
    badge: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/25",
    bar: "bg-emerald-400/80",
    text: "text-emerald-300",
  },
  {
    key: "lost",
    label: "Lost",
    accent: "border-rose-700",
    dot: "bg-rose-400",
    badge: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/25",
    bar: "bg-rose-400/70",
    text: "text-rose-300",
  },
];

export const STAGE_LABEL: Record<string, string> = Object.fromEntries(
  STAGES.map((stage) => [stage.key, stage.label]),
);

export const STAGES_BY_KEY: Record<string, StageDef> = Object.fromEntries(
  STAGES.map((stage) => [stage.key, stage]),
);

export function stageMeta(key: string): StageDef {
  return (
    STAGES_BY_KEY[key] ?? {
      key,
      label: key,
      accent: "border-zinc-600",
      dot: "bg-zinc-400",
      badge: "bg-zinc-500/15 text-zinc-300 ring-1 ring-inset ring-zinc-400/25",
      bar: "bg-zinc-400/70",
      text: "text-zinc-300",
    }
  );
}
