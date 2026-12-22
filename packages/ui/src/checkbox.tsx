'use client';

import { Check, Minus } from 'lucide-react';
import { forwardRef, useEffect, useId, useImperativeHandle, useRef } from 'react';
import type { InputHTMLAttributes, ReactNode } from 'react';

import { ChoiceText } from './choice-text';
import { getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface CheckboxProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  'type'
> {
  description?: ReactNode;
  error?: ReactNode;
  indeterminate?: boolean;
  label: ReactNode;
}

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  {
    'aria-describedby': describedBy,
    className,
    description,
    disabled,
    error,
    id,
    indeterminate = false,
    label,
    ...props
  },
  forwardedRef,
) {
  const generatedId = useId();
  const controlId = id ?? generatedId;
  const inputRef = useRef<HTMLInputElement>(null);

  useImperativeHandle(forwardedRef, () => inputRef.current as HTMLInputElement);

  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.indeterminate = indeterminate;
    }
  }, [indeterminate]);

  const Mark = indeterminate ? Minus : Check;

  return (
    <label
      className={joinClassNames(
        'group flex min-h-control-touch items-start gap-3',
        disabled ? 'cursor-not-allowed' : 'cursor-pointer',
        className,
      )}
    >
      <span className="relative mt-1 flex size-5 shrink-0">
        <input
          {...props}
          aria-checked={indeterminate ? 'mixed' : undefined}
          aria-describedby={getFieldDescriptionIds(
            controlId,
            description,
            error,
            describedBy,
          )}
          aria-invalid={error ? true : undefined}
          className="kit-choice-input peer absolute inset-0 m-0 cursor-inherit appearance-none rounded-xs opacity-0"
          data-indeterminate={indeterminate || undefined}
          disabled={disabled}
          id={controlId}
          ref={inputRef}
          type="checkbox"
        />
        <span
          aria-hidden="true"
          className={joinClassNames(
            'kit-checkbox-visual pointer-events-none absolute inset-0 flex items-center justify-center rounded-xs border bg-surface-subtle text-accent-foreground',
            'transition-[background-color,border-color,color] duration-fast ease-standard',
            'peer-checked:border-accent peer-checked:bg-accent peer-data-[indeterminate=true]:border-accent peer-data-[indeterminate=true]:bg-accent',
            'peer-hover:border-border-focus',
            'peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus',
            'peer-disabled:border-border peer-disabled:bg-surface-muted peer-disabled:text-foreground-disabled',
            error ? 'border-border-danger' : 'border-border-strong',
          )}
        >
          <Mark
            className="kit-checkbox-mark transition-opacity duration-fast"
            size={14}
            strokeWidth={2.25}
          />
        </span>
      </span>
      <ChoiceText
        description={description}
        disabled={disabled}
        error={error}
        id={controlId}
        label={label}
      />
    </label>
  );
});
