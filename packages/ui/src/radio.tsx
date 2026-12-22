import { useId } from 'react';
import type { FieldsetHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';

import { ChoiceText } from './choice-text';
import { getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface RadioProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  description?: ReactNode;
  label: ReactNode;
}

export function Radio({
  'aria-describedby': describedBy,
  className,
  description,
  disabled,
  id,
  label,
  ...props
}: RadioProps) {
  const generatedId = useId();
  const controlId = id ?? generatedId;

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
          aria-describedby={getFieldDescriptionIds(
            controlId,
            description,
            undefined,
            describedBy,
          )}
          className="kit-choice-input peer absolute inset-0 m-0 cursor-inherit appearance-none rounded-full opacity-0"
          disabled={disabled}
          id={controlId}
          type="radio"
        />
        <span
          aria-hidden="true"
          className="kit-radio-visual pointer-events-none absolute inset-0 flex items-center justify-center rounded-full border border-border-strong bg-surface-subtle transition-[background-color,border-color] duration-fast ease-standard peer-checked:border-accent peer-checked:bg-accent-subtle peer-hover:border-border-focus peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus peer-disabled:border-border peer-disabled:bg-surface-muted"
        >
          <span className="kit-radio-dot size-2 rounded-full bg-accent transition-opacity duration-fast" />
        </span>
      </span>
      <ChoiceText
        description={description}
        disabled={disabled}
        id={controlId}
        label={label}
      />
    </label>
  );
}

export interface RadioGroupProps extends FieldsetHTMLAttributes<HTMLFieldSetElement> {
  description?: ReactNode;
  error?: ReactNode;
  label: ReactNode;
  orientation?: 'horizontal' | 'vertical';
}

export function RadioGroup({
  'aria-describedby': describedBy,
  children,
  className,
  description,
  error,
  label,
  orientation = 'vertical',
  ...props
}: RadioGroupProps) {
  const groupId = useId();

  return (
    <fieldset
      aria-describedby={getFieldDescriptionIds(groupId, description, error, describedBy)}
      aria-invalid={error ? true : undefined}
      className={joinClassNames('grid min-w-0 gap-3', className)}
      {...props}
    >
      <legend className="type-label text-foreground">{label}</legend>
      {description ? (
        <p
          className="type-body-small text-foreground-muted"
          id={`${groupId}-description`}
        >
          {description}
        </p>
      ) : null}
      <div
        className={joinClassNames(
          orientation === 'horizontal'
            ? 'flex flex-wrap items-start gap-x-6 gap-y-2'
            : 'grid gap-2',
        )}
      >
        {children}
      </div>
      {error ? (
        <p className="type-body-small text-danger" id={`${groupId}-error`}>
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
