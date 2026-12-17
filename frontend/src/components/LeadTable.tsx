"use client";

import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronRight, Inbox } from "lucide-react";
import type { Lead } from "@/lib/api";
import { fmtCurrency, fmtRelative, initials } from "@/lib/format";
import { STAGES, stageMeta } from "@/lib/stages";

interface Props {
  leads: Lead[];
  onSelect: (lead: Lead) => void;
}

type SortKey = "company" | "value" | "updated" | "stage";

export default function LeadTable({ leads, onSelect }: Props) {
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [sortKey, setSortKey] = useState<SortKey>("updated");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const stageCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const lead of leads) counts[lead.stage] = (counts[lead.stage] ?? 0) + 1;
    return counts;
  }, [leads]);

  const rows = useMemo(() => {
    const filtered = stageFilter === "all" ? leads : leads.filter((lead) => lead.stage === stageFilter);
    const sorted = [...filtered].sort((a, b) => {
      let diff = 0;
      if (sortKey === "company") diff = a.company_name.localeCompare(b.company_name);
      else if (sortKey === "value") diff = Number(a.estimated_value) - Number(b.estimated_value);
      else if (sortKey === "updated") diff = new Date(a.updated_at).getTime() - new Date(b.updated_at).getTime();
      else if (sortKey === "stage") {
        const order = (key: string) => STAGES.findIndex((stage) => stage.key === key);
        diff = order(a.stage) - order(b.stage);
      }
      return sortDir === "asc" ? diff : -diff;
    });
    return sorted;
  }, [leads, stageFilter, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortDir((dir) => (dir === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir(key === "company" || key === "stage" ? "asc" : "desc");
    }
  }

  function SortHeader({ label, sort }: { label: string; sort: SortKey }) {
    const active = sortKey === sort;
    const Icon = !active ? ArrowUpDown : sortDir === "asc" ? ArrowUp : ArrowDown;
    return (
      <button
        onClick={() => toggleSort(sort)}
        className={`inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-[0.08em] transition ${
          active ? "text-zinc-200" : "text-zinc-500 hover:text-zinc-300"
        }`}
      >
        {label}
        <Icon className="h-3 w-3" />
      </button>
    );
  }

  return (
    <div className="space-y-3.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          onClick={() => setStageFilter("all")}
          className={`rounded-full px-3 py-1 text-[11px] font-medium transition ${
            stageFilter === "all"
              ? "bg-white/10 text-white ring-1 ring-inset ring-white/15"
              : "bg-white/[0.03] text-zinc-400 hover:bg-white/[0.07] hover:text-zinc-200"
          }`}
        >
          All <span className="ml-0.5 tabular-nums opacity-60">{leads.length}</span>
        </button>
        {STAGES.filter((stage) => (stageCounts[stage.key] ?? 0) > 0 || stageFilter === stage.key).map((stage) => (
          <button
            key={stage.key}
            onClick={() => setStageFilter(stage.key)}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium transition ${
              stageFilter === stage.key
                ? "bg-white/10 text-white ring-1 ring-inset ring-white/15"
                : "bg-white/[0.03] text-zinc-400 hover:bg-white/[0.07] hover:text-zinc-200"
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${stage.dot}`} />
            {stage.label}
            <span className="tabular-nums opacity-60">{stageCounts[stage.key] ?? 0}</span>
          </button>
        ))}
      </div>

      <div className="overflow-hidden rounded-2xl border border-white/[0.06] bg-white/[0.02]">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-left">
            <thead>
              <tr className="border-b border-white/[0.06] bg-white/[0.02]">
                <th className="px-4 py-3">
                  <SortHeader label="Company" sort="company" />
                </th>
                <th className="px-4 py-3">
                  <SortHeader label="Stage" sort="stage" />
                </th>
                <th className="px-4 py-3">
                  <SortHeader label="Value" sort="value" />
                </th>
                <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-500">
                  Owner
                </th>
                <th className="hidden px-4 py-3 text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-500 lg:table-cell">
                  Source
                </th>
                <th className="px-4 py-3">
                  <SortHeader label="Updated" sort="updated" />
                </th>
                <th className="w-10 px-3 py-3" />
              </tr>
            </thead>
            <tbody>
              {rows.map((lead) => {
                const meta = stageMeta(lead.stage);
                return (
                  <tr
                    key={lead.id}
                    tabIndex={0}
                    data-testid={`lead-row-${lead.id}`}
                    data-company={lead.company_name}
                    onClick={() => onSelect(lead)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") onSelect(lead);
                    }}
                    className="group cursor-pointer border-b border-white/[0.04] transition last:border-b-0 hover:bg-white/[0.035]"
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500/15 text-[11px] font-semibold text-indigo-300">
                          {initials(lead.company_name)}
                        </span>
                        <div className="min-w-0">
                          <div className="truncate text-[13px] font-medium text-zinc-100">
                            {lead.company_name}
                          </div>
                          <div className="truncate text-[11px] text-zinc-500">
                            {lead.contact_name} · {lead.contact_email}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-medium ${meta.badge}`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
                        {meta.label}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[13px] font-semibold tabular-nums text-emerald-400">
                      {fmtCurrency(lead.estimated_value)}
                    </td>
                    <td className="px-4 py-3">
                      <span className="flex items-center gap-2 text-xs text-zinc-400">
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/[0.07] text-[9px] font-semibold text-zinc-300">
                          {initials(lead.owner)}
                        </span>
                        <span className="truncate">{lead.owner}</span>
                      </span>
                    </td>
                    <td className="hidden px-4 py-3 lg:table-cell">
                      <span className="rounded-md bg-white/[0.04] px-2 py-0.5 text-[10px] capitalize text-zinc-400">
                        {lead.source || "—"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-500">
                      {fmtRelative(lead.updated_at)}
                    </td>
                    <td className="px-3 py-3 text-right">
                      <ChevronRight className="ml-auto h-4 w-4 text-zinc-700 transition group-hover:translate-x-0.5 group-hover:text-zinc-400" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {rows.length === 0 && (
          <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/[0.04] text-zinc-500">
              <Inbox className="h-4.5 w-4.5" />
            </div>
            <p className="text-sm font-medium text-zinc-300">No leads in this view</p>
            <p className="max-w-xs text-xs text-zinc-500">
              {stageFilter === "all"
                ? "Create a lead or clear the search to see your pipeline here."
                : "Try another stage, or clear the filter to see every lead."}
            </p>
            {stageFilter !== "all" && (
              <button
                onClick={() => setStageFilter("all")}
                className="mt-1 rounded-lg border border-white/[0.08] bg-white/[0.04] px-3 py-1.5 text-xs text-zinc-200 transition hover:bg-white/[0.08]"
              >
                Show all stages
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
