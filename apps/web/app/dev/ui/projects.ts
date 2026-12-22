import type { Labels } from "./labels";

export const members = ["Alex Morgan", "Mia Chen", "Ivan Levin", "Nina Moore", "Tom Gray", "Sofia Park"].map(
  (name) => ({ name, id: name }),
);

export const phases = ["activeView", "paused", "doneView"] as const;
export type Phase = (typeof phases)[number];
export const folders = ["allView", "favView", "archiveView"] as const;
export type Folder = (typeof folders)[number];
export type Order = "phase" | "recentView" | "alphaView" | "progress";
export type Filters = {
  folder: Folder;
  phase: Phase | "anyView";
  query: string;
  order: Order;
};

export const defaults: Filters = { folder: "allView", phase: "anyView", query: "", order: "recentView" };

// Fusion's sample order is newest first. Only these fixtures know about projects.
const fixtures = [
  ["Orbit Studio", "projectKind", 76, [1, 0, 2], true],
  ["Forma", "designKind", 54, [3, 4, 0, 1], true],
  ["North Peak", "travelKind", 32, [2, 5], false],
  ["Pulse", "musicKind", 85, [5, 0, 3], false],
  ["Kanso", "homeKind", 100, [4, 1], false],
  ["Bloom", "shopKind", 45, [0, 5, 3], false],
  ["Mono Lab", "researchKind", 100, [0, 2], false],
] as const;

export const samples = fixtures.map(([name, kind, progress, ids, starred], id) => ({
  id,
  name,
  kind,
  progress,
  starred: Boolean(starred),
  archived: id === 6,
  cover: id % 6,
  people: ids.map((i) => members[i]),
  phase: progress === 100 ? phases[2] : id === 2 ? phases[1] : phases[0],
}));
export type Project = (typeof samples)[number];

export function inFolder(project: Project, folder: Folder) {
  if (folder === "archiveView") return project.archived;
  return !project.archived && (folder === "allView" || project.starred);
}

export function filterProjects(projects: readonly Project[], filters: Filters, t: Labels) {
  const query = filters.query.trim().toLowerCase();
  const result = projects.filter(
    (project) =>
      inFolder(project, filters.folder) &&
      (filters.phase === "anyView" || project.phase === filters.phase) &&
      `${project.name} ${t[project.kind]}`.toLowerCase().includes(query),
  );
  if (filters.order === "phase") result.sort((a, b) => phases.indexOf(a.phase) - phases.indexOf(b.phase));
  if (filters.order === "alphaView") result.sort((a, b) => a.name.localeCompare(b.name));
  if (filters.order === "progress") result.sort((a, b) => b.progress - a.progress);
  return result;
}

export function groupProjects(projects: Project[], filters: Filters) {
  if (filters.order !== "phase") return [{ key: filters.folder, items: projects }];
  return phases
    .map((key) => ({ key, items: projects.filter((p) => p.phase === key) }))
    .filter(({ items }) => items.length > 0);
}

export function toggleProject(projects: Project[], id: number, key: "starred" | "archived") {
  return projects.map((p) => (p.id === id ? { ...p, [key]: !p[key] } : p));
}
