"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Building2, Clock, Mail, MessageSquare, Phone, Save, Ticket } from "lucide-react";
import { ActionButton as Button } from "@/components/ui/button";
import { SlaStateBadge, TicketPriorityBadge, TicketStatusBadge } from "@/components/tickets/ticket-badges";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  ConversationSummary,
  CustomerActivityItem,
  CustomerStatus,
  CustomerSummary,
} from "@/types/inbox";
import type { TicketSummary } from "@/types/tickets";

interface CustomerProfileViewProps {
  customerId: string;
}

export function CustomerProfileView({ customerId }: CustomerProfileViewProps) {
  const { user } = useAuth();
  const canEdit = hasOrgPermission(user, "customers.update");

  const [customer, setCustomer] = useState<CustomerSummary | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [activity, setActivity] = useState<CustomerActivityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [status, setStatus] = useState<CustomerStatus>("active");
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      await Promise.resolve();
      setLoading(true);
      setError(null);
      try {
        const [cust, convs, act] = await Promise.all([
          apiClient.fetchCustomerDetail(customerId, signal),
          apiClient.fetchCustomerConversations(customerId, { limit: 25 }, signal),
          apiClient.fetchCustomerActivity(customerId, { limit: 25 }, signal),
        ]);
        try {
          const tktRes = await apiClient.fetchTickets({ customer_id: customerId, limit: 25 }, signal);
          setTickets(tktRes.items);
        } catch {
          setTickets([]);
        }
        setCustomer(cust);
        setDisplayName(cust.display_name);
        setEmail(cust.email ?? "");
        setPhone(cust.phone ?? "");
        setCompanyName(cust.company_name ?? "");
        setStatus(cust.status);
        setConversations(convs.items);
        setActivity(act.items);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        if (err instanceof ApiClientError && err.status === 404) {
          setError("Customer profile not found or outside your access scope.");
        } else {
          setError(err instanceof Error ? err.message : "Unable to load customer profile.");
        }
      } finally {
        setLoading(false);
      }
    },
    [customerId],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAll(ctrl.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [loadAll]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customer || !canEdit || saving) return;
    setSaving(true);
    setSaveMessage(null);
    setError(null);
    try {
      const updated = await apiClient.updateCustomer(customer.id, {
        display_name: displayName.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        company_name: companyName.trim() || null,
        status,
        expected_version: customer.version,
      });
      setCustomer(updated);
      setSaveMessage("Customer profile updated.");
      const act = await apiClient.fetchCustomerActivity(customer.id, { limit: 25 });
      setActivity(act.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save customer changes.");
    } finally {
      setSaving(false);
    }
  };

  if (loading && !customer) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
        Loading customer profile...
      </div>
    );
  }

  if (error && !customer) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center space-y-3">
        <p className="text-sm font-medium text-danger">{error}</p>
        <Link href="/app/customers" className="inline-flex items-center gap-1.5 text-xs text-accent">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Customer Directory
        </Link>
      </div>
    );
  }

  if (!customer) return null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/app/customers"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-secondary hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Customers</span>
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Profile Form / Summary */}
        <section className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-4">
          <div className="flex items-start justify-between gap-2 border-b border-line pb-3">
            <div>
              <h1 className="text-base font-semibold text-ink">{customer.display_name}</h1>
              <p className="text-xs text-ink-muted">
                Version {customer.version} · {customer.total_conversations} total conversations
              </p>
            </div>
            <span className="rounded-full bg-ok-soft px-2.5 py-0.5 text-[11px] font-medium capitalize text-ok">
              {customer.status}
            </span>
          </div>

          <form onSubmit={handleSave} className="space-y-3 text-xs">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Display Name</span>
              <input
                type="text"
                disabled={!canEdit}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink disabled:opacity-60"
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="inline-flex items-center gap-1 font-medium text-ink-secondary">
                <Mail className="h-3 w-3" /> Email
              </span>
              <input
                type="email"
                disabled={!canEdit}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink disabled:opacity-60"
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="inline-flex items-center gap-1 font-medium text-ink-secondary">
                <Phone className="h-3 w-3" /> Phone
              </span>
              <input
                type="text"
                disabled={!canEdit}
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink disabled:opacity-60"
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="inline-flex items-center gap-1 font-medium text-ink-secondary">
                <Building2 className="h-3 w-3" /> Company
              </span>
              <input
                type="text"
                disabled={!canEdit}
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink disabled:opacity-60"
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Status</span>
              <select
                disabled={!canEdit}
                value={status}
                onChange={(e) => setStatus(e.target.value as CustomerStatus)}
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink disabled:opacity-60"
              >
                <option value="active">Active</option>
                <option value="blocked">Blocked</option>
                <option value="archived">Archived</option>
              </select>
            </label>

            {error && <p className="text-danger">{error}</p>}
            {saveMessage && <p className="text-ok">{saveMessage}</p>}

            {canEdit && (
              <Button type="submit" size="sm" className="w-full gap-1.5" disabled={saving}>
                <Save className="h-3.5 w-3.5" />
                <span>{saving ? "Saving..." : "Save Profile"}</span>
              </Button>
            )}
          </form>
        </section>

        {/* Conversations & Activity Timeline */}
        <section className="lg:col-span-2 space-y-5">
          <div className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink mb-3">
              <MessageSquare className="h-4 w-4 text-accent" />
              <span>Conversations ({conversations.length})</span>
            </h2>

            {conversations.length === 0 ? (
              <p className="text-xs text-ink-muted">No conversations recorded for this customer.</p>
            ) : (
              <div className="divide-y divide-line">
                {conversations.map((conv) => (
                  <div key={conv.id} className="flex items-center justify-between gap-3 py-3 text-xs">
                    <div className="min-w-0">
                      <Link
                        href={`/app/inbox?conversationId=${conv.id}`}
                        className="font-semibold text-ink hover:text-accent hover:underline"
                      >
                        <span className="font-mono text-ink-muted mr-2">{conv.reference_code}</span>
                        {conv.subject || "Workspace Conversation"}
                      </Link>
                      <p className="truncate text-ink-muted mt-0.5">
                        {conv.last_message_preview || "No preview"}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-full bg-elevated px-2.5 py-0.5 text-[11px] font-medium capitalize text-ink-secondary">
                      {conv.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink mb-3">
              <Ticket className="h-4 w-4 text-accent" />
              <span>Support Tickets ({tickets.length})</span>
            </h2>

            {tickets.length === 0 ? (
              <p className="text-xs text-ink-muted">No support tickets recorded for this customer.</p>
            ) : (
              <div className="divide-y divide-line">
                {tickets.map((t) => (
                  <div key={t.id} className="flex items-center justify-between gap-3 py-3 text-xs">
                    <div className="min-w-0 space-y-1">
                      <Link
                        href={`/app/tickets/${t.id}`}
                        className="font-semibold text-ink hover:text-accent hover:underline"
                      >
                        <span className="font-mono text-accent mr-2">{t.reference_code}</span>
                        {t.subject}
                      </Link>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <TicketPriorityBadge priority={t.priority} />
                        <SlaStateBadge state={t.sla_summary_state} />
                      </div>
                    </div>
                    <TicketStatusBadge status={t.status} />
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink mb-3">
              <Clock className="h-4 w-4 text-accent" />
              <span>CRM Activity Timeline</span>
            </h2>

            {activity.length === 0 ? (
              <p className="text-xs text-ink-muted">No customer timeline events yet.</p>
            ) : (
              <ul className="space-y-3 text-xs">
                {activity.map((item) => (
                  <li key={item.id} className="flex items-start justify-between gap-3 border-b border-line/60 pb-2.5 last:border-b-0">
                    <div>
                      <p className="font-medium text-ink">{item.summary}</p>
                      <p className="text-[11px] text-ink-muted">
                        {item.event_type}
                        {item.actor_name ? ` · ${item.actor_name}` : ""}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                      {new Date(item.created_at).toLocaleDateString()}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
