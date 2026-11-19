import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useApp } from "../app/AppContext";
import { api, qs } from "../services/api";
import type { Finding, Page, ReviewAction } from "../types/api";
import { Card, EmptyState, ErrorState, Loading, PageHeader, Pagination, Pill, Stat, Tabs } from "../components/ui";
import { FindingsTable } from "./Findings";
import { fmtDateTime, humanize } from "../utils/format";

type Queue = "mine" | "unassigned" | "progress" | "reopened";

export default function Actions() {
  const { projectId, user } = useApp();
  const [queue, setQueue] = useState<Queue>(user ? "mine" : "unassigned");
  const [page, setPage] = useState(1);
  const [histPage, setHistPage] = useState(1);
  const params: Record<Queue, Record<string, unknown>> = {
    mine: { status: "ACTIONABLE", owner_id: user?.id ?? -1 },
    unassigned: { status: "ACTIONABLE", unassigned: true, effect: "BLOCKING,REVIEW,WARNING" },
    progress: { status: "IN_PROGRESS" },
    reopened: { status: "REOPENED" },
  };
  const enabled = projectId !== null;
  const counts = useQuery({
    queryKey: ["action-counts", projectId, user?.id],
    queryFn: async () => {
      const entries = await Promise.all((Object.keys(params) as Queue[]).map(async (k) =>
        [k, (await api.get<Page<Finding>>(`/projects/${projectId}/findings${qs({ ...params[k], page_size: 1 })}`)).total] as const));
      return Object.fromEntries(entries) as Record<Queue, number>;
    },
    enabled,
  });
  const list = useQuery({
    queryKey: ["action-queue", projectId, queue, page, user?.id],
    queryFn: () => api.get<Page<Finding>>(`/projects/${projectId}/findings${qs({ ...params[queue], page, page_size: 15 })}`),
    enabled,
  });
  const hist = useQuery({
    queryKey: ["reviews", projectId, "all", histPage],
    queryFn: () => api.get<Page<ReviewAction>>(`/projects/${projectId}/review-actions${qs({ page: histPage, page_size: 15 })}`),
    enabled,
  });

  return (
    <div className="space-y-4">
      <PageHeader title="Actions" subtitle="Administrative follow-up queues. Assigning and tracking follow-up never changes a classification; source data does." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Assigned to me" value={counts.data?.mine ?? "—"} hint={user ? user.display_name : "Select a simulated user"} />
        <Stat label="Unassigned (actionable)" value={counts.data?.unassigned ?? "—"} tone="review" hint="Blocking, review or warning" />
        <Stat label="In progress" value={counts.data?.progress ?? "—"} />
        <Stat label="Reopened" value={counts.data?.reopened ?? "—"} tone="risk" hint="Condition still present after resolution" />
      </div>
      <Card bodyClass="p-0">
        <div className="px-3 pt-2">
          <Tabs value={queue} onChange={(q) => { setQueue(q); setPage(1); }} tabs={[
            { id: "mine", label: "Assigned to me", count: counts.data?.mine }, { id: "unassigned", label: "Unassigned", count: counts.data?.unassigned },
            { id: "progress", label: "In progress", count: counts.data?.progress }, { id: "reopened", label: "Reopened", count: counts.data?.reopened }]} />
        </div>
        {list.error ? <div className="p-4"><ErrorState error={list.error} /></div> : !list.data ? <Loading /> : list.data.items.length === 0 ? (
          <EmptyState title={queue === "mine" && !user ? "Select a simulated user to see their queue" : "Nothing in this queue"} />
        ) : (
          <>
            <FindingsTable items={list.data.items} />
            <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      <Card title="Review and system action log" bodyClass="p-0">
        {!hist.data ? <Loading /> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px]">
                <thead><tr><th className="th">When</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Status change</th><th className="th">Finding</th><th className="th">Comment</th></tr></thead>
                <tbody>
                  {hist.data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="td text-xs whitespace-nowrap">{fmtDateTime(r.created_at)}</td>
                      <td className="td text-xs">{r.reviewer_name ?? r.actor}</td>
                      <td className="td"><Pill tone={r.reviewer_id ? "accent" : "neutral"}>{humanize(r.action_type)}</Pill></td>
                      <td className="td text-xs">{r.from_status === r.to_status ? "—" : `${humanize(r.from_status)} → ${humanize(r.to_status)}`}{r.assigned_owner_name && ` · owner ${r.assigned_owner_name}`}</td>
                      <td className="td text-xs"><Link className="link" to={`/findings/${r.finding_id}`}>{r.activity_code ? `${r.activity_code}: ` : ""}{r.finding_title}</Link></td>
                      <td className="td max-w-[320px] text-xs text-ink-2">{r.comment ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={hist.data.page} pageSize={hist.data.page_size} total={hist.data.total} onPage={setHistPage} />
          </>
        )}
      </Card>
    </div>
  );
}
