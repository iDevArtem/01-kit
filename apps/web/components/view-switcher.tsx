"use client";

import { LayoutGrid, List, Table2 } from "lucide-react";
import { SegmentedControl } from "@zeroone-delivery/ui";

const icons = { cards: LayoutGrid, list: List, table: Table2 };
export type View = keyof typeof icons;

export function ViewSwitcher<T extends View>({ label, options, value, change, className }: {
  label: string;
  options: readonly { value: T; name: string }[];
  value: T;
  change: (view: T) => void;
  className?: string;
}) {
  return (
    <SegmentedControl hideLabel layout="inline" label={label} value={value} className={className}
      onValueChange={(next) => {
        const found = options.find((item) => item.value === next);
        if (found) change(found.value);
      }}
      options={options.map(({ value, name }) => {
        const Icon: typeof LayoutGrid = icons[value];
        return {
          value,
          label: <span title={name}><Icon aria-hidden="true" size={17} /><span className="sr-only">{name}</span></span>,
        };
      })}
    />
  );
}
