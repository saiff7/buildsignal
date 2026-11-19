import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useApp } from "../../app/AppContext";
import { api, ApiError } from "../../services/api";
import type { Finding } from "../../types/api";
import { Field } from "../ui";

type Action = "ASSIGN" | "ADD_NOTE" | "ACKNOWLEDGE" | "START_PROGRESS" | "RESOLVE" | "DISMISS" | "REOPEN";
const TARGET: Partial<Record<Action, string>> = { ACKNOWLEDGE: "ACKNOWLEDGED", START_PROGRESS: "IN_PROGRESS", RESOLVE: "RESOLVED", DISMISS: "DISMISSED", REOPEN: "REOPENED" };
const LABEL: Record<Action, string> = { ASSIGN: "Assign owner", ADD_NOTE: "Add note", ACKNOWLEDGE: "Acknowledge", START_PROGRESS: "Move to in progress", RESOLVE: "Resolve", DISMISS: "Dismiss", REOPEN: "Reopen" };
const NEEDS_COMMENT: Partial<Record<Action, number>> = { RESOLVE: 10, DISMISS: 10, REOPEN: 5, ADD_NOTE: 1 };

export function ReviewPanel({ finding, allowed, onDone }: { finding: Finding; allowed: string[]; onDone: (msg: string, tone?: "ready" | "blocked") => void }) {
  const { user, users, can } = useApp();
  const qc = useQueryClient();
  const actions = (Object.keys(LABEL) as Action[]).filter((a) => !TARGET[a] || allowed.includes(TARGET[a]!));
  const [action, setAction] = useState<Action>(actions[0] ?? "ADD_NOTE");
  const [comment, setComment] = useState("");
  const [owner, setOwner] = useState<string>(finding.assigned_owner_id ? String(finding.assigned_owner_id) : "");
  const m = useMutation({
    mutationFn: () => {
      const id = finding.id;
      if (action === "ASSIGN") return api.post(`/findings/${id}/assign`, { owner_id: Number(owner), comment: comment || null });
      if (action === "RESOLVE") return api.post(`/findings/${id}/resolve`, { comment });
      if (action === "REOPEN") return api.post(`/findings/${id}/reopen`, { comment });
      return api.post(`/findings/${id}/review`, { action, comment: comment || null });
    },
    onSuccess: () => {
      qc.invalidateQueries();
      setComment("");
      onDone(`${LABEL[action]} recorded and written to the audit log.`);
    },
    onError: (e) => onDone(e instanceof ApiError ? e.message : "Review action failed.", "blocked"),
  });

  if (!user) return <p className="text-sm text-ink-2">Select a simulated user in the top bar to record review actions.</p>;
  if (!can("findings.review")) return <p className="text-sm text-ink-2">{user.display_name} ({user.role_label}) has read-only access to findings. The server enforces this permission.</p>;
  const min = NEEDS_COMMENT[action] ?? 0;
  const invalid = (min > 0 && comment.trim().length < min) || (action === "ASSIGN" && !owner);

  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (!invalid) m.mutate(); }}>
      <Field label="Action" htmlFor="rv-action">
        <select id="rv-action" className="input" value={action} onChange={(e) => setAction(e.target.value as Action)}>
          {actions.map((a) => <option key={a} value={a}>{LABEL[a]}</option>)}
        </select>
      </Field>
      {action === "ASSIGN" && (
        <Field label="Action owner" htmlFor="rv-owner">
          <select id="rv-owner" className="input" value={owner} onChange={(e) => setOwner(e.target.value)}>
            <option value="">Select a person…</option>
            {users.filter((u) => u.active).map((u) => <option key={u.id} value={u.id}>{u.display_name} — {u.role_label}</option>)}
          </select>
        </Field>
      )}
      <Field label={action === "RESOLVE" ? "Disposition (required)" : action === "DISMISS" ? "Reason for dismissal (required)" : action === "REOPEN" ? "Reason (required)" : "Comment"}
        htmlFor="rv-comment" hint={min ? `At least ${min} characters.` : undefined}>
        <textarea id="rv-comment" className="input min-h-[76px]" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={4000} />
      </Field>
      {(action === "RESOLVE" || action === "DISMISS") && (
        <p className="rounded border border-line bg-surface-2 px-2.5 py-2 text-xs text-ink-2">
          This records administrative follow-up only. The activity's classification will not change until the source data changes; if the condition is still present at the next recalculation the finding is reopened automatically.
        </p>
      )}
      <button type="submit" className="btn-primary w-full" disabled={invalid || m.isPending}>{m.isPending ? "Saving…" : `Record: ${LABEL[action]}`}</button>
      <p className="text-[11px] text-ink-3">Acting as {user.display_name} (simulated identity).</p>
    </form>
  );
}
