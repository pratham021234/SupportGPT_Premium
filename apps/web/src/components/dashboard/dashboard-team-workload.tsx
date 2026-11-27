"use client";

import React from "react";
import Link from "next/link";
import { Users, Mail, ArrowRight, UserCheck } from "lucide-react";
import type { DashboardTeamWorkloadResponse, TeamRoleWorkloadCount } from "@/types/dashboard";

interface DashboardTeamWorkloadProps {
  teamWorkload: DashboardTeamWorkloadResponse | null;
}

export function DashboardTeamWorkload({ teamWorkload }: DashboardTeamWorkloadProps) {
  if (!teamWorkload) {
    return null;
  }

  const {
    active_members_count,
    pending_invitations_count,
    assigned_conversations_count,
    unassigned_conversations_count,
    inbox_operational,
    role_distribution,
    workload_note,
  } = teamWorkload;

  const distribution = role_distribution || [];

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                Team & Role Distribution
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Active seats and role-based permissions
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400 border border-blue-500/20">
            <UserCheck className="h-3.5 w-3.5" />
            <span>{active_members_count ?? 0} Active</span>
          </div>
        </div>

        {/* Role breakdown chips */}
        <div className="space-y-3 mb-4">
          <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
            Role Allocation
          </span>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {distribution.map((role: TeamRoleWorkloadCount) => (
              <div
                key={role.role_slug}
                className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800 flex items-center justify-between"
              >
                <span className="text-xs font-medium capitalize text-slate-700 dark:text-slate-300 truncate pr-1">
                  {role.role_name || role.role_slug}
                </span>
                <span className="text-xs font-bold text-slate-900 dark:text-white px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 shadow-sm border border-slate-200 dark:border-slate-700 shrink-0">
                  {role.member_count}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Live Queue Workload (when Inbox active) */}
        {inbox_operational && (
          <div className="grid grid-cols-2 gap-2 mb-4 text-xs">
            <div className="p-3 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-900/40">
              <div className="text-[11px] text-slate-600 dark:text-slate-400">Open Assigned</div>
              <div className="text-lg font-bold text-slate-900 dark:text-white mt-0.5">
                {assigned_conversations_count ?? 0}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-amber-50/70 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/40">
              <div className="text-[11px] text-slate-600 dark:text-slate-400">Unassigned Queue</div>
              <div className="text-lg font-bold text-slate-900 dark:text-white mt-0.5">
                {unassigned_conversations_count ?? 0}
              </div>
            </div>
          </div>
        )}

        {/* Pending Invites note */}
        <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs mb-4">
          <div className="flex items-center gap-2">
            <Mail className="h-4 w-4 text-amber-500 shrink-0" />
            <span className="text-slate-600 dark:text-slate-400">
              Pending invitations awaiting acceptance:
            </span>
          </div>
          <span className="font-bold text-slate-900 dark:text-white">
            {pending_invitations_count ?? 0}
          </span>
        </div>

        <p className="text-xs text-slate-500 dark:text-slate-400">
          {workload_note || "Agent live queue workloads will be displayed upon activation of the Inbox routing module."}
        </p>
      </div>

      <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
        <span className="text-slate-500 dark:text-slate-400">
          Access control: RBAC Enforced
        </span>
        <Link
          href="/app/settings/team"
          className="inline-flex items-center gap-1 font-medium text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300"
        >
          <span>Manage Team & Roles</span>
          <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
    </div>
  );
}
