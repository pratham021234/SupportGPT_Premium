import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WidgetSettingsView } from "@/components/settings/widget-settings-view";
import { EmbedWidgetApp } from "@/components/widget/embed-widget-app";
import { WidgetFrameClient } from "@/components/widget/widget-frame-client";
import * as apiClientMod from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type {
  WidgetAdminConfigResponse,
  WidgetConversationItem,
  WidgetPublicBootstrap,
} from "@/types/widget";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mockSearchParamsValue),
}));

let mockSearchParamsValue = "";

const BASE_BOOTSTRAP: WidgetPublicBootstrap = {
  widget_id: "wgt_acme_public",
  enabled: true,
  display_name: "Acme Support AI",
  brand_name: "Acme Corp",
  primary_color: "#1B5E4A",
  launcher_position: "bottom_right",
  appearance: "light",
  greeting_message: "Welcome to Acme Support",
  welcome_message: "Ask anything about your account or talk to our team.",
  offline_message: "Our human agents are currently offline. Leave a note for follow-up.",
  assistant_avatar_initial: "A",
  company_logo_url: null,
  welcome_suggestions: ["How do I rotate SAML keys?", "Check billing status"],
  language: "en",
  ai_enabled: true,
  human_handoff_enabled: true,
  ticket_escalation_enabled: true,
  collect_visitor_name: true,
  collect_visitor_email: true,
  require_visitor_email: false,
  is_online: true,
  business_hours_note: null,
};

const ADMIN_USER: UserProfile = {
  id: "user-admin-1",
  full_name: "Alex Rivera",
  email: "alex@acme.example",
  is_email_verified: true,
  status: "active",
  memberships: [
    {
      id: "org-1",
      name: "Acme Corp",
      slug: "acme-corp",
      role: "admin",
      roles: ["admin"],
      role_names: ["Organization Admin"],
      effective_permissions: [
        "widget.read",
        "widget.manage",
        "organization.settings.read",
        "organization.settings.manage",
      ],
      status: "active",
      is_default: true,
    },
  ],
  current_organization: {
    id: "org-1",
    name: "Acme Corp",
    slug: "acme-corp",
    role: "admin",
    roles: ["admin"],
    role_names: ["Organization Admin"],
    effective_permissions: [
      "widget.read",
      "widget.manage",
      "organization.settings.read",
      "organization.settings.manage",
    ],
    status: "active",
    is_default: true,
  },
};

const ADMIN_WIDGET_RESPONSE: WidgetAdminConfigResponse = {
  widget: {
    id: "widget-1",
    public_widget_key: "wgt_acme_public",
    display_name: "Acme Support AI",
    brand_name: "Acme Corp",
    primary_color: "#1B5E4A",
    launcher_position: "bottom_right",
    appearance: "light",
    greeting_message: "Welcome to Acme Support",
    welcome_message: "Ask anything about your account or talk to our team.",
    offline_message: "Our team is offline right now.",
    assistant_avatar_initial: "A",
    company_logo_url: null,
    welcome_suggestions: ["How do I rotate SAML keys?"],
    language: "en",
    enabled: true,
    ai_enabled: true,
    human_handoff_enabled: true,
    ticket_escalation_enabled: true,
    allowed_domains: ["help.acme.example"],
    selected_collection_ids: ["col-public-1"],
    business_hours_calendar_id: "cal-1",
    enforce_business_hours: false,
    collect_visitor_name: true,
    collect_visitor_email: true,
    require_visitor_email: false,
    version: 3,
    updated_at: "2026-11-27T12:00:00Z",
  },
  embed_script_html:
    '<script src="http://localhost:3000/widget.js" data-widget-id="wgt_acme_public" async></script>',
  script_url: "http://localhost:3000/widget.js",
  iframe_url_preview: "http://localhost:3000/widget?widgetId=wgt_acme_public",
  available_collections: [
    {
      id: "col-public-1",
      name: "Public Help Docs",
      slug: "public-help-docs",
      description: "Customer guides",
      document_count: 4,
      is_selected: true,
    },
  ],
  available_calendars: [
    {
      id: "cal-1",
      name: "Standard US Hours",
      timezone: "America/New_York",
      is_default: true,
    },
  ],
  currently_open: true,
  business_hours_note: null,
};

describe("Customer Support Widget UI & Settings Console", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("renders welcome screen, handles suggested questions, displays grounded citations, and hands off to human support", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClientMod, "bootstrapPublicWidget").mockResolvedValue(BASE_BOOTSTRAP);
    vi.spyOn(apiClientMod, "initWidgetSession").mockResolvedValue({
      session_token: "signed-visitor-jwt",
      visitor_id: "vis_test_1",
      expires_at: "2026-12-04T12:00:00Z",
      restored: false,
      visitor: { visitor_id: "vis_test_1", name: null, email: null },
      active_conversation_id: null,
    });
    vi.spyOn(apiClientMod, "fetchWidgetConversations").mockResolvedValue({ items: [] });

    const startedConv: WidgetConversationItem = {
      id: "conv-w-1",
      reference_code: "CONV-0001",
      subject: "How do I rotate SAML keys?",
      status: "open",
      is_escalated: false,
      human_participated: false,
      ai_participated: true,
      ticket_reference_code: null,
      last_message_at: "2026-11-27T12:01:00Z",
      created_at: "2026-11-27T12:01:00Z",
      messages: [
        {
          id: "m-cust-1",
          conversation_id: "conv-w-1",
          message_sequence: 1,
          sender_type: "customer",
          sender_label: "You",
          body: "How do I rotate SAML keys?",
          created_at: "2026-11-27T12:01:00Z",
          citations: [],
          ai_status: null,
          can_request_human: false,
        },
        {
          id: "m-ai-1",
          conversation_id: "conv-w-1",
          message_sequence: 2,
          sender_type: "ai",
          sender_label: "Acme Support AI",
          body: "Rotate your SAML certificate in Workspace Security.",
          created_at: "2026-11-27T12:01:02Z",
          citations: [
            {
              rank: 1,
              title: "SAML Security Guide",
              source_name: "Help Docs",
              section_heading: "Certificate Rotation",
              page_number: 2,
              excerpt: "Upload new X.509 cert prior to expiration.",
            },
          ],
          ai_status: "grounded",
          can_request_human: true,
        },
      ],
    };

    const startSpy = vi.spyOn(apiClientMod, "startWidgetConversation").mockResolvedValue({
      conversation: startedConv,
      customer_message: startedConv.messages[0]!,
      ai_message: startedConv.messages[1]!,
    });

    const handoffSpy = vi.spyOn(apiClientMod, "requestWidgetHandoff").mockResolvedValue({
      ...startedConv,
      is_escalated: true,
      messages: [
        ...startedConv.messages,
        {
          id: "m-sys-1",
          conversation_id: "conv-w-1",
          message_sequence: 3,
          sender_type: "system",
          sender_label: "Support Desk",
          body: "Your request has been transferred to a human support specialist.",
          created_at: "2026-11-27T12:02:00Z",
          citations: [],
          ai_status: null,
          can_request_human: false,
        },
      ],
    });

    render(<EmbedWidgetApp widgetId="wgt_acme_public" hostOrigin="https://acme.com" />);

    expect(await screen.findByText("Welcome to Acme Support")).toBeInTheDocument();
    expect(screen.getByText("How do I rotate SAML keys?")).toBeInTheDocument();

    await user.click(screen.getByText("How do I rotate SAML keys?"));
    await waitFor(() => expect(startSpy).toHaveBeenCalledTimes(1));

    expect(
      await screen.findByText("Rotate your SAML certificate in Workspace Security."),
    ).toBeInTheDocument();
    expect(screen.getByText(/SAML Security Guide/)).toBeInTheDocument();
    expect(window.localStorage.getItem("supportgpt_widget_session:wgt_acme_public")).toBe(
      "signed-visitor-jwt",
    );

    await user.click(screen.getByRole("button", { name: /Talk to a human/i }));
    await waitFor(() => expect(handoffSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByText("Waiting for human support agent")).toBeInTheDocument();
  });

  it("shows offline notice, restores returning sessions, and offers retry when send fails", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem("supportgpt_widget_session:wgt_acme_public", "stored-jwt");

    vi.spyOn(apiClientMod, "bootstrapPublicWidget").mockResolvedValue({
      ...BASE_BOOTSTRAP,
      is_online: false,
      business_hours_note: "Outside business hours (US Hours)",
    });
    const sessionSpy = vi.spyOn(apiClientMod, "initWidgetSession").mockResolvedValue({
      session_token: "stored-jwt",
      visitor_id: "vis_restored",
      expires_at: "2026-12-04T12:00:00Z",
      restored: true,
      visitor: { visitor_id: "vis_restored", name: "Dana", email: "dana@acme.com" },
      active_conversation_id: null,
    });
    vi.spyOn(apiClientMod, "fetchWidgetConversations").mockResolvedValue({ items: [] });
    vi.spyOn(apiClientMod, "startWidgetConversation")
      .mockRejectedValueOnce(new apiClientMod.ApiClientError("Network timeout", 503))
      .mockResolvedValueOnce({
        conversation: {
          id: "conv-retry",
          reference_code: "CONV-0002",
          subject: "Need invoice",
          status: "open",
          is_escalated: false,
          human_participated: false,
          ai_participated: false,
          ticket_reference_code: null,
          last_message_at: "2026-11-27T12:10:00Z",
          created_at: "2026-11-27T12:10:00Z",
          messages: [
            {
              id: "m-1",
              conversation_id: "conv-retry",
              message_sequence: 1,
              sender_type: "customer",
              sender_label: "Dana",
              body: "Need invoice",
              created_at: "2026-11-27T12:10:00Z",
              citations: [],
              ai_status: null,
              can_request_human: false,
            },
          ],
        },
        customer_message: {
          id: "m-1",
          conversation_id: "conv-retry",
          message_sequence: 1,
          sender_type: "customer",
          sender_label: "Dana",
          body: "Need invoice",
          created_at: "2026-11-27T12:10:00Z",
          citations: [],
          ai_status: null,
          can_request_human: false,
        },
        ai_message: null,
      });

    render(<EmbedWidgetApp widgetId="wgt_acme_public" />);

    expect(
      await screen.findByText(/Our human agents are currently offline/i),
    ).toBeInTheDocument();
    expect(sessionSpy).toHaveBeenCalledWith(
      expect.objectContaining({ session_token: "stored-jwt" }),
    );

    const input = screen.getByLabelText("Write your message");
    await user.type(input, "Need invoice");
    await user.click(screen.getByRole("button", { name: "Send message" }));

    expect(await screen.findByText("Network timeout")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Retry/i }));
    expect(await screen.findByText("Need invoice")).toBeInTheDocument();
  });

  it("renders widget admin console, install snippet, live preview updates, and persists settings", async () => {
    const user = userEvent.setup();
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user: ADMIN_USER,
      loading: false,
      initialized: true,
      refreshUser: vi.fn(),
      signOut: vi.fn(),
      setAuthenticatedUser: vi.fn(),
    } as unknown as ReturnType<typeof authProvider.useAuth>);

    vi.spyOn(apiClientMod, "fetchAdminWidgetSettings").mockResolvedValue(ADMIN_WIDGET_RESPONSE);
    const updateSpy = vi
      .spyOn(apiClientMod, "updateAdminWidgetSettings")
      .mockResolvedValue({
        ...ADMIN_WIDGET_RESPONSE,
        widget: {
          ...ADMIN_WIDGET_RESPONSE.widget,
          brand_name: "Acme Support Updated",
          version: 4,
        },
      });

    render(<WidgetSettingsView />);

    expect(await screen.findByText("Website Installation Snippet")).toBeInTheDocument();
    expect(screen.getByText(/data-widget-id="wgt_acme_public"/)).toBeInTheDocument();
    expect(screen.getByTestId("embed-widget-app")).toBeInTheDocument();

    const brandInput = screen.getByLabelText(/Company \/ Header Brand Name/i);
    fireEvent.change(brandInput, { target: { value: "Acme Support Updated" } });

    expect(screen.getByTestId("embed-widget-app")).toHaveTextContent("Acme Support Updated");

    await user.click(screen.getByRole("button", { name: /Save Widget Settings/i }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalledTimes(1));
    expect(
      await screen.findByText(/Widget settings saved and live embed runtime updated/i),
    ).toBeInTheDocument();
  });

  it("blocks invalid hostOrigin framing attempts and never sends wildcard postMessage '*'", async () => {
    const user = userEvent.setup();
    const origParent = window.parent;
    const origReferrerDescriptor = Object.getOwnPropertyDescriptor(document, "referrer");
    const postMessageSpy = vi.fn();

    Object.defineProperty(window, "parent", {
      configurable: true,
      value: { postMessage: postMessageSpy },
    });
    Object.defineProperty(document, "referrer", {
      configurable: true,
      value: "https://evil-frame.example/attack.html",
    });

    try {
      mockSearchParamsValue = "widgetId=wgt_acme_public&hostOrigin=https%3A%2F%2Fhelp.acme.example";
      const frameRender = render(<WidgetFrameClient />);
      expect(await screen.findByText("Embed Origin Verification Failed")).toBeInTheDocument();
      frameRender.unmount();

      // When EmbedWidgetApp receives null hostOrigin, close MUST NOT call postMessage(..., "*")
      vi.spyOn(apiClientMod, "bootstrapPublicWidget").mockResolvedValue(BASE_BOOTSTRAP);
      vi.spyOn(apiClientMod, "initWidgetSession").mockResolvedValue({
        session_token: "signed-visitor-jwt",
        visitor_id: "vis_test_2",
        expires_at: "2026-12-04T12:00:00Z",
        restored: false,
        visitor: { visitor_id: "vis_test_2", name: null, email: null },
        active_conversation_id: null,
      });
      vi.spyOn(apiClientMod, "fetchWidgetConversations").mockResolvedValue({ items: [] });

      const unverifiedRender = render(
        <EmbedWidgetApp widgetId="wgt_acme_public" hostOrigin={null} />,
      );
      await user.click(await screen.findByRole("button", { name: /Close support widget/i }));
      expect(postMessageSpy).not.toHaveBeenCalled();
      unverifiedRender.unmount();

      // With validated hostOrigin, postMessage targets exact hostOrigin instead of '*'
      render(<EmbedWidgetApp widgetId="wgt_acme_public" hostOrigin="https://help.acme.example" />);
      await user.click(await screen.findByRole("button", { name: /Close support widget/i }));
      expect(postMessageSpy).toHaveBeenCalledWith(
        { type: "supportgpt:close" },
        "https://help.acme.example",
      );
    } finally {
      Object.defineProperty(window, "parent", { configurable: true, value: origParent });
      if (origReferrerDescriptor) {
        Object.defineProperty(document, "referrer", origReferrerDescriptor);
      }
      mockSearchParamsValue = "";
    }
  });
});
