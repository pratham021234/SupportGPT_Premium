export interface NavLinkItem {
  label: string;
  href: string;
}

export const PRIMARY_NAV_LINKS: readonly NavLinkItem[] = [
  { label: "Features", href: "/features" },
  { label: "Solutions", href: "/solutions" },
  { label: "How It Works", href: "/how-it-works" },
  { label: "Pricing", href: "/pricing" },
  { label: "About", href: "/about" },
  { label: "FAQ", href: "/faq" },
  { label: "Contact", href: "/contact" },
] as const;

export const FOOTER_SECTIONS = {
  product: [
    { label: "Platform Overview", href: "/" },
    { label: "Features", href: "/features" },
    { label: "Solutions", href: "/solutions" },
    { label: "How It Works", href: "/how-it-works" },
    { label: "Pricing", href: "/pricing" },
  ],
  company: [
    { label: "About SupportGPT", href: "/about" },
    { label: "Contact Us", href: "/contact" },
    { label: "Sales Enquiries", href: "/contact?enquiry=sales" },
    { label: "Partnership Enquiries", href: "/contact?enquiry=partnership" },
  ],
  resources: [
    { label: "Frequently Asked Questions", href: "/faq" },
    { label: "AI Reliability & Verification", href: "/how-it-works#verification" },
    { label: "Human Collaboration Model", href: "/features#support-operations" },
    { label: "Create Workspace", href: "/sign-up" },
    { label: "Workspace Sign In", href: "/sign-in" },
  ],
  trust: [
    { label: "Trust & Accountability", href: "/about#principles" },
    { label: "Multi-Tenant Architecture", href: "/features#quality-reliability" },
    { label: "Security & Privacy FAQ", href: "/faq?category=security" },
    { label: "Data & Billing Questions", href: "/faq?category=pricing" },
  ],
} as const;
