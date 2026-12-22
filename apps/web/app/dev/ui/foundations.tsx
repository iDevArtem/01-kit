import { useEffect, useRef, useState } from "react";
import { Heading, Input, Text } from "@zeroone-delivery/ui";
import { headings, texts } from "./examples";
import type { Labels } from "./labels";
import { CopyButton } from "./shared";
import s from "./catalog.module.css";

const surfaces = ["background", "background-subtle", "surface", "surface-subtle", "surface-muted",
  "surface-elevated", "surface-overlay", "overlay-scrim", "border", "border-strong", "border-focus", "border-danger", "divider"];
const colors = {
  accent: ["accent", "accent-hover", "accent-active", "accent-subtle", "accent-foreground", "focus"],
  foreground: ["foreground", "foreground-secondary", "foreground-muted", "foreground-disabled"],
  surface: surfaces,
  status: ["success", "success-subtle", "warning", "warning-subtle", "info", "info-subtle",
    "danger", "danger-hover", "danger-subtle", "danger-foreground"],
};
const dimensions = {
  controls: ["control-height-sm", "control-height", "control-height-touch", "icon-size-sm", "icon-size-md", "icon-size-lg"],
  spacing: [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24].map((v) => `space-${v}`),
  radii: ["xs", "sm", "md", "control", "lg", "panel", "xl", "2xl", "full"].map((v) => `radius-${v}`),
};

export function Tokens({ t, palette }: { t: Labels; palette: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = ref.current!;
    const css = getComputedStyle(root);
    for (const node of root.querySelectorAll<HTMLElement>("[data-token]")) {
      node.textContent = css.getPropertyValue(node.dataset.token!).trim();
    }
  });
  return (
    <div ref={ref} className={s.foundations}>
      {Object.entries(palette ? colors : dimensions).map(([label, roles]) => (
        <section key={label}>
          <h2>{t[label as keyof Labels]}</h2>
          <div className={s.tokens}>
            {roles.map((role: string) => {
              const token = `--kit-${palette ? "color-" : ""}${role}`;
              const value = `var(${token})`;
              const radius = role.startsWith("radius");
              return (
                <CopyButton key={token} value={value} t={t}>
                  <span className={s.swatch} style={palette ? { background: value } : undefined}>
                    {!palette && <i style={radius ? { borderRadius: value, height: 40, width: 52 } : { width: value }} />}
                  </span>
                  <code>{role}</code>
                  <small data-token={token} />
                </CopyButton>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}

export function Typography({ t }: { t: Labels }) {
  const [sample, setSample] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = ref.current!;
    function measure() {
      for (const row of root.children) {
        const css = getComputedStyle(row.lastElementChild!);
        row.querySelector("small")!.textContent = `${css.fontSize} / ${css.lineHeight} · ${css.fontWeight}`;
      }
    }
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    return () => observer.disconnect();
  }, []);
  return (
    <section className={s.specimens}>
      <Input label={t.demoText} placeholder={t.sample} value={sample} onChange={(e) => setSample(e.target.value)} />
      <div ref={ref}>
        {headings.map((variant) => (
          <div key={variant}>
            <code>{variant}<small /></code>
            <Heading variant={variant}>{sample || t.sample}</Heading>
          </div>
        ))}
        {texts.map((variant) => (
          <div key={variant}>
            <code>{variant}<small /></code>
            <Text variant={variant}>{sample || t.sample}</Text>
          </div>
        ))}
      </div>
    </section>
  );
}
