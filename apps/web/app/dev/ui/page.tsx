"use client";

import { Cover } from "@/components/cover";
import { useEffect, useState } from "react";
import {
  Blocks, ClipboardPen, LayoutPanelTop, Moon, Palette, RotateCcw, Ruler, Sun, Type,
} from "lucide-react";
import { Badge, IconButton, SearchInput, SegmentedControl, Select } from "@zeroone-delivery/ui";
import { Mark } from "@/components/scenes";
import { LanguageChoice } from "@/components/preferences-toolbar";
import { localeOf } from "@/lib/i18n";
import { defaultLocale, name as product, slug } from "@/lib/product";
import { Example, groups, icons, names, type Name } from "./examples";
import { SilkBanner } from "./art";
import { Layouts } from "./layouts";
import { PreviewWidth } from "./shared";
import { Forms, initialProject } from "./forms";
import { Tokens, Typography } from "./foundations";
import { copyFor, type Labels } from "./labels";
import theme from "./fusion.module.css";
import s from "./catalog.module.css";

const sections = { components: Blocks, forms: ClipboardPen, layouts: LayoutPanelTop, type: Type, palette: Palette, dimensions: Ruler };
type Section = keyof typeof sections;
function Playground({ t, query }: { t: Labels; query: string }) {
  const [name, setName] = useState<Name>("Button");
  const [revision, reset] = useState(0);
  const [phone, setPhone] = useState(false);
  const matched = names.filter((item) => item.toLowerCase().includes(query.trim().toLowerCase()));
  if (!matched.length) return <p className={s.empty} role="status">{t.empty}</p>;
  const active = matched.includes(name) ? name : matched[0];
  const Icon = icons[active];
  return (
    <div className={s.browser}>
      <nav className={s.index} aria-label={t.components}>
        {Object.entries(groups).map(([key, items]) => {
          const visible = items.filter((item) => matched.includes(item));
          return visible.length > 0 && (
            <section key={key}>
              <h3 className={s.kicker}>{t[key as keyof Labels]}</h3>
              {visible.map((item) => {
                const Glyph = icons[item];
                return (
                  <button key={item} aria-current={item === active ? "true" : undefined} onClick={() => setName(item)}>
                    <Glyph size={17} />{item}
                  </button>
                );
              })}
            </section>
          );
        })}
      </nav>
      <div className={s.panel} data-phone={phone}>
        <div className={s.panelBar}>
          <h2><Icon size={20} />{active}</h2>
          <Select className={s.picker} aria-label={t.component} value={active}
            onChange={(e) => setName(e.target.value as Name)}>
            {matched.map((item) => <option key={item}>{item}</option>)}
          </Select>
          <PreviewWidth t={t} phone={phone} setPhone={setPhone} />
          <IconButton label={t.resetDemo} title={t.resetDemo} size="sm" variant="ghost" onClick={() => reset(revision + 1)}>
            <RotateCcw size={17} />
          </IconButton>
        </div>
        <Example name={active} key={`${active}-${revision}`} t={t} />
      </div>
    </div>
  );
}

export default function Catalog() {
  const [locale, setLocale] = useState(localeOf(defaultLocale));
  const [dark, setDark] = useState(false);
  const [style, setStyle] = useState("Silk");
  const [tab, setTab] = useState<Section>("components");
  const [query, setQuery] = useState("");
  const [saved, setSaved] = useState(initialProject);
  const [draft, setDraft] = useState(initialProject);
  useEffect(() => {
    setDark(document.documentElement.dataset.theme === "dark");
    function readTab() {
      const key = window.location.hash.slice(1);
      setTab(Object.hasOwn(sections, key) ? key as Section : "components");
    }
    readTab();
    window.addEventListener("hashchange", readTab);
    return () => window.removeEventListener("hashchange", readTab);
  }, []);
  const t = copyFor(locale);
  return (
    <main lang={locale} className={`kit-preview ${theme.preview} ${s.root}`} data-scheme={dark ? "dark" : "light"} data-style={style}>
      <div className={s.wrap}>
        <header className={s.header}>
          <a href="/" aria-label={product}><Mark /></a>
          <span>{t.kit}</span>
          <SegmentedControl
            layout="inline"
            className={s.quick}
            hideLabel
            label={t.style}
            value={style}
            options={["Silk", "Fusion", "Orbit"].map((value) => ({ value, label: value }))}
            onValueChange={setStyle}
          />
          <LanguageChoice className={s.quick} compact locale={locale} onChange={setLocale} />
          <IconButton variant="ghost" size="sm" label={dark ? t.toggleLight : t.toggleDark}
            onClick={() => setDark(!dark)}>
            {dark ? <Sun size={19} /> : <Moon size={18} />}
          </IconButton>
        </header>
        {style === "Silk" ? <SilkBanner title={t.system} /> :
          <Cover title={t.system} label={t.scene} kicker={slug === "01-kit" ? `01 / ${style}` : style} compact={tab === "layouts"} />}
        <div className={s.tools}>
          <nav aria-label={t.kit}>
            {(Object.keys(sections) as Section[]).map((key) => {
              const Icon = sections[key];
              return (
                <button key={key} aria-current={tab === key ? "true" : undefined} onClick={() => { window.location.hash = key; }}>
                  <Icon size={17} />{t[key]}{key === "components" && <Badge variant={tab === key ? "accent" : "neutral"}>{names.length}</Badge>}
                </button>
              );
            })}
          </nav>
          {tab === "components" && (
            <SearchInput aria-label={t.search} placeholder={t.search} clearLabel={t.clear} value={query} onValueChange={setQuery} />
          )}
        </div>
        {tab === "components" && <Playground t={t} query={query} />}
        {tab === "forms" && <Forms t={t} saved={saved} draft={draft} setDraft={setDraft} onSave={setSaved} />}
        {tab === "layouts" && <Layouts t={t} />}
        {tab === "type" && <Typography t={t} />}
        {(tab === "palette" || tab === "dimensions") && <Tokens t={t} palette={tab === "palette"} />}
      </div>
    </main>
  );
}
