import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import * as ui from "@zeroone-delivery/ui";
import { locales } from "@/lib/i18n";
import { Example, groups, names } from "./examples";
import { Tokens, Typography } from "./foundations";
import { Forms, hasChanges, initialProject, prepareProject } from "./forms";
import { copyFor } from "./labels";

it("indexes each public UI component exactly once", () => {
  const exported = Object.keys(ui).sort();
  expect([...names].sort()).toEqual(exported);
  expect(Object.values(groups).flat().sort()).toEqual(exported);
});

for (const locale of locales) {
  const t = copyFor(locale);
  describe(locale, () => {
    it.each(names)("renders %s with its own usage example", (name) => {
      const html = renderToStaticMarkup(<Example name={name} t={t} />);
      expect(html).toContain(`data-example="${name}"`);
      expect(html).toContain(t.settings);
      expect(html).toContain(`&lt;${name} `);
      expect(html).not.toContain("undefined");
      // The picker retains a non-interactive form control for submission only.
      const longList = ["Select", "Text", "Heading"].includes(name);
      expect(html.match(/role="combobox"/g) ?? []).toHaveLength(longList ? 1 : 0);
      for (const field of html.match(/<select\b[^>]*>/g) ?? []) {
        expect(field).toContain('aria-hidden="true"');
        expect(field).toMatch(/tabindex="-1"/i);
      }
    });
    it("copies working toggles and translates the labels of state values", () => {
      const example = (name: keyof typeof ui) => renderToStaticMarkup(<Example name={name} t={t} />);
      expect(example("Chip")).toContain("onSelect={() =&gt; setSelected(!selected)}");
      expect(example("Checkbox")).toContain("onChange={() =&gt; setMixed(false)}");
      for (const label of [t.zero, t.loadingState, t.errorState]) expect(example("ContentState")).toContain(label);
    });
    it("exposes all button variants and sizes as two single-choice groups", () => {
      const html = renderToStaticMarkup(<Example name="Button" t={t} />);
      const groups: string[] = html.match(/<fieldset[^>]*>.*?<\/fieldset>/gs) ?? [];
      expect(groups).toHaveLength(2);
      for (const [index, options, selected] of [
        [0, ["primary", "secondary", "ghost", "danger"], "primary"],
        [1, ["sm", "md", "lg"], "md"],
      ] as const) {
        const group = groups[index];
        expect(group).toContain(index === 0 ? t.variant : t.size);
        expect(group.match(/type="radio"/g)).toHaveLength(options.length);
        for (const value of options) expect(group).toContain(`value="${value}"`);
        expect(group).toContain(`checked="" value="${selected}"`);
      }
    });
    it("uses one-click choices and a bounded slider in the project form", () => {
      const html = renderToStaticMarkup(<Forms t={t} saved={initialProject} draft={initialProject}
        setDraft={() => {}} onSave={() => {}} />);
      expect(html).toContain(t.projectName);
      expect(html).toContain(t.members);
      expect(html).toContain(t.cover);
      expect(html).toContain(t.panel);
      expect(html).toContain(t.modal);
      expect(html).not.toContain("<select");
      expect(html.match(/type="radio"/g)).toHaveLength(6);
      expect(html).toContain('aria-valuetext="76%"');
      expect(html).toContain('max="99"');
    });
    it("renders localized specimens and only existing tokens", () => {
      const html = renderToStaticMarkup(<Typography t={t} />);
      expect(html).toContain(t.sample);
      const css = readFileSync(new URL("../../../../../packages/design-tokens/src/tokens.css", import.meta.url), "utf8");
      for (const palette of [true, false]) {
        const tokens = renderToStaticMarkup(<Tokens t={t} palette={palette} />);
        const keys = Array.from(tokens.matchAll(/data-token="([^"]+)"/g), (match) => match[1]);
        expect(keys.length).toBeGreaterThan(0);
        expect(new Set(keys).size).toBe(keys.length);
        for (const key of keys) expect(css, key).toContain(`${key}:`);
      }
    });
  });
}

it("rejects whitespace names and trims only on save", () => {
  const draft = { ...initialProject, name: " Test  ", notes: " abc " };
  expect(prepareProject({ ...draft, name: "   " })).toBeNull();
  expect(prepareProject(draft)).toEqual({ ...draft, name: "Test", notes: "abc" });
  expect(draft.notes).toBe(" abc ");
});

it("confirms changed fields and membership but ignores selection order", () => {
  const saved = initialProject;
  expect(hasChanges({ ...saved, members: [...saved.members].reverse() }, saved)).toBe(false);
  for (const change of [{ name: "" }, { notes: "text" }, { phase: "done" }, { progress: 0 },
    { cover: "0" }, { members: [] }, { members: ["Alex", "Sam"] }]) {
    expect(hasChanges({ ...saved, ...change }, saved)).toBe(true);
  }
});
