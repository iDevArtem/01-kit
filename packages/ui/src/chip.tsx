'use client';

import { X } from 'lucide-react';
import type { HTMLAttributes, ReactNode } from 'react';

import { joinClassNames } from './utils';

export interface ChipProps extends Omit<HTMLAttributes<HTMLSpanElement>, 'onSelect'> {
  children: ReactNode;
  disabled?: boolean;
  onRemove?: () => void;
  onSelect?: () => void;
  removeLabel?: string;
  selected?: boolean;
}

export function Chip({
  children,
  className,
  disabled = false,
  onRemove,
  onSelect,
  removeLabel = 'Remove chip',
  selected = false,
  ...props
}: ChipProps) {
  const rootClassName = joinClassNames(
    'type-label inline-flex min-h-control items-center overflow-hidden rounded-full border tablet:min-h-control-sm',
    'transition-[background-color,border-color,color,box-shadow] duration-fast ease-standard',
    selected
      ? 'border-accent bg-accent-subtle text-accent-active shadow-sm'
      : 'border-border bg-surface-subtle text-foreground-secondary shadow-sm',
    disabled && 'border-border bg-surface-muted text-foreground-disabled shadow-none',
    className,
  );
  const labelClassName = joinClassNames(
    'inline-flex min-h-control items-center px-3 tablet:min-h-control-sm',
    onSelect && !disabled && 'hover:bg-surface-muted focus-visible:-outline-offset-2',
  );

  return (
    <span className={rootClassName} {...props}>
      {onSelect ? (
        <button
          aria-pressed={selected}
          className={labelClassName}
          disabled={disabled}
          onClick={onSelect}
          type="button"
        >
          {children}
        </button>
      ) : (
        <span className={labelClassName}>{children}</span>
      )}
      {onRemove ? (
        <button
          aria-label={removeLabel}
          className="mr-1 inline-flex focus-visible:-outline-offset-2 size-control-sm items-center justify-center rounded-full text-current transition-colors duration-fast hover:bg-surface-muted disabled:cursor-not-allowed tablet:size-8"
          disabled={disabled}
          onClick={onRemove}
          type="button"
        >
          <X aria-hidden="true" size={14} strokeWidth={1.75} />
        </button>
      ) : null}
    </span>
  );
}
