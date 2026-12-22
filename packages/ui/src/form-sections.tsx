'use client';

import { ChevronDown } from 'lucide-react';
import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { Badge } from './badge';

export interface FormSectionsProps {
  sections: readonly {
    value: string;
    label: string;
    icon?: ReactNode;
    count?: number;
    content: ReactNode;
  }[];
  defaultOpen?: string;
}

export function FormSections({ sections, defaultOpen }: FormSectionsProps) {
  const id = useId();
  const [active, setActive] = useState<string | undefined>(defaultOpen);
  const root = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (active && root.current?.contains(document.activeElement)) {
      root.current.scrollIntoView({ block: 'nearest' });
    }
  }, [active]);

  return (
    <div className="kit-sections" ref={root}>
      <div>
        {sections.map(({ value, label, icon, count }, i) => (
          <button
            key={value}
            id={`${id}-trigger-${i}`}
            type="button"
            className="type-label"
            aria-expanded={active === value}
            aria-controls={`${id}-panel-${i}`}
            onClick={() => setActive(active === value ? undefined : value)}
          >
            {icon}<span>{label}</span>
            {count !== undefined && <Badge variant="accent">{count}</Badge>}
            <ChevronDown size={16} aria-hidden="true" />
          </button>
        ))}
      </div>
      {sections.map(({ value, content }, i) => (
        <div
          key={value}
          id={`${id}-panel-${i}`}
          role="region"
          aria-labelledby={`${id}-trigger-${i}`}
          hidden={active !== value}
          onInvalidCapture={(event) => {
            const field = event.target;
            if (!(field instanceof HTMLElement)) return;
            // All invalid controls fire synchronously, including controls in hidden panels.
            const first = field.closest('form')?.querySelector('input:invalid, select:invalid, textarea:invalid');
            if (first && first !== field) {
              event.preventDefault();
              return;
            }
            if (active === value) return;
            // Let the browser report only after the field can receive focus.
            event.preventDefault();
            setActive(value);
            requestAnimationFrame(() => {
              if (field.isConnected && field.getClientRects().length && 'reportValidity' in field &&
                  typeof field.reportValidity === 'function') field.reportValidity();
            });
          }}
        >
          {content}
        </div>
      ))}
    </div>
  );
}
