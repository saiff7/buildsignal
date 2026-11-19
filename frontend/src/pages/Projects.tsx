import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { useApp } from "../app/AppContext";
import { api, ApiError } from "../services/api";
import { Card, EmptyState, Field, PageHeader, Pill, useToast } from "../components/ui";
import { fmtDate, fmtDateTime } from "../utils/format";

export default function Projects() {
  const { projects, can, setProjectId } = useApp();
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ project_code: "", name: "", location: "", project_type: "", start_date: "", planned_finish_date: "" });
  const create = useMutation({
    mutationFn: () => api.post("/projects", Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v || null]))),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["projects"] }); setOpen(false); toast.show("Project created. Import records through Data Sources."); },
    onError: (e) => toast.show(e instanceof ApiError ? e.message : "Could not create project.", "blocked"),
  });
  const upd = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="space-y-4">
      {toast.node}
      <PageHeader title="Projects" subtitle="All projects are fictional demonstration projects."
        actions={can("projects.create") && <button className="btn-primary" onClick={() => setOpen(!open)}><Plus size={14} /> New project</button>} />
      {open && (
        <Card title="Create project">
          <form className="grid gap-3 md:grid-cols-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <Field label="Project code" htmlFor="pc" hint="Uppercase letters, digits and hyphens"><input id="pc" required className="input" value={form.project_code} onChange={(e) => setForm({ ...form, project_code: e.target.value.toUpperCase() })} /></Field>
            <Field label="Name" htmlFor="pn"><input id="pn" required minLength={3} className="input" value={form.name} onChange={upd("name")} /></Field>
            <Field label="Location (fictional)" htmlFor="pl"><input id="pl" className="input" value={form.location} onChange={upd("location")} /></Field>
            <Field label="Project type" htmlFor="pt"><input id="pt" className="input" value={form.project_type} onChange={upd("project_type")} /></Field>
            <Field label="Start date" htmlFor="ps"><input id="ps" type="date" className="input" value={form.start_date} onChange={upd("start_date")} /></Field>
            <Field label="Planned finish" htmlFor="pf"><input id="pf" type="date" className="input" value={form.planned_finish_date} onChange={upd("planned_finish_date")} /></Field>
            <div className="md:col-span-3"><button className="btn-primary" disabled={create.isPending}>{create.isPending ? "Creating…" : "Create project"}</button></div>
          </form>
        </Card>
      )}
      <Card bodyClass="p-0">
        {projects.length === 0 ? <EmptyState title="No projects yet">Run <code>make seed</code> to load the demo project.</EmptyState> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px]">
              <thead><tr><th className="th">Project</th><th className="th">Code</th><th className="th">Type</th><th className="th">Location</th><th className="th">Start</th><th className="th">Planned finish</th><th className="th">Status</th><th className="th text-right">Activities</th><th className="th text-right">Open findings</th><th className="th">Last import</th></tr></thead>
              <tbody>
                {projects.map((p) => (
                  <tr key={p.id} className="hover:bg-surface-2">
                    <td className="td"><Link className="link" to={`/projects/${p.id}`} onClick={() => setProjectId(p.id)}>{p.name}</Link></td>
                    <td className="td mono text-xs">{p.project_code}</td><td className="td text-xs">{p.project_type ?? "—"}</td><td className="td text-xs">{p.location ?? "—"}</td>
                    <td className="td text-xs">{fmtDate(p.start_date)}</td><td className="td text-xs">{fmtDate(p.planned_finish_date)}</td>
                    <td className="td"><Pill tone="ready">{p.status}</Pill></td><td className="td text-right">{p.total_activities}</td><td className="td text-right">{p.open_findings}</td>
                    <td className="td text-xs">{fmtDateTime(p.last_import_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
