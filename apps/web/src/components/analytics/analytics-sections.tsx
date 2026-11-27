"use client";

import React from "react";
import { Download, FileSpreadsheet, ShieldAlert, UserX } from "lucide-react";
import type {
  AnalyticsAgentsResponse,
  AnalyticsAiResponse,
  AnalyticsCapabilities,
  AnalyticsConversationsResponse,
  AnalyticsKnowledgeResponse,
  AnalyticsOverviewResponse,
  AnalyticsPerformanceResponse,
  AnalyticsReportKey,
  AnalyticsSlaResponse,
  AnalyticsTicketsResponse,
} from "@/types/analytics";
import { BreakdownBarList, MultiSeriesBarChart } from "./analytics-charts";
import { AnalyticsKpiGrid } from "./analytics-kpi-grid";

function formatDurationShort(sec: number | null): string {
  if (sec === null) return "—";
  const rounded = Math.round(sec);
  if (rounded < 60) return `${rounded}s`;
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  if (m < 60) return `${m}m ${s}s`;
  const h = Math.floor(m / 60);
  const remM = m % 60;
  return `${h}h ${remM}m`;
}

function NotesBanner({ notes }: { notes: string[] }) {
  if (!notes.length) return null;
  return (
    <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-900 dark:bg-amber-950/20 dark:text-amber-200">
      <ul className="list-disc space-y-0.5 pl-4">
        {notes.map((n, idx) => (
          <li key={idx}>{n}</li>
        ))}
      </ul>
    </div>
  );
}

export function OverviewSection({ data }: { data: AnalyticsOverviewResponse }) {
  const seriesConfigs = [
    ...(data.capabilities.can_view_conversations
      ? [
          {
            key: "conversations",
            label: "Conversations",
            colorClass: "bg-indigo-500 hover:bg-indigo-600",
            dotClass: "bg-indigo-500",
          },
        ]
      : []),
    ...(data.capabilities.can_view_tickets
      ? [
          {
            key: "tickets",
            label: "Tickets",
            colorClass: "bg-sky-500 hover:bg-sky-600",
            dotClass: "bg-sky-500",
          },
        ]
      : []),
    ...(data.capabilities.can_view_ai
      ? [
          {
            key: "ai_support_runs",
            label: "Support AI Runs",
            colorClass: "bg-emerald-500 hover:bg-emerald-600",
            dotClass: "bg-emerald-500",
          },
        ]
      : []),
    ...(data.capabilities.can_view_sla
      ? [
          {
            key: "sla_breaches",
            label: "SLA Breaches",
            colorClass: "bg-rose-500 hover:bg-rose-600",
            dotClass: "bg-rose-500",
          },
        ]
      : []),
  ];

  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_availability_notes} />
      <AnalyticsKpiGrid metrics={data.kpis} previousLabel={data.window.previous_label} />
      {seriesConfigs.length > 0 && (
        <MultiSeriesBarChart
          title="Operational Volume & SLA Trend"
          subtitle={`Bucket granularity: ${data.window.bucket_granularity} (${data.window.timezone})`}
          series={data.volume_series}
          configs={seriesConfigs}
        />
      )}
    </div>
  );
}

export function ConversationsSection({ data }: { data: AnalyticsConversationsResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <MultiSeriesBarChart
        title="Conversation Lifecycle Volume"
        subtitle={`Created, resolved, reopened, and escalated conversations (${data.window.timezone})`}
        series={data.volume_series}
        configs={[
          {
            key: "created",
            label: "Created",
            colorClass: "bg-indigo-500",
            dotClass: "bg-indigo-500",
          },
          {
            key: "resolved",
            label: "Resolved",
            colorClass: "bg-emerald-500",
            dotClass: "bg-emerald-500",
          },
          {
            key: "reopened",
            label: "Reopened",
            colorClass: "bg-amber-500",
            dotClass: "bg-amber-500",
          },
          {
            key: "escalated",
            label: "Escalated",
            colorClass: "bg-rose-500",
            dotClass: "bg-rose-500",
          },
        ]}
      />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <BreakdownBarList title="By Channel" items={data.by_channel} />
        <BreakdownBarList title="By Status" items={data.by_status} accentClass="bg-emerald-500" />
        <BreakdownBarList title="By Priority" items={data.by_priority} accentClass="bg-amber-500" />
        <BreakdownBarList title="Top Conversation Tags" items={data.by_tag} accentClass="bg-sky-500" />
      </div>
    </div>
  );
}

export function PerformanceSection({ data }: { data: AnalyticsPerformanceResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <MultiSeriesBarChart
          title="First Human Response & Resolution Trend (seconds)"
          subtitle="Public human agent replies only (internal notes and AI turns excluded)"
          series={data.trend_series}
          configs={[
            {
              key: "avg_first_human_response_seconds",
              label: "Avg First Human Response (s)",
              colorClass: "bg-indigo-500",
              dotClass: "bg-indigo-500",
            },
            {
              key: "avg_resolution_seconds",
              label: "Avg Resolution Time (s)",
              colorClass: "bg-sky-500",
              dotClass: "bg-sky-500",
            },
          ]}
          valueFormatter={(v) => `${Math.round(v)}s`}
        />
        <BreakdownBarList
          title="Active Open / Pending Backlog Age"
          items={data.backlog_age_buckets}
          emptyMessage="Zero open or pending conversations in active queue."
          accentClass="bg-amber-500"
        />
      </div>
    </div>
  );
}

export function SlaSection({ data }: { data: AnalyticsSlaResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <MultiSeriesBarChart
        title="SLA Outcomes & Escalations Trend"
        subtitle="Met targets, breached clocks, active warnings, and triggered escalations"
        series={data.trend_series}
        configs={[
          { key: "met", label: "Met", colorClass: "bg-emerald-500", dotClass: "bg-emerald-500" },
          {
            key: "breached",
            label: "Breached",
            colorClass: "bg-rose-500",
            dotClass: "bg-rose-500",
          },
          {
            key: "warnings",
            label: "Warnings",
            colorClass: "bg-amber-500",
            dotClass: "bg-amber-500",
          },
          {
            key: "escalations",
            label: "Escalations",
            colorClass: "bg-violet-500",
            dotClass: "bg-violet-500",
          },
        ]}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <BreakdownBarList
          title="Breaches by Priority"
          items={data.by_priority}
          emptyMessage="No SLA breaches recorded in selected window."
          accentClass="bg-rose-500"
        />
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3.5 text-sm font-semibold text-slate-900 dark:text-white">
            SLA Compliance by Assigned Agent
          </h3>
          {!data.by_agent.length ? (
            <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
              No SLA execution activity attributed in window.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                    <th className="py-2 font-medium">Agent</th>
                    <th className="py-2 text-right font-medium">Met</th>
                    <th className="py-2 text-right font-medium">Breached</th>
                    <th className="py-2 text-right font-medium">Compliance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.by_agent.map((row) => (
                    <tr key={row.agent_user_id ?? "unassigned"}>
                      <td className="py-2 font-medium text-slate-800 dark:text-slate-200">
                        {row.agent_name}
                      </td>
                      <td className="py-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                        {row.met_count}
                      </td>
                      <td className="py-2 text-right font-mono text-rose-600 dark:text-rose-400">
                        {row.breached_count}
                      </td>
                      <td className="py-2 text-right font-mono text-slate-700 dark:text-slate-300">
                        {row.compliance_rate_percent !== null
                          ? `${row.compliance_rate_percent.toFixed(1)}%`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-3.5 text-sm font-semibold text-slate-900 dark:text-white">
          SLA Policy Breakdown
        </h3>
        {!data.by_policy.length ? (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No SLA policy clocks recorded.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 font-medium">Policy</th>
                  <th className="py-2 text-right font-medium">Started</th>
                  <th className="py-2 text-right font-medium">Active</th>
                  <th className="py-2 text-right font-medium">Warnings</th>
                  <th className="py-2 text-right font-medium">Met</th>
                  <th className="py-2 text-right font-medium">Breached</th>
                  <th className="py-2 text-right font-medium">Compliance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.by_policy.map((row) => (
                  <tr key={row.policy_id ?? row.policy_name}>
                    <td className="py-2 font-medium text-slate-800 dark:text-slate-200">
                      {row.policy_name}
                    </td>
                    <td className="py-2 text-right font-mono">{row.total_clocks}</td>
                    <td className="py-2 text-right font-mono">{row.active_count}</td>
                    <td className="py-2 text-right font-mono text-amber-600 dark:text-amber-400">
                      {row.warning_count}
                    </td>
                    <td className="py-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                      {row.met_count}
                    </td>
                    <td className="py-2 text-right font-mono text-rose-600 dark:text-rose-400">
                      {row.breached_count}
                    </td>
                    <td className="py-2 text-right font-mono font-semibold">
                      {row.compliance_rate_percent !== null
                        ? `${row.compliance_rate_percent.toFixed(1)}%`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function AgentsSection({ data }: { data: AnalyticsAgentsResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-3.5 text-sm font-semibold text-slate-900 dark:text-white">
          Team Member Performance & Workload
        </h3>
        {!data.agents.length ? (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No active team members found for this workspace.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 font-medium">Agent</th>
                  <th className="py-2 text-right font-medium">Open Conv</th>
                  <th className="py-2 text-right font-medium">Resolved Conv</th>
                  <th className="py-2 text-right font-medium">Avg First Resp</th>
                  <th className="py-2 text-right font-medium">Open Tickets</th>
                  <th className="py-2 text-right font-medium">Resolved Tickets</th>
                  <th className="py-2 text-right font-medium">SLA %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.agents.map((ag) => (
                  <tr key={ag.agent_user_id ?? ag.agent_name}>
                    <td className="py-2.5">
                      <div className="font-medium text-slate-900 dark:text-white">
                        {ag.agent_name}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        {ag.role_names.join(", ") || ag.agent_email}
                      </div>
                    </td>
                    <td className="py-2.5 text-right font-mono">{ag.assigned_conversations_open}</td>
                    <td className="py-2.5 text-right font-mono">
                      {ag.conversations_resolved_in_period}
                    </td>
                    <td className="py-2.5 text-right font-mono">
                      {formatDurationShort(ag.first_human_response_avg_seconds)}
                    </td>
                    <td className="py-2.5 text-right font-mono">{ag.open_tickets_assigned}</td>
                    <td className="py-2.5 text-right font-mono">{ag.tickets_resolved_in_period}</td>
                    <td className="py-2.5 text-right font-mono">
                      {ag.sla_compliance_percent !== null
                        ? `${ag.sla_compliance_percent.toFixed(1)}%`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Explicit Unassigned Isolation Summary */}
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2">
            <UserX className="h-4 w-4 text-amber-500" aria-hidden="true" />
            <span className="font-semibold text-slate-800 dark:text-slate-200">
              Unassigned Queue (Isolated from Agent Averages)
            </span>
          </div>
          <div className="flex flex-wrap gap-4 font-mono text-slate-600 dark:text-slate-300">
            <span>Open Conv: {data.unassigned_summary.assigned_conversations_open}</span>
            <span>Open Tickets: {data.unassigned_summary.open_tickets_assigned}</span>
            <span>SLA Breached: {data.unassigned_summary.sla_breached_count}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export function TicketsSection({ data }: { data: AnalyticsTicketsResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <MultiSeriesBarChart
        title="Ticket Creation & Resolution Throughput"
        series={data.volume_series}
        configs={[
          { key: "created", label: "Created", colorClass: "bg-indigo-500", dotClass: "bg-indigo-500" },
          {
            key: "resolved",
            label: "Resolved",
            colorClass: "bg-emerald-500",
            dotClass: "bg-emerald-500",
          },
          {
            key: "reopened",
            label: "Reopened",
            colorClass: "bg-amber-500",
            dotClass: "bg-amber-500",
          },
        ]}
      />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <BreakdownBarList title="Tickets by Status" items={data.by_status} />
        <BreakdownBarList title="Tickets by Priority" items={data.by_priority} accentClass="bg-amber-500" />
        <BreakdownBarList title="Tickets by Category" items={data.by_category} accentClass="bg-sky-500" />
        <BreakdownBarList title="Tickets by Source" items={data.by_source} accentClass="bg-emerald-500" />
      </div>
    </div>
  );
}

export function AiSection({ data }: { data: AnalyticsAiResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <MultiSeriesBarChart
        title="Customer Support AI Executions & Guardrail Outcomes"
        subtitle="Widget AI responses vs Inbox reply drafts (onboarding sandbox tests excluded by default)"
        series={data.usage_series}
        configs={[
          {
            key: "widget_runs",
            label: "Widget AI",
            colorClass: "bg-indigo-500",
            dotClass: "bg-indigo-500",
          },
          {
            key: "inbox_draft_runs",
            label: "Inbox Drafts",
            colorClass: "bg-sky-500",
            dotClass: "bg-sky-500",
          },
          {
            key: "refused",
            label: "Refused (Low Evidence)",
            colorClass: "bg-amber-500",
            dotClass: "bg-amber-500",
          },
          {
            key: "escalated",
            label: "Escalated",
            colorClass: "bg-rose-500",
            dotClass: "bg-rose-500",
          },
        ]}
      />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <BreakdownBarList title="Executions by Context" items={data.by_context} />
        <BreakdownBarList
          title="Inbox AI Draft Lifecycle"
          items={data.draft_lifecycle}
          accentClass="bg-emerald-500"
        />
        <BreakdownBarList
          title="Agent Draft Feedback"
          items={data.feedback_breakdown}
          accentClass="bg-sky-500"
        />
        <BreakdownBarList
          title="AI Error Codes"
          items={data.error_breakdown}
          emptyMessage="Zero AI execution errors in window."
          accentClass="bg-rose-500"
        />
      </div>
    </div>
  );
}

export function KnowledgeSection({ data }: { data: AnalyticsKnowledgeResponse }) {
  return (
    <div className="space-y-5">
      <NotesBanner notes={data.data_notes} />
      <AnalyticsKpiGrid metrics={data.metrics} />
      <MultiSeriesBarChart
        title="Knowledge Retrieval Volume & Grounded Match Rate"
        series={data.retrieval_series}
        configs={[
          {
            key: "matched",
            label: "Verified Matches",
            colorClass: "bg-emerald-500",
            dotClass: "bg-emerald-500",
          },
          {
            key: "no_evidence",
            label: "Insufficient Evidence",
            colorClass: "bg-amber-500",
            dotClass: "bg-amber-500",
          },
        ]}
      />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <BreakdownBarList title="Permitted Document States" items={data.document_states} />
        <BreakdownBarList
          title="Permitted Source Types"
          items={data.source_types}
          accentClass="bg-sky-500"
        />
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Permitted Knowledge Collection Coverage
          </h3>
          {data.restricted_collections_excluded_count > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
              <ShieldAlert className="h-3 w-3" aria-hidden="true" />
              {data.restricted_collections_excluded_count} restricted excluded
            </span>
          )}
        </div>
        {!data.collections_coverage.length ? (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No knowledge sources or collections indexed yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th className="py-2 font-medium">Collection</th>
                  <th className="py-2 font-medium">Visibility</th>
                  <th className="py-2 text-right font-medium">Sources</th>
                  <th className="py-2 text-right font-medium">Indexed Docs</th>
                  <th className="py-2 text-right font-medium">Chunks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.collections_coverage.map((c) => (
                  <tr key={c.collection_id ?? c.collection_name}>
                    <td className="py-2 font-medium text-slate-800 dark:text-slate-200">
                      {c.collection_name}
                    </td>
                    <td className="py-2 text-slate-500 dark:text-slate-400">{c.visibility}</td>
                    <td className="py-2 text-right font-mono">{c.source_count}</td>
                    <td className="py-2 text-right font-mono">
                      {c.indexed_document_count} / {c.document_count}
                    </td>
                    <td className="py-2 text-right font-mono">{c.chunk_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">
          Top Knowledge Gaps (Insufficient Evidence Queries)
        </h3>
        {!data.top_gaps.length ? (
          <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No knowledge gaps detected in permitted retrieval queries.
          </p>
        ) : (
          <div className="space-y-2">
            {data.top_gaps.map((g, idx) => (
              <div
                key={`${g.query_text}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 px-3 py-2 text-xs dark:border-slate-800"
              >
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {g.query_text}
                </span>
                <span className="font-mono text-slate-500 dark:text-slate-400">
                  {g.occurrence_count}x • {g.collection_name ?? "Workspace"}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

const EXPORT_DESCRIPTIONS: {
  key: AnalyticsReportKey;
  title: string;
  description: string;
  permField: keyof AnalyticsCapabilities;
}[] = [
  {
    key: "conversations",
    title: "Conversations Dataset CSV",
    description:
      "Reference codes, channels, statuses, priorities, AI/human flags, response timestamps, and resolution outcomes (excludes internal notes).",
    permField: "can_view_conversations",
  },
  {
    key: "tickets",
    title: "Tickets Dataset CSV",
    description:
      "Ticket codes, subjects, statuses, priorities, categories, assigned agents, reopen counts, and resolution timestamps.",
    permField: "can_view_tickets",
  },
  {
    key: "sla",
    title: "SLA Clocks & Breaches CSV",
    description:
      "Policy names, clock types, cycle numbers, due deadlines, completed timestamps, and breach status.",
    permField: "can_view_sla",
  },
  {
    key: "agents",
    title: "Agent Performance Summary CSV",
    description:
      "Per-agent assigned open load, resolved counts, average first-response timing, SLA compliance, and isolated unassigned totals.",
    permField: "can_view_agents",
  },
  {
    key: "ai",
    title: "Customer Support AI Telemetry CSV",
    description:
      "Widget and inbox AI executions, retrieval outcomes, latency, escalations, and refusals (excludes sandbox tests by default).",
    permField: "can_view_ai",
  },
  {
    key: "knowledge",
    title: "Knowledge Coverage & Gaps CSV",
    description:
      "Permitted collection indexing coverage and insufficient-evidence search queries respecting collection ACLs.",
    permField: "can_view_knowledge",
  },
];

export function ExportsSection({
  capabilities,
  onExport,
}: {
  capabilities: AnalyticsCapabilities;
  onExport: (report: AnalyticsReportKey) => void;
}) {
  if (!capabilities.can_export) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
        <ShieldAlert className="mx-auto mb-2 h-6 w-6 text-amber-500" aria-hidden="true" />
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
          CSV Export Permission Required
        </h3>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Your current role can inspect analytics dashboards but requires{" "}
          <code>analytics.export</code> to download CSV datasets.
        </p>
      </div>
    );
  }

  const permittedExports = EXPORT_DESCRIPTIONS.filter((e) => capabilities[e.permField]);

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {permittedExports.map((item) => (
        <div
          key={item.key}
          className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <div>
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-indigo-500" aria-hidden="true" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                {item.title}
              </h3>
            </div>
            <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">{item.description}</p>
          </div>
          <div className="mt-4">
            <button
              type="button"
              onClick={() => onExport(item.key)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 transition"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Download {item.key} CSV
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
