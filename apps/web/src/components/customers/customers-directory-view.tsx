"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Building2, Download, Plus, Search, Users } from "lucide-react";
import { ActionButton as Button } from "@/components/ui/button";
import { apiClient, getActiveOrganizationId } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { CustomerSummary } from "@/types/inbox";

function formatShortDate(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function CustomersDirectoryView() {
  const { user } = useAuth();
  const activeOrg = user?.current_organization ?? user?.memberships?.[0] ?? null;

  const canReadCustomers = hasAnyOrgPermission(user, ["customers.read", "customers.read_all"]);
  const canCreateCustomer = hasAnyOrgPermission(user, ["customers.update", "conversations.create"]);
  const canExport = hasOrgPermission(user, "customers.export");

  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState("last_seen_desc");

  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadCustomers = useCallback(
    async (offset = 0, append = false, signal?: AbortSignal) => {
      if (!canReadCustomers) {
        setLoading(false);
        return;
      }
      if (!append) setLoading(true);
      setError(null);
      try {
        const res = await apiClient.fetchCustomers(
          {
            search: search.trim() || undefined,
            status: statusFilter || undefined,
            sort: sortBy,
            limit: 25,
            offset,
          },
          signal,
        );
        setCustomers((prev) => (append ? [...prev, ...res.items] : res.items));
        setTotal(res.total);
        setHasMore(res.has_more);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Failed to load customers.");
      } finally {
        setLoading(false);
      }
    },
    [canReadCustomers, search, statusFilter, sortBy],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadCustomers(0, false, ctrl.signal);
    }, 150);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [activeOrg?.id, loadCustomers]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (creating) return;
    setCreating(true);
    setCreateError(null);
    try {
      await apiClient.createCustomer({
        display_name: newName.trim() || undefined,
        email: newEmail.trim() || undefined,
        phone: newPhone.trim() || undefined,
        company_name: newCompany.trim() || undefined,
        is_anonymous: !newEmail.trim(),
      });
      setNewName("");
      setNewEmail("");
      setNewPhone("");
      setNewCompany("");
      setCreateOpen(false);
      await loadCustomers(0, false);
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Unable to create customer.");
    } finally {
      setCreating(false);
    }
  };

  const handleExportCsv = async () => {
    try {
      const orgId = activeOrg?.id || getActiveOrganizationId();
      const headers: Record<string, string> = {};
      if (orgId) headers["X-Organization-Id"] = orgId;
      const resp = await fetch(apiClient.getCustomersExportUrl(), {
        method: "GET",
        credentials: "include",
        headers,
      });
      if (!resp.ok) {
        throw new Error(`Export failed (${resp.status})`);
      }
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "customers.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed.");
    }
  };

  if (!canReadCustomers) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center">
        <Users className="mx-auto h-8 w-8 text-ink-muted" />
        <h1 className="mt-3 text-base font-semibold text-ink">Customer Directory Restricted</h1>
        <p className="mt-1 text-xs text-ink-muted">
          You need `customers.read` or `customers.read_all` permissions to access CRM records.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-line bg-surface p-5 shadow-sg-xs">
        <div>
          <h1 className="text-lg font-semibold text-ink">Customer Directory</h1>
          <p className="text-xs text-ink-muted">
            Tenant-isolated customer profiles, contact identities, and conversation volume ({total}{" "}
            records).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canExport && (
            <Button type="button" variant="outline" size="sm" onClick={() => void handleExportCsv()}>
              <Download className="h-3.5 w-3.5" />
              <span>Export CSV</span>
            </Button>
          )}
          {canCreateCustomer && (
            <Button type="button" size="sm" onClick={() => setCreateOpen((v) => !v)}>
              <Plus className="h-3.5 w-3.5" />
              <span>Add Customer</span>
            </Button>
          )}
        </div>
      </div>

      {/* Inline Add Customer Form */}
      {createOpen && (
        <form
          onSubmit={handleCreate}
          className="rounded-2xl border border-line bg-surface p-5 shadow-sg-xs space-y-3 text-xs"
        >
          <h2 className="text-sm font-semibold text-ink">Create Customer Record</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Full Name</span>
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Alex Morgan"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Email</span>
              <input
                type="email"
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="alex@company.com"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Phone</span>
              <input
                type="text"
                value={newPhone}
                onChange={(e) => setNewPhone(e.target.value)}
                placeholder="+1 555 0199"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Company</span>
              <input
                type="text"
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                placeholder="Acme Logistics"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
          </div>
          {createError && (
            <p role="alert" className="text-danger">
              {createError}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" size="sm" disabled={creating}>
              {creating ? "Saving..." : "Save Customer"}
            </Button>
          </div>
        </form>
      )}

      {/* Search & Filter Toolbar */}
      <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between rounded-2xl border border-line bg-surface p-4">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
          <input
            type="search"
            aria-label="Search customers"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, email, phone, company, or external ID..."
            className="w-full rounded-lg border border-line bg-canvas py-2 pl-9 pr-3 text-xs text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-2 text-xs">
          <select
            aria-label="Filter customer status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="blocked">Blocked</option>
          </select>

          <select
            aria-label="Sort customers"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
          >
            <option value="last_seen_desc">Most recently active</option>
            <option value="last_seen_asc">Least recently active</option>
            <option value="name_asc">Name (A-Z)</option>
            <option value="created_desc">Newest created</option>
          </select>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center justify-between rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-xs text-danger"
        >
          <span>{error}</span>
          <Button type="button" variant="outline" size="sm" onClick={() => void loadCustomers(0, false)}>
            Retry
          </Button>
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-2xl border border-line bg-surface shadow-sg-xs">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line bg-canvas text-[11px] uppercase tracking-wider text-ink-muted">
            <tr>
              <th className="px-4 py-3 font-semibold">Customer</th>
              <th className="px-4 py-3 font-semibold">Contact</th>
              <th className="px-4 py-3 font-semibold">Company</th>
              <th className="px-4 py-3 font-semibold">Conversations</th>
              <th className="px-4 py-3 font-semibold">Last Seen</th>
              <th className="px-4 py-3 font-semibold text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading && customers.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-ink-muted">
                  Loading customer directory...
                </td>
              </tr>
            ) : customers.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-ink-muted">
                  No matching customers found in your workspace scope.
                </td>
              </tr>
            ) : (
              customers.map((c) => (
                <tr key={c.id} className="hover:bg-canvas/70 transition">
                  <td className="px-4 py-3">
                    <Link
                      href={`/app/customers/${c.id}`}
                      className="font-semibold text-ink hover:text-accent hover:underline"
                    >
                      {c.display_name}
                    </Link>
                    {c.is_anonymous && (
                      <span className="ml-2 rounded bg-elevated px-1.5 py-0.5 text-[10px] text-ink-muted">
                        Anonymous
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-ink-secondary">
                    <div>{c.email || "No email"}</div>
                    {c.phone && <div className="text-[11px] text-ink-muted">{c.phone}</div>}
                  </td>
                  <td className="px-4 py-3 text-ink-secondary">
                    {c.company_name ? (
                      <span className="inline-flex items-center gap-1">
                        <Building2 className="h-3.5 w-3.5 text-ink-muted" />
                        {c.company_name}
                      </span>
                    ) : (
                      <span className="text-ink-muted">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-ink">
                    {c.total_conversations}{" "}
                    <span className="text-ink-muted font-sans">({c.open_conversations} open)</span>
                  </td>
                  <td className="px-4 py-3 text-ink-muted">{formatShortDate(c.last_seen_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium capitalize ${
                        c.status === "active"
                          ? "bg-ok-soft text-ok"
                          : c.status === "blocked"
                            ? "bg-danger-soft text-danger"
                            : "bg-elevated text-ink-muted"
                      }`}
                    >
                      {c.status}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {hasMore && (
        <div className="flex justify-center">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadCustomers(customers.length, true)}
          >
            Load more customers
          </Button>
        </div>
      )}
    </div>
  );
}
