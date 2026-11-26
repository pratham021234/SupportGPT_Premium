"use client";

import { ChevronDown, Search } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { cn } from "@/lib/cn";

export interface FaqEntry {
  id: string;
  category: FaqCategoryId;
  question: string;
  answer: string;
}

export type FaqCategoryId =
  | "getting-started"
  | "ai-knowledge"
  | "customer-support"
  | "human-handoff"
  | "security"
  | "integrations"
  | "pricing";

const FAQ_CATEGORIES: readonly { id: "all" | FaqCategoryId; label: string }[] = [
  { id: "all", label: "All Categories" },
  { id: "getting-started", label: "Getting Started" },
  { id: "ai-knowledge", label: "AI and Knowledge" },
  { id: "customer-support", label: "Customer Support" },
  { id: "human-handoff", label: "Human Handoff" },
  { id: "security", label: "Security and Privacy" },
  { id: "integrations", label: "Integrations" },
  { id: "pricing", label: "Pricing and Billing" },
] as const;

const FAQ_ENTRIES: readonly FaqEntry[] = [
  {
    id: "gs-1",
    category: "getting-started",
    question: "What is SupportGPT and how does it differ from a generic chatbot?",
    answer:
      "SupportGPT is an enterprise AI customer support platform combining knowledge-grounded retrieval, claim-level evidence verification, seamless human handoff, unified ticket management, approval-gated AI actions, and continuous quality monitoring. Unlike standalone chatbots, verification and escalation sit directly in the operational workflow.",
  },
  {
    id: "gs-2",
    category: "getting-started",
    question: "What is currently live versus planned on the platform?",
    answer:
      "The public website, backend API foundation, multi-tenant data and vector integration boundaries, health diagnostics, and contact enquiry persistence are established today. Authenticated dashboards, workspace onboarding, ticketing workflows, and live LLM execution are planned in upcoming platform phases.",
  },
  {
    id: "ak-1",
    category: "ai-knowledge",
    question: "How does SupportGPT prevent unsupported or hallucinated AI answers?",
    answer:
      "Generated drafts pass through a dedicated verification step that checks factual statements against retrieved organizational knowledge passages. When supporting evidence is missing or confidence falls below policy thresholds, SupportGPT withholds speculation and escalates cleanly to human specialists.",
  },
  {
    id: "ak-2",
    category: "ai-knowledge",
    question: "Can SupportGPT cite exact documents so customers and agents can verify replies?",
    answer:
      "Yes. Knowledge retrieval is designed to return section-level source references alongside answers, allowing both end users and human reviewers to inspect the underlying documentation.",
  },
  {
    id: "cs-1",
    category: "customer-support",
    question: "Does SupportGPT replace our helpdesk or work alongside support operations?",
    answer:
      "SupportGPT includes unified conversations, ticket management, customer profiles, team assignment, and SLA tracking while also exposing API and webhook boundaries for external systems—allowing teams to operate cohesively rather than managing disconnected tools.",
  },
  {
    id: "cs-2",
    category: "customer-support",
    question: "How do support leads catch knowledge gaps when customers ask new questions?",
    answer:
      "Escalated threads and low-confidence verification events surface in quality monitoring and knowledge-gap workflows so documentation authors can see precisely which topics lack clear source coverage.",
  },
  {
    id: "hh-1",
    category: "human-handoff",
    question: "What happens when the AI cannot answer a customer’s question confidently?",
    answer:
      "Instead of guessing, SupportGPT triggers a structured human handoff that attaches the conversation transcript, attempted source citations, ticket context, and escalation reason to the appropriate team queue.",
  },
  {
    id: "hh-2",
    category: "human-handoff",
    question: "Can AI execute sensitive actions like refunds or account updates automatically?",
    answer:
      "SupportGPT is designed around human-approved AI actions. Sensitive or state-changing operations are structured as action proposals that wait for explicit authorized operator approval before executing.",
  },
  {
    id: "sec-1",
    category: "security",
    question: "How is customer data isolated across different organizations?",
    answer:
      "SupportGPT enforces strict multi-tenant separation at the backend architecture layer: relational models carry explicit organization boundaries, vector retrieval requires explicit tenant filtering, and authorization decisions never rely on unverified client-supplied tenant IDs.",
  },
  {
    id: "sec-2",
    category: "security",
    question: "What compliance certifications does SupportGPT currently hold?",
    answer:
      "SupportGPT does not claim third-party security certifications at this stage of public preview. Foundational engineering security practices—including backend authorization enforcement, secret redaction in logs, CORS restrictions, and safe error handling—are documented in our engineering security baseline.",
  },
  {
    id: "int-1",
    category: "integrations",
    question: "Are we locked into a single LLM provider?",
    answer:
      "No. The backend defines vendor-neutral AI provider, embedding, reranking, and fallback protocols so organizations can support Gemini and additional configurable model providers without rewriting product logic.",
  },
  {
    id: "int-2",
    category: "integrations",
    question: "Will SupportGPT offer developer APIs and webhooks?",
    answer:
      "Yes. The backend exposes a versioned /api/v1 boundary prepared for authenticated REST endpoints, webhook automation, and customer-facing widget integrations in upcoming releases.",
  },
  {
    id: "pb-1",
    category: "pricing",
    question: "Why are exact prices not listed on the Pricing page yet?",
    answer:
      "Commercial pricing tiers and self-serve billing are not finalized during this preview stage. Rather than inventing placeholder prices or limits, we present our planned Starter, Growth, Business, and Enterprise positioning alongside transparent pricing dimensions and direct sales contact.",
  },
  {
    id: "pb-2",
    category: "pricing",
    question: "How can our team request early access or discuss volume sizing?",
    answer:
      "Submit an enquiry on the Contact page with the Sales or Product enquiry type selected. We will review your operational needs and share launch timeline updates once available.",
  },
];

function isValidCategory(value: string | null): value is FaqCategoryId {
  return FAQ_CATEGORIES.some((cat) => cat.id === value && cat.id !== "all");
}

export function FaqBrowser() {
  const searchParams = useSearchParams();
  const initialParam = searchParams.get("category");
  const initialCategory = isValidCategory(initialParam) ? initialParam : "all";

  const [selectedCategory, setSelectedCategory] = useState<"all" | FaqCategoryId>(initialCategory);
  const [searchQuery, setSearchQuery] = useState("");
  const [openIds, setOpenIds] = useState<string[]>([FAQ_ENTRIES[0]!.id]);

  const filteredFaqs = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return FAQ_ENTRIES.filter((entry) => {
      const matchesCategory = selectedCategory === "all" || entry.category === selectedCategory;
      const matchesQuery =
        query.length === 0 ||
        entry.question.toLowerCase().includes(query) ||
        entry.answer.toLowerCase().includes(query);
      return matchesCategory && matchesQuery;
    });
  }, [selectedCategory, searchQuery]);

  const toggleItem = (id: string) => {
    setOpenIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const expandAll = () => setOpenIds(filteredFaqs.map((entry) => entry.id));
  const collapseAll = () => setOpenIds([]);

  return (
    <div className="space-y-8">
      {/* Search + Category Controls */}
      <div className="shadow-sg-xs space-y-5 rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-ink-muted"
              aria-hidden="true"
            />
            <label htmlFor="faq-search" className="sr-only">
              Search frequently asked questions
            </label>
            <input
              id="faq-search"
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search topics (e.g. verification, handoff, multi-tenant, pricing)..."
              className="h-11 w-full rounded-xl border border-line bg-canvas pr-4 pl-10 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={expandAll}
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-xs font-medium text-ink-secondary transition-colors hover:text-ink"
            >
              Expand all
            </button>
            <button
              type="button"
              onClick={collapseAll}
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-xs font-medium text-ink-secondary transition-colors hover:text-ink"
            >
              Collapse all
            </button>
          </div>
        </div>

        <div role="group" aria-label="Filter FAQ by category" className="flex flex-wrap gap-2">
          {FAQ_CATEGORIES.map((category) => {
            const active = selectedCategory === category.id;
            return (
              <button
                key={category.id}
                type="button"
                aria-pressed={active}
                onClick={() => setSelectedCategory(category.id)}
                className={cn(
                  "rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors",
                  active
                    ? "border-ink bg-ink text-canvas"
                    : "border-line bg-canvas text-ink-secondary hover:border-line-strong hover:text-ink",
                )}
              >
                {category.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Accordion List */}
      {filteredFaqs.length === 0 ? (
        <div className="rounded-2xl border border-line bg-surface p-10 text-center">
          <p className="text-base font-semibold text-ink">No matching questions found</p>
          <p className="mt-1 text-sm text-ink-secondary">
            Try clearing your search term or selecting &ldquo;All Categories&rdquo;.
          </p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setSelectedCategory("all");
            }}
            className="mt-4 rounded-lg border border-line bg-elevated px-4 py-2 text-xs font-semibold text-ink"
          >
            Reset filters
          </button>
        </div>
      ) : (
        <div className="divide-y divide-line rounded-2xl border border-line bg-surface">
          {filteredFaqs.map((entry) => {
            const isOpen = openIds.includes(entry.id);
            const categoryLabel =
              FAQ_CATEGORIES.find((cat) => cat.id === entry.category)?.label ?? entry.category;
            const panelId = `faq-panel-${entry.id}`;
            const buttonId = `faq-button-${entry.id}`;

            return (
              <div key={entry.id} className="px-6 py-5 sm:px-7">
                <h3>
                  <button
                    id={buttonId}
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={panelId}
                    onClick={() => toggleItem(entry.id)}
                    className="flex w-full items-start justify-between gap-4 text-left focus-visible:rounded-lg"
                  >
                    <span className="space-y-1">
                      <span className="block font-mono text-[11px] font-medium text-accent uppercase">
                        {categoryLabel}
                      </span>
                      <span className="block text-base leading-snug font-semibold text-ink">
                        {entry.question}
                      </span>
                    </span>
                    <ChevronDown
                      className={cn(
                        "mt-1 h-5 w-5 shrink-0 text-ink-muted transition-transform duration-200",
                        isOpen && "rotate-180 text-ink",
                      )}
                      aria-hidden="true"
                    />
                  </button>
                </h3>
                <div
                  id={panelId}
                  role="region"
                  aria-labelledby={buttonId}
                  hidden={!isOpen}
                  className="pt-3 pr-8"
                >
                  <p className="text-sm leading-relaxed text-ink-secondary sm:text-[15px]">
                    {entry.answer}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
