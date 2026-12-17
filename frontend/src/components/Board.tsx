"use client";

import { useState } from "react";
import { GripVertical, Plus } from "lucide-react";
import type { Lead } from "@/lib/api";
import { fmtCurrency, initials } from "@/lib/format";
import { STAGES } from "@/lib/stages";

interface Props {
  leads: Lead[];
  onSelect: (lead: Lead) => void;
  onMove: (leadId: number, stage: string) => void;
}

export default function Board({ leads, onSelect, onMove }: Props) {
  const [draggingId, setDraggingId] = useState<number | null>(null);
  const [overStage, setOverStage] = useState<string | null>(null);

  function handleDrop(stage: string) {
    if (draggingId !== null) {
      const lead = leads.find((item) => item.id === draggingId);
      if (lead && lead.stage !== stage) onMove(draggingId, stage);
    }
    setDraggingId(null);
    setOverStage(null);
  }

  return (
    <div className="flex gap-3.5 overflow-x-auto pb-4">
      {STAGES.map((stage) => {
        const stageLeads = leads.filter((lead) => lead.stage === stage.key);
        const total = stageLeads.reduce((sum, lead) => sum + Number(lead.estimated_value || 0), 0);

        return (
          <div
            key={stage.key}
            data-testid={`stage-${stage.key}`}
            onDragOver={(event) => {
              event.preventDefault();
              setOverStage(stage.key);
            }}
            onDragLeave={() => setOverStage((current) => (current === stage.key ? null : current))}
            onDrop={() => handleDrop(stage.key)}
            className={`flex w-[272px] shrink-0 flex-col rounded-2xl border bg-white/[0.02] transition-colors ${
              overStage === stage.key
                ? "border-indigo-400/60 bg-indigo-500/[0.06]"
                : "border-white/[0.06]"
            }`}
          >
            <div className={`h-[3px] w-full rounded-t-2xl ${stage.bar}`} />

            <div className="flex items-center justify-between gap-2 px-3.5 pb-1 pt-3">
              <span className="flex min-w-0 items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-300">
                <span className={`h-2 w-2 shrink-0 rounded-full ${stage.dot}`} />
                <span className="truncate">{stage.label}</span>
              </span>
              <span className="shrink-0 rounded-full bg-white/[0.06] px-2 py-0.5 text-[10px] font-medium tabular-nums text-zinc-400">
                {stageLeads.length}
              </span>
            </div>

            <div className="px-3.5 pb-3 text-[11px] tabular-nums text-zinc-500">
              {total > 0 ? fmtCurrency(total) : "No value yet"}
            </div>

            <div className="flex-1 space-y-2 px-2.5 pb-3">
              {stageLeads.map((lead) => (
                <div
                  key={lead.id}
                  draggable
                  onDragStart={() => setDraggingId(lead.id)}
                  onDragEnd={() => {
                    setDraggingId(null);
                    setOverStage(null);
                  }}
                  onClick={() => onSelect(lead)}
                  data-testid={`lead-card-${lead.id}`}
                  data-company={lead.company_name}
                  className={`group cursor-grab rounded-xl border border-white/[0.07] bg-[#111116] p-3 shadow-sm transition-all hover:-translate-y-px hover:border-indigo-400/40 hover:bg-[#14141b] hover:shadow-lg hover:shadow-black/30 active:cursor-grabbing ${
                    draggingId === lead.id ? "opacity-40" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-[13px] font-medium text-zinc-100">
                        {lead.company_name}
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-zinc-400">
                        {lead.contact_name}
                      </div>
                    </div>
                    <GripVertical className="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-700 transition group-hover:text-zinc-500" />
                  </div>

                  <div className="mt-3 flex items-center justify-between gap-2">
                    <span className="text-[13px] font-semibold tabular-nums text-emerald-400">
                      {fmtCurrency(lead.estimated_value)}
                    </span>
                    <span
                      className="flex min-w-0 items-center gap-1.5 text-[11px] text-zinc-500"
                      title={`Owner: ${lead.owner}`}
                    >
                      <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-[8px] font-semibold text-indigo-300">
                        {initials(lead.owner)}
                      </span>
                      <span className="truncate">{lead.owner}</span>
                    </span>
                  </div>

                  <select
                    value={lead.stage}
                    aria-label={`Move ${lead.company_name} to another stage`}
                    onClick={(event) => event.stopPropagation()}
                    onChange={(event) => onMove(lead.id, event.target.value)}
                    className="mt-2.5 w-full cursor-pointer rounded-lg border border-white/[0.06] bg-white/[0.04] px-2 py-1 text-[10px] text-zinc-400 transition hover:border-white/[0.12] hover:text-zinc-200"
                  >
                    {STAGES.map((option) => (
                      <option key={option.key} value={option.key} className="bg-zinc-900">
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              ))}

              {stageLeads.length === 0 && (
                <div
                  className={`flex flex-col items-center gap-1 rounded-xl border border-dashed px-3 py-7 text-center text-[11px] transition ${
                    overStage === stage.key
                      ? "border-indigo-400/50 text-indigo-300"
                      : "border-white/[0.08] text-zinc-600"
                  }`}
                >
                  <Plus className="h-3.5 w-3.5 opacity-60" />
                  Drop a lead here
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
