import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { locales } from "@/lib/i18n";
import { copyFor } from "./labels";
import { Layouts } from "./layouts";
import { defaults, filterProjects, groupProjects, samples, toggleProject, type Filters } from "./projects";

describe("shared layout data", () => {
  const select = (patch: Partial<Filters>) => filterProjects(samples, { ...defaults, ...patch }, copyFor("en"));

  it("keeps active and archived projects separate, preserving favorites on restore", () => {
    const id = samples[0].id;
    const favorites = { ...defaults, folder: "favView" } as const;
    const archived = toggleProject(samples, id, "archived");
    const t = copyFor("en");
    expect(filterProjects(archived, favorites, t)).toEqual([samples[1]]);
    expect(filterProjects(archived, defaults, t)).not.toContain(archived[0]);
    expect(filterProjects(archived, { ...defaults, folder: "archiveView" }, t)).toContain(archived[0]);
    expect(toggleProject(archived, id, "archived")).toEqual(samples);
    const changed = toggleProject(samples, id, "starred");
    expect(filterProjects(changed, favorites, t)).toEqual([samples[1]]);
    expect(filterProjects(samples, favorites, t)).toEqual(samples.slice(0, 2));
    expect(changed[1]).toBe(samples[1]);
  });

  it("combines search, folder and phase before grouping non-empty sections", () => {
    const filters = { ...defaults, order: "phase" } as const;
    const all = select(filters);
    const grouped = groupProjects(all, filters);
    expect(grouped.map(({ key, items }) => [key, items.length])).toEqual([
      ["activeView", 4],
      ["paused", 1],
      ["doneView", 1],
    ]);
    const subset = select({ query: "  PeAk  ", phase: "paused" });
    expect(groupProjects(subset, filters)).toEqual([{ key: "paused", items: [samples[2]] }]);
    expect(select({ query: "peak", folder: "favView" })).toEqual([]);
    expect(select({ query: "peak", phase: "activeView" })).toEqual([]);
  });

  it.each(["recentView", "progress", "alphaView", "phase"] as const)("keeps %s order across views", (order) => {
    const filters = { ...defaults, order };
    const cards = select(filters);
    expect(groupProjects(cards, filters).flatMap((group) => group.items)).toEqual(cards);
  });

  it("respects explicit sort order across phases without changing the original data", () => {
    const filters = { ...defaults, order: "progress" } as const;
    const ordered = select(filters);
    expect(ordered.map((p) => p.progress)).toEqual([100, 85, 76, 54, 45, 32]);
    expect(groupProjects(ordered, filters)).toEqual([{ key: "allView", items: ordered }]);
    expect(select({ order: "alphaView" })[0].name).toBe("Bloom");
    expect(select({})[0].name).toBe("Orbit Studio");
  });
});

for (const locale of locales) {
  const t = copyFor(locale);
  it(`renders ${locale} layouts with direct choices and searchable localized categories`, () => {
    const html = renderToStaticMarkup(<Layouts t={t} />);
    expect(html.match(/<article\b/g)).toHaveLength(6);
    expect(html).not.toContain("Mono Lab");
    expect(html).not.toContain("<select");
    for (const label of [t.cards, t.listView, t.tableView, t.dataState, t.phase, t.orderView, t.favView]) {
      expect(html).toContain(label);
    }
    expect(filterProjects(samples, { ...defaults, query: t.designKind.toUpperCase() }, t)).toEqual([samples[1]]);
  });
}
