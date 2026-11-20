import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BookOpen,
  Building2,
  CalendarRange,
  ClipboardCheck,
  Database,
  FlaskConical,
  Gauge,
  LayoutDashboard,
  ListChecks,
  Menu,
  Settings2,
  ShieldCheck,
  X,
} from "lucide-react";
import { useApp } from "../../app/AppContext";
import { api } from "../../services/api";
import { fmtDate } from "../../utils/format";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/projects", label: "Projects", icon: Building2 },
  { to: "/lookahead", label: "Lookahead", icon: CalendarRange },
  { to: "/findings", label: "Findings", icon: ListChecks },
  { to: "/data-sources", label: "Data Sources", icon: Database },
  { to: "/data-quality", label: "Data Quality", icon: Gauge },
  { to: "/actions", label: "Actions", icon: ClipboardCheck },
  { to: "/rules", label: "Rules & Configuration", icon: Settings2 },
  { to: "/evaluations", label: "Evaluations", icon: FlaskConical },
  { to: "/audit", label: "Audit & Operations", icon: ShieldCheck },
  { to: "/roi", label: "ROI Calculator", icon: Activity },
  { to: "/documentation", label: "Documentation", icon: BookOpen },
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5 px-4 py-4">
      <div className="grid h-8 w-8 place-items-center rounded-md bg-white/10 ring-1 ring-white/15">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden>
          <path d="M5 4h7a4 4 0 0 1 0 8H5zm0 8h8a4 4 0 0 1 0 8H5z" fill="none" stroke="#f6f4ef" strokeWidth="2" strokeLinejoin="round" />
          <circle cx="19.5" cy="5" r="2" fill="#5fae7d" />
        </svg>
      </div>
      <div>
        <div className="text-[15px] font-semibold tracking-tight text-white">BuildSignal</div>
        <div className="text-[10.5px] tracking-wide text-white/55">Workfront readiness &amp; data integrity</div>
      </div>
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col bg-navy">
      <Logo />
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-4">
        {NAV.map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink to={to} end={to === "/"} onClick={onNavigate}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-[13.5px] ${isActive ? "bg-white/12 font-medium text-white" : "text-white/70 hover:bg-white/6 hover:text-white"}`}>
              <Icon size={16} aria-hidden /> {label}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="border-t border-white/10 px-4 py-3 text-[11px] leading-relaxed text-white/50">
        Independent portfolio prototype. Synthetic, fictional data only. Not affiliated with any contractor.
      </div>
    </nav>
  );
}

export default function Layout() {
  const { projects, projectId, setProjectId, users, user, setUserId, system } = useApp();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const ai = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<{ available: boolean; model?: string; detail?: string }>("/ai/status"), staleTime: 60_000 });

  return (
    <div className="flex h-full">
      <aside className="sticky top-0 hidden h-screen w-[236px] shrink-0 lg:block"><Sidebar /></aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[260px]">
            <button className="absolute top-4 right-3 text-white/80" onClick={() => setOpen(false)} aria-label="Close navigation"><X size={18} /></button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-surface/95 px-4 py-2.5 backdrop-blur lg:px-6">
          <button className="btn-ghost px-2 lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation"><Menu size={18} /></button>
          <div className="flex min-w-0 items-center gap-2">
            <label htmlFor="project-select" className="text-xs font-medium text-ink-3">Project</label>
            <select id="project-select" className="input w-auto max-w-[calc(100vw-110px)] min-w-0 py-1 font-medium" value={projectId ?? ""} onChange={(e) => setProjectId(Number(e.target.value))}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} · {p.name}</option>)}
            </select>
          </div>
          <div className="hidden items-center gap-1.5 text-xs text-ink-2 md:flex" title="All classifications are computed against this fixed, configurable reference date.">
            <CalendarRange size={14} className="text-ink-3" /> Reference date <span className="font-semibold text-ink">{fmtDate(system?.reference_date)}</span>
          </div>
          <div className="hidden items-center gap-1.5 text-xs text-ink-2 md:flex" title={ai.data?.detail}>
            <span className={`h-2 w-2 rounded-full ${ai.data?.available ? "bg-ready" : "bg-line-strong"}`} />
            Local AI {ai.data?.available ? `ready (${ai.data.model})` : "unavailable — optional"}
          </div>
          <div className="flex min-w-0 items-center gap-2 md:ml-auto">
            <label htmlFor="user-select" className="text-xs font-medium text-ink-3" title="Simulated identity for demonstrating role-based controls. This is not authentication.">
              Simulated user
            </label>
            <select id="user-select" className="input w-auto max-w-[calc(100vw-130px)] min-w-0 py-1" value={user?.id ?? ""} onChange={(e) => setUserId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">No user (read-only)</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.display_name} — {u.role_label}</option>)}
            </select>
          </div>
        </header>
        {system && system.environment !== "local" && (
          <div role="note" className="border-b border-risk/30 bg-risk-bg px-4 py-1.5 text-center text-xs text-ink lg:px-6">
            Public demo · all data is fictional · changes are temporary and reset automatically · simulated users, no login
          </div>
        )}
        <main key={loc.pathname} className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 lg:px-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
