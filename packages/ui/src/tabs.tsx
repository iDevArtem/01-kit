'use client';

import { useId, useState, type ReactNode } from 'react';
import { nextIndex } from './navigation-keys';

export interface TabItem {
  label: string;
  value: string;
  content: ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  label: string;
  items: readonly TabItem[];
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
}

export function Tabs({ label, items, value, defaultValue, onValueChange }: TabsProps) {
  const id = useId();
  const [internal, setInternal] = useState(defaultValue);
  const selected = items.find((item) => !item.disabled && item.value === (value ?? internal))
    ?? items.find((item) => !item.disabled);

  function select(item: TabItem) {
    if (item === selected || item.disabled) return;
    if (value === undefined) setInternal(item.value);
    onValueChange?.(item.value);
  }

  return (
    <div className="kit-tabs">
      <div role="tablist" aria-label={label}>
        {items.map((item, index) => (
          <button key={item.value} role="tab" type="button" className="type-label" disabled={item.disabled}
            id={`${id}-tab-${index}`} aria-controls={`${id}-panel-${index}`}
            aria-selected={item === selected} tabIndex={item === selected ? 0 : -1}
            onClick={() => select(item)}
            onKeyDown={(event) => {
              const next = nextIndex(items, index, event.key, 'horizontal');
              if (next === -1) return;
              event.preventDefault();
              document.getElementById(`${id}-tab-${next}`)?.focus();
              select(items[next]);
            }}>
            {item.label}
          </button>
        ))}
      </div>
      {items.map((item, index) => (
        <div key={item.value} role="tabpanel" tabIndex={0} hidden={item !== selected}
          id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`}>
          {item.content}
        </div>
      ))}
    </div>
  );
}
