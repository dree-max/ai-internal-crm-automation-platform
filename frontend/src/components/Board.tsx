"use client";

import { useState } from "react";
import { GripVertical } from "lucide-react";
import type { Lead } from "@/lib/api";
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
    if (draggingId !== null) onMove(draggingId, stage);
    setDraggingId(null);
    setOverStage(null);
  }

  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
      {STAGES.map((stage) => {
        const stageLeads = leads.filter((lead) => lead.stage === stage.key);
        const total = stageLeads.reduce((sum, lead) => sum + Number(lead.estimated_value || 0), 0);

        return (
          <div
            key={stage.key}
            onDragOver={(event) => {
              event.preventDefault();
              setOverStage(stage.key);
            }}
            onDragLeave={() => setOverStage((current) => (current === stage.key ? null : current))}
            onDrop={() => handleDrop(stage.key)}
            className={`flex min-h-[320px] flex-col rounded-xl border bg-zinc-900/40 p-2.5 transition ${
              overStage === stage.key ? "border-indigo-500 bg-indigo-500/5" : "border-zinc-800"
            }`}
          >
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-300">
                <span className={`h-2 w-2 rounded-full border-2 ${stage.accent}`} />
                {stage.label}
              </span>
              <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-400">
                {stageLeads.length}
              </span>
            </div>

            <div className="mb-2 px-1 text-[10px] text-zinc-500">
              {total > 0 ? `$${total.toLocaleString()}` : "—"}
            </div>

            <div className="flex-1 space-y-2">
              {stageLeads.map((lead) => (
                <div
                  key={lead.id}
                  draggable
                  onDragStart={() => setDraggingId(lead.id)}
                  onDragEnd={() => setDraggingId(null)}
                  onClick={() => onSelect(lead)}
                  className={`group cursor-pointer rounded-lg border border-zinc-800 bg-zinc-900 p-2.5 transition hover:border-indigo-500/60 ${
                    draggingId === lead.id ? "opacity-40" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-1">
                    <div className="min-w-0">
                      <div className="truncate text-[13px] font-medium">{lead.company_name}</div>
                      <div className="truncate text-[11px] text-zinc-400">{lead.contact_name}</div>
                    </div>
                    <GripVertical className="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-700 group-hover:text-zinc-500" />
                  </div>

                  <div className="mt-2 flex items-center justify-between text-[11px]">
                    <span className="font-medium text-emerald-400">
                      ${Number(lead.estimated_value).toLocaleString()}
                    </span>
                    <span className="truncate text-zinc-500">{lead.owner}</span>
                  </div>

                  <select
                    value={lead.stage}
                    onClick={(event) => event.stopPropagation()}
                    onChange={(event) => onMove(lead.id, event.target.value)}
                    className="mt-2 w-full rounded bg-zinc-800 px-1.5 py-1 text-[10px] text-zinc-300 outline-none"
                  >
                    {STAGES.map((option) => (
                      <option key={option.key} value={option.key}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              ))}

              {stageLeads.length === 0 && (
                <div className="rounded-lg border border-dashed border-zinc-800 px-2 py-6 text-center text-[10px] text-zinc-600">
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
