export interface StageDef {
  key: string;
  label: string;
  accent: string;
}

export const STAGES: StageDef[] = [
  { key: "new_lead", label: "New Lead", accent: "border-slate-600" },
  { key: "qualified", label: "Qualified", accent: "border-sky-600" },
  { key: "doc_review", label: "Doc Review", accent: "border-violet-600" },
  { key: "proposal_draft", label: "Proposal Draft", accent: "border-amber-600" },
  { key: "proposal_sent", label: "Proposal Sent", accent: "border-indigo-600" },
  { key: "won", label: "Won", accent: "border-emerald-600" },
  { key: "lost", label: "Lost", accent: "border-rose-700" },
];

export const STAGE_LABEL: Record<string, string> = Object.fromEntries(
  STAGES.map((stage) => [stage.key, stage.label]),
);
