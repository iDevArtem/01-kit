import { forwardRef, useId } from 'react';
import type { InputHTMLAttributes, ReactNode } from 'react';

import { controlClassNames, Field, getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'size'> {
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
  leadingIcon?: ReactNode;
  trailingSlot?: ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  {
    'aria-describedby': describedBy,
    'aria-invalid': ariaInvalid,
    className,
    description,
    error,
    id,
    label,
    leadingIcon,
    required,
    trailingSlot,
    ...props
  },
  ref,
) {
  const generatedId = useId();
  const controlId = id ?? generatedId;

  return (
    <Field
      className={className}
      controlId={controlId}
      description={description}
      error={error}
      label={label}
      required={required}
    >
      <div className="relative">
        {leadingIcon ? (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-foreground-secondary"
          >
            {leadingIcon}
          </span>
        ) : null}
        <input
          aria-describedby={getFieldDescriptionIds(
            controlId,
            description,
            error,
            describedBy,
          )}
          aria-invalid={ariaInvalid ?? (error ? true : undefined)}
          className={joinClassNames(
            controlClassNames,
            Boolean(error) &&
              'border-border-danger bg-danger-subtle hover:border-border-danger',
            Boolean(leadingIcon) && 'pl-10',
            Boolean(trailingSlot) && 'pr-12',
          )}
          id={controlId}
          ref={ref}
          required={required}
          {...props}
        />
        {trailingSlot ? (
          <span className="absolute inset-y-0 right-1 flex items-center">
            {trailingSlot}
          </span>
        ) : null}
      </div>
    </Field>
  );
});
