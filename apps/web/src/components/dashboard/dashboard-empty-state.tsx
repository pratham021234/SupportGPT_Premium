"use client";

import React from "react";
import Link from "next/link";
import {
  Sparkles,
  BookOpen,
  Bot,
  Users,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";

interface DashboardEmptyStateProps {
  workspaceName: string;
}

export function DashboardEmptyState({ workspaceName }: DashboardEmptyStateProps) {
  const steps = [
    {
      title: "Complete Workspace Setup",
      description: "Define company profile, timezone, and support operating hours.",
      href: "/app/onboarding",
      icon: Sparkles,
      action: "Setup Wizard",
    },
    {
      title: "Index Knowledge Documents",
      description: "Connect documentation, help centers, or FAQs for AI grounding.",
      href: "/app/onboarding/knowledge",
      icon: BookOpen,
      action: "Connect Knowledge",
    },
    {
      title: "Configure AI Resolution Engine",
      description: "Select provider (OpenAI, Anthropic, Gemini) and persona guidelines.",
      href: "/app/onboarding/ai",
      icon: Bot,
      action: "Configure AI",
    },
    {
      title: "Invite Support Specialists",
      description: "Add team members with role-based access for triage and escalations.",
      href: "/app/settings/team",
      icon: Users,
      action: "Manage Team",
    },
  ];

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 shadow-sm">
      <div className="max-w-2xl">
        <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full text-xs font-medium bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/20 mb-3">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>New Workspace Initialized</span>
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white">
          Welcome to {workspaceName || "your workspace"}
        </h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
          Your enterprise tenant is active and isolated. To begin resolving customer inquiries automatically with AI, complete the four essential foundation steps below:
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-6">
        {steps.map((step) => {
          const Icon = step.icon;
          return (
            <div
              key={step.title}
              className="flex flex-col justify-between p-4 rounded-xl border border-slate-100 dark:border-slate-800/80 bg-slate-50/50 dark:bg-slate-950/40 hover:border-indigo-500/30 transition group"
            >
              <div>
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-lg bg-white dark:bg-slate-800 border border-slate-200/80 dark:border-slate-700 text-indigo-600 dark:text-indigo-400 group-hover:scale-105 transition">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                    {step.title}
                  </h3>
                </div>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400 leading-normal">
                  {step.description}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200/60 dark:border-slate-800 flex justify-end">
                <Link
                  href={step.href}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300 transition"
                >
                  <span>{step.action}</span>
                  <ArrowRight className="h-3 w-3 group-hover:translate-x-0.5 transition" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
