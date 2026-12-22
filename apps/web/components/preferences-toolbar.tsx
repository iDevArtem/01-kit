"use client";

import { Moon, Sun } from "lucide-react";
import { SegmentedControl } from "@zeroone-delivery/ui";
import type { Locale, Preferences } from "@/lib/api";
import { languages, locales, localeOf, messages } from "@/lib/i18n";

type ToolbarProps = Preferences & {
  busy?: boolean;
  update: (changes: Partial<Preferences>) => void;
};

export function LanguageChoice({
  locale,
  busy,
  onChange,
  compact = false,
  className,
}: {
  locale: Locale;
  busy?: boolean;
  onChange: (locale: Locale) => void;
  compact?: boolean;
  className?: string;
}) {
  return (
    <SegmentedControl
      layout={compact ? "inline" : "wrap"}
      className={className}
      label={messages[locale].language}
      hideLabel={compact}
      value={locale}
      disabled={busy}
      options={locales.map((value) => ({
        value,
        label: (
          <span lang={value} title={languages[value]} aria-label={languages[value]}>
            {compact ? value.toUpperCase() : languages[value]}
          </span>
        ),
      }))}
      onValueChange={(value) => onChange(localeOf(value))}
    />
  );
}

export function PreferencesToolbar({ locale, theme, busy, update }: ToolbarProps) {
  const t = messages[locale];
  const dark = theme === "dark";
  return (
    <div className="toolbar">
      <LanguageChoice
        compact
        className="language"
        locale={locale}
        busy={busy}
        onChange={(locale) => void update({ locale })}
      />
      <button
        type="button"
        className="icon"
        aria-label={dark ? t.toggleLight : t.toggleDark}
        disabled={busy}
        onClick={() => void update({ theme: dark ? "light" : "dark" })}
      >
        {dark ? <Sun size={19} /> : <Moon size={18} />}
      </button>
    </div>
  );
}
