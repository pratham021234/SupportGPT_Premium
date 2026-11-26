export interface FeatureItem {
  title: string;
  description: string;
  status: "Foundation Ready" | "Planned Module";
}

export interface FeatureGroup {
  id: string;
  eyebrow: string;
  title: string;
  summary: string;
  items: readonly FeatureItem[];
}

export const FEATURE_GROUPS: readonly FeatureGroup[] = [
  {
    id: "ai-support",
    eyebrow: "01 · AI-Powered Support",
    title: "Conversations anchored in verified knowledge",
    summary:
      "Deliver direct customer answers backed by retrieved source passages, explicit confidence checks, and reliable fallback to your support team.",
    items: [
      {
        title: "Knowledge-grounded conversations",
        description:
          "Responses are synthesized strictly from indexed organizational knowledge bases rather than unconstrained model priors.",
        status: "Planned Module",
      },
      {
        title: "Context-aware answers",
        description:
          "Maintains conversation history, customer plan context, and active ticket metadata across multi-turn resolutions.",
        status: "Planned Module",
      },
      {
        title: "Source citations",
        description:
          "Attaches section-level document references so both customers and human reviewers can inspect the exact origin of every claim.",
        status: "Planned Module",
      },
      {
        title: "AI confidence & verification",
        description:
          "Evaluates whether retrieved passages genuinely substantiate the generated response before releasing it to a customer.",
        status: "Foundation Ready",
      },
      {
        title: "Seamless human handoff",
        description:
          "Escalates low-confidence, policy-sensitive, or complex issues to specialized human queues with complete structured context.",
        status: "Planned Module",
      },
    ],
  },
  {
    id: "knowledge-intelligence",
    eyebrow: "02 · Knowledge Intelligence",
    title: "Curate, inspect, and govern every source of truth",
    summary:
      "Keep product documentation, policy manuals, and help articles accurate across tenant-partitioned vector collections.",
    items: [
      {
        title: "Document & website ingestion",
        description:
          "Asynchronous Celery ingestion pipelines parse help docs, markdown runbooks, PDFs, and web pages into structured chunks.",
        status: "Foundation Ready",
      },
      {
        title: "Knowledge collections",
        description:
          "Organize content by workspace, product line, or audience visibility inside strictly tenant-isolated Qdrant partitions.",
        status: "Foundation Ready",
      },
      {
        title: "Retrieval playground",
        description:
          "Test hybrid retrieval queries, reranking scores, and prompt behavior before publishing configuration changes.",
        status: "Planned Module",
      },
      {
        title: "Knowledge gap detection",
        description:
          "Surfaces unanswered customer questions and verification failures so documentation teams know exactly what to write next.",
        status: "Planned Module",
      },
      {
        title: "Document versioning",
        description:
          "Track document revisions and trace historical AI answers back to the exact knowledge snapshot active at reply time.",
        status: "Planned Module",
      },
    ],
  },
  {
    id: "support-operations",
    eyebrow: "03 · Support Operations",
    title: "Unified collaboration for human teams and AI agents",
    summary:
      "Give support specialists full visibility into conversations, ticket ownership, customer profiles, and service targets.",
    items: [
      {
        title: "Unified inbox",
        description:
          "Review active AI-handled threads alongside escalated human conversations in one structured operational workspace.",
        status: "Planned Module",
      },
      {
        title: "Ticket management",
        description:
          "Convert complex interactions into trackable tickets with status workflows, priority classification, and audit history.",
        status: "Planned Module",
      },
      {
        title: "Customer profiles",
        description:
          "Surface account context, workspace membership, and prior ticket history alongside every incoming message.",
        status: "Planned Module",
      },
      {
        title: "Team assignment & routing",
        description:
          "Route escalated tickets to specialized teams using topic classification, workload rules, and role permissions.",
        status: "Planned Module",
      },
      {
        title: "SLA management",
        description:
          "Configure response and resolution targets per workspace tier with escalation alerts when deadlines approach.",
        status: "Planned Module",
      },
    ],
  },
  {
    id: "quality-reliability",
    eyebrow: "04 · AI Quality & Reliability",
    title: "Measure, verify, and audit AI behavior continuously",
    summary:
      "Move beyond black-box deployment with claim-level verification, regression evaluations, and structured failure investigations.",
    items: [
      {
        title: "Response verification",
        description:
          "Cross-checks generated statements against retrieved evidence through dedicated verification boundaries before delivery.",
        status: "Foundation Ready",
      },
      {
        title: "AI evaluations",
        description:
          "Run systematic test suites across curated support scenarios whenever prompts, models, or knowledge change.",
        status: "Foundation Ready",
      },
      {
        title: "Quality monitoring",
        description:
          "Observe citation coverage, escalation rates, and confidence distributions across workspaces in real time.",
        status: "Planned Module",
      },
      {
        title: "Failure investigations",
        description:
          "Inspect individual retrieval chunks, verifier verdicts, and provider fallback traces whenever an answer falls short.",
        status: "Planned Module",
      },
      {
        title: "Feedback & improvement workflows",
        description:
          "Capture human reviewer corrections and turn resolved escalations into evaluation test cases and knowledge updates.",
        status: "Planned Module",
      },
    ],
  },
  {
    id: "automation-integrations",
    eyebrow: "05 · Automation & Integrations",
    title: "Execute controlled actions with human governance",
    summary:
      "Bridge customer support conversations with downstream business systems without sacrificing backend security or oversight.",
    items: [
      {
        title: "Workflow automation",
        description:
          "Orchestrate multi-step triage, categorization, and enrichment pipelines via background workers and state graphs.",
        status: "Foundation Ready",
      },
      {
        title: "AI action proposals",
        description:
          "Allow AI agents to propose structured tool calls—such as refunds or status updates—without blind execution.",
        status: "Planned Module",
      },
      {
        title: "Approval workflows",
        description:
          "Require explicit human authorization and role-verified permissions before sensitive account mutations execute.",
        status: "Planned Module",
      },
      {
        title: "Developer APIs",
        description:
          "Versioned REST endpoints under /api/v1 built with strict Pydantic schemas, RBAC enforcement, and structured tracing.",
        status: "Foundation Ready",
      },
      {
        title: "Webhook & channel integrations",
        description:
          "Connect external ticketing, CRM, billing, and customer widget channels cleanly behind tenant-scoped boundaries.",
        status: "Planned Module",
      },
    ],
  },
];

export interface SolutionSegment {
  id: string;
  label: string;
  headline: string;
  challenge: string;
  approach: string;
  capabilities: readonly string[];
  benefits: readonly string[];
}

export const SOLUTION_SEGMENTS: readonly SolutionSegment[] = [
  {
    id: "saas",
    label: "SaaS & Technology",
    headline: "Handle technical product questions without sacrificing precision",
    challenge:
      "Rapid product releases constantly invalidate static macros, while generic chatbots invent configuration flags or outdated API instructions.",
    approach:
      "SupportGPT grounds technical answers in versioned documentation and API specs, cites exact sections, and escalates deep debugging tickets with retrieved diagnostic context.",
    capabilities: [
      "Versioned documentation ingestion",
      "Technical citation links",
      "Retrieval playground for prompt testing",
      "Tier-2 engineering escalation summaries",
    ],
    benefits: [
      "Eliminates fabricated API or permission guidance",
      "Shortens back-and-forth during technical onboarding",
      "Surfaces recurring product confusion as knowledge gaps",
    ],
  },
  {
    id: "ecommerce",
    label: "E-Commerce & Online",
    headline: "Automate order and policy enquiries while guarding refunds",
    challenge:
      "High seasonal inquiry volume strains lean teams, yet autonomous bots granting unapproved credits or stating wrong return terms create direct financial loss.",
    approach:
      "Routine shipping, sizing, and policy questions are verified against store guidelines, while refund or exchange adjustments pause behind human-approved action gates.",
    capabilities: [
      "Policy-grounded answers",
      "Approval-gated billing & credit proposals",
      "Peak-volume background queue routing",
      "Customer profile & order ticket context",
    ],
    benefits: [
      "Maintains strict financial control over account credits",
      "Protects human agents for complex fulfillment issues",
      "Delivers consistent answers across catalog & policy updates",
    ],
  },
  {
    id: "financial",
    label: "Financial & Professional",
    headline: "Maintain strict accountability and auditability on every reply",
    challenge:
      "Advisory, fintech, and B2B service firms cannot tolerate unverified claims, ambiguous policy advice, or cross-client data exposure.",
    approach:
      "SupportGPT enforces strict multi-tenant data partitioning, claim-level verification against approved policy manuals, and mandatory human handoff whenever certainty drops.",
    capabilities: [
      "Multi-tenant isolation & RBAC contracts",
      "Evidence verification before response release",
      "Complete citation & approval audit trails",
      "Sensitive action guardrails",
    ],
    benefits: [
      "Prevents unsupported statements on regulated terms",
      "Provides inspectable provenance for supervisory reviews",
      "Separates client workspaces strictly at DB and vector layers",
    ],
  },
  {
    id: "education",
    label: "Education & Learning",
    headline: "Guide learners and administrators across enrollment cycles",
    challenge:
      "Academic calendars, accreditation rules, and platform troubleshooting spike unpredictably around term deadlines and cohort launches.",
    approach:
      "Organize separate knowledge collections for students, instructors, and IT admins so each cohort receives relevant, citation-backed assistance.",
    capabilities: [
      "Scoped knowledge collections",
      "Cohort-aware ticket routing",
      "Knowledge gap reporting during term peaks",
      "Accessible customer help center architecture",
    ],
    benefits: [
      "Keeps policy answers aligned with current term handbooks",
      "Reduces repetitive enrollment-desk backlog",
      "Highlights unclear syllabus or portal instructions quickly",
    ],
  },
  {
    id: "growing-teams",
    label: "Growing Support Teams",
    headline: "Scale support coverage without expanding operational chaos",
    challenge:
      "Growing teams jump between shared inboxes, scattered docs, and disconnected bots—making quality control impossible as ticket volume rises.",
    approach:
      "SupportGPT unifies knowledge management, AI triage, verification, and human ticket workflows inside a single structured foundation.",
    capabilities: [
      "Unified conversation & ticket workspace",
      "Structured human handoff summaries",
      "Feedback loops from resolved tickets",
      "Pre-launch evaluation checks",
    ],
    benefits: [
      "New agents onboard faster with cited knowledge inline",
      "Founders and leads see exactly where AI helps vs. fails",
      "Avoids brittle multi-tool glue scripts",
    ],
  },
  {
    id: "enterprise",
    label: "Enterprise Operations",
    headline: "Govern multi-workspace AI support with rigorous oversight",
    challenge:
      "Global organizations manage multiple brands, regional SLAs, strict role hierarchies, and continuous quality auditing across support divisions.",
    approach:
      "Designed from day one around backend-enforced RBAC, tenant-scoped vector and relational boundaries, provider fallback policies, and evaluation pipelines.",
    capabilities: [
      "Multi-tenant workspace & role governance",
      "Configurable LLM fallback policies",
      "SLA tracking & failure investigations",
      "Approval workflows & API integrations",
    ],
    benefits: [
      "Enforces security and authorization on the backend",
      "Supports gradual, audited AI rollout per department",
      "Eliminates vendor lock-in across model providers",
    ],
  },
];
