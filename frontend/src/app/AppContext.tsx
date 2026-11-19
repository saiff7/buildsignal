import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, setDemoUser } from "../services/api";
import type { DemoUser, Project, SystemInfo } from "../types/api";

interface AppState {
  projectId: number | null;
  setProjectId: (id: number) => void;
  projects: Project[];
  user: DemoUser | null;
  users: DemoUser[];
  setUserId: (id: number | null) => void;
  can: (permission: string) => boolean;
  system: SystemInfo | undefined;
}

const Ctx = createContext<AppState | null>(null);

function stored(key: string): number | null {
  try {
    const v = window.localStorage.getItem(key);
    return v ? Number(v) : null;
  } catch {
    return null;
  }
}
function store(key: string, value: number | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, String(value));
  } catch {
    /* storage unavailable: preference simply isn't remembered */
  }
}

export function AppProvider({ children }: { children: ReactNode }) {
  const projectsQ = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const usersQ = useQuery({ queryKey: ["users"], queryFn: () => api.get<DemoUser[]>("/users") });
  const systemQ = useQuery({ queryKey: ["system"], queryFn: () => api.get<SystemInfo>("/system/info") });
  const [projectId, setPid] = useState<number | null>(() => stored("bs.project"));
  const [userId, setUid] = useState<number | null>(() => stored("bs.user") ?? 5);

  const projects = projectsQ.data ?? [];
  const users = usersQ.data ?? [];
  useEffect(() => {
    if (projects.length && !projects.some((p) => p.id === projectId)) setPid(projects[0].id);
  }, [projects, projectId]);

  const user = users.find((u) => u.id === userId) ?? null;
  setDemoUser(user ? user.id : null);

  const value = useMemo<AppState>(
    () => ({
      projectId,
      setProjectId: (id) => {
        setPid(id);
        store("bs.project", id);
      },
      projects,
      user,
      users,
      setUserId: (id) => {
        setUid(id);
        store("bs.user", id);
        setDemoUser(id);
      },
      can: (perm) => !!user?.permissions.includes(perm),
      system: systemQ.data,
    }),
    [projectId, projects, user, users, systemQ.data],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp outside AppProvider");
  return v;
}
