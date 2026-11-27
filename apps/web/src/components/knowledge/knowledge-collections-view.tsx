"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";
import { FolderPlus, Lock, Trash2, Users } from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { KnowledgeCollection } from "@/types/knowledge";
import type { RoleSummary } from "@/types/rbac";

export function KnowledgeCollectionsView() {
  const { user } = useAuth();
  const canManage = hasOrgPermission(user, "knowledge.manage_collections");

  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [roles, setRoles] = useState<RoleSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ kind: "error" | "ok"; text: string } | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [visibility, setVisibility] = useState<"workspace" | "restricted">("workspace");
  const [selectedRoleIds, setSelectedRoleIds] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const colResp = await apiClient.fetchKnowledgeCollections(true);
      setCollections(colResp.items);
      if (canManage) {
        try {
          const roleResp = await apiClient.fetchRbacRoles();
          setRoles(roleResp.roles);
        } catch {
          setRoles([]);
        }
      }
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [canManage]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    apiClient
      .fetchKnowledgeCollections(true, controller.signal)
      .then(async (colResp) => {
        if (!active) return;
        setCollections(colResp.items);
        if (canManage) {
          try {
            const roleResp = await apiClient.fetchRbacRoles();
            if (active) setRoles(roleResp.roles);
          } catch {
            if (active) setRoles([]);
          }
        }
      })
      .catch((err) => {
        if (active && !(err instanceof DOMException && err.name === "AbortError")) {
          setBanner({ kind: "error", text: getErrorMessage(err) });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [canManage]);

  function toggleRole(roleId: string) {
    setSelectedRoleIds((prev) =>
      prev.includes(roleId) ? prev.filter((id) => id !== roleId) : [...prev, roleId],
    );
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setBanner(null);
    try {
      const created = await apiClient.createKnowledgeCollection({
        name: name.trim(),
        description: description.trim(),
        visibility,
        allowed_role_ids: visibility === "restricted" ? selectedRoleIds : [],
      });
      setName("");
      setDescription("");
      setVisibility("workspace");
      setSelectedRoleIds([]);
      setBanner({ kind: "ok", text: `Collection "${created.name}" created.` });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleArchive(col: KnowledgeCollection) {
    setBanner(null);
    try {
      await apiClient.updateKnowledgeCollection(col.id, { is_archived: !col.is_archived });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  async function handleDelete(col: KnowledgeCollection) {
    setBanner(null);
    try {
      const res = await apiClient.deleteKnowledgeCollection(col.id);
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className={`rounded-xl border p-3 text-xs ${
            banner.kind === "error"
              ? "border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300"
              : "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {banner.text}
        </div>
      )}

      {canManage && (
        <form onSubmit={handleCreate} className="rounded-2xl border border-line bg-surface p-5">
          <div className="flex items-center gap-2">
            <FolderPlus className="h-4 w-4 text-accent" />
            <h2 className="text-sm font-semibold text-ink">Create Knowledge Collection</h2>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Collection Name (e.g. Security Runbooks)"
              className="rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
            />
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Collection scope description"
              className="rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
            />
            <select
              value={visibility}
              onChange={(e) => setVisibility(e.target.value as "workspace" | "restricted")}
              className="rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
            >
              <option value="workspace">Workspace-wide</option>
              <option value="restricted">Restricted to Selected Roles</option>
            </select>
          </div>

          {visibility === "restricted" && roles.length > 0 && (
            <div className="mt-3 rounded-xl border border-line bg-background p-3">
              <p className="mb-2 text-[11px] font-medium text-ink-secondary">
                Allowed Roles for Search &amp; Inspection
              </p>
              <div className="flex flex-wrap gap-2">
                {roles.map((r) => (
                  <label
                    key={r.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1 text-xs text-ink"
                  >
                    <input
                      type="checkbox"
                      checked={selectedRoleIds.includes(r.id)}
                      onChange={() => toggleRole(r.id)}
                    />
                    <span>{r.name}</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          <div className="mt-4">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              {submitting ? "Creating..." : "Create Collection"}
            </button>
          </div>
        </form>
      )}

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {loading && collections.length === 0 ? (
          <div className="col-span-full rounded-2xl border border-line bg-surface p-6 text-center text-xs text-ink-muted">
            Loading knowledge collections...
          </div>
        ) : collections.length === 0 ? (
          <div className="col-span-full rounded-2xl border border-line bg-surface p-6 text-center text-xs text-ink-muted">
            No collections defined yet. Sources without a collection remain workspace-wide.
          </div>
        ) : (
          collections.map((col) => (
            <article
              key={col.id}
              className="flex flex-col justify-between rounded-2xl border border-line bg-surface p-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-ink">{col.name}</h3>
                    <p className="text-[11px] font-mono text-ink-muted">{col.slug}</p>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full border border-line bg-elevated px-2 py-0.5 text-[11px] text-ink-secondary">
                    {col.visibility === "restricted" ? (
                      <Lock className="h-3 w-3" />
                    ) : (
                      <Users className="h-3 w-3" />
                    )}
                    {col.visibility}
                  </span>
                </div>
                {col.description && (
                  <p className="mt-2 text-xs text-ink-secondary">{col.description}</p>
                )}
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-line pt-3 text-xs">
                <span className="tabular-nums text-ink-muted">
                  {col.source_count} sources · {col.document_count} docs
                </span>
                {canManage && (
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleToggleArchive(col)}
                      className="rounded border border-line px-2 py-1 text-[11px] text-ink hover:bg-elevated"
                    >
                      {col.is_archived ? "Unarchive" : "Archive"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDelete(col)}
                      title="Delete collection"
                      className="rounded border border-rose-500/30 px-2 py-1 text-[11px] text-rose-600 hover:bg-rose-500/10"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>
            </article>
          ))
        )}
      </section>
    </div>
  );
}
