'use client';

import { useId, useState } from 'react';
import type { ReactNode } from 'react';

import { joinClassNames } from './utils';

export interface SegmentedControlOption {
  disabled?: boolean;
  label: ReactNode;
  value: string;
}

export interface SegmentedControlProps {
  className?: string;
  layout?: 'wrap' | 'adaptive' | 'inline';
  defaultValue?: string;
  disabled?: boolean;
  hideLabel?: boolean;
  label: string;
  name?: string;
  onValueChange?: (value: string) => void;
  options: ReadonlyArray<SegmentedControlOption>;
  value?: string;
}

export function SegmentedControl({
  className,
  layout = 'wrap',
  defaultValue,
  disabled = false,
  hideLabel = false,
  label,
  name,
  onValueChange,
  options,
  value,
}: SegmentedControlProps) {
  const generatedName = useId();
  const [internalValue, setInternalValue] = useState(
    defaultValue ?? options[0]?.value ?? '',
  );
  const selectedValue = value ?? internalValue;

  function select(nextValue: string) {
    if (value === undefined) {
      setInternalValue(nextValue);
    }
    onValueChange?.(nextValue);
  }

  return (
    <fieldset
      data-segments={layout}
      className={joinClassNames('grid min-w-0 max-w-full gap-2', className)}
      disabled={disabled}
    >
      <legend
        className={joinClassNames('type-label text-foreground', hideLabel && 'sr-only')}
      >
        {label}
      </legend>
      <div className="inline-flex w-fit max-w-full justify-self-start mt-2 rounded-lg border border-border bg-surface-muted p-1 shadow-sm">
        {options.map((option) => (
          <label
            className={joinClassNames(
              'relative min-w-0 flex-auto',
              option.disabled || disabled ? 'cursor-not-allowed' : 'cursor-pointer',
            )}
            key={option.value}
          >
            <input
              checked={selectedValue === option.value}
              className="peer sr-only"
              disabled={option.disabled}
              name={name ?? generatedName}
              onChange={() => select(option.value)}
              type="radio"
              value={option.value}
            />
            <span
              className={joinClassNames(
                'type-label flex min-h-control items-center justify-center text-center [overflow-wrap:anywhere] rounded-md border border-transparent px-4 text-foreground-muted tablet:min-h-control-sm tablet:px-3',
                'transition-[background-color,color,box-shadow] duration-fast ease-standard',
                'peer-checked:border-border peer-checked:bg-accent-subtle peer-checked:text-accent-active peer-checked:shadow-sm',
                'peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus',
                'peer-disabled:text-foreground-disabled',
              )}
            >
              {option.label}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
