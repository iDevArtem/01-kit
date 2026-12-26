import { Check } from 'lucide-react';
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
        'kit-choice group inline-flex items-center gap-1.5',
        disabled ? 'cursor-not-allowed' : 'cursor-pointer',
        className,
      )}
    >
      <span className="relative flex size-4 shrink-0">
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
        <Check aria-hidden="true" size={16} className="kit-radio-mark pointer-events-none" />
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
      className={joinClassNames('kit-radio-group grid min-w-0 gap-2', className)}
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
            ? 'flex flex-wrap items-start gap-1.5'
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
