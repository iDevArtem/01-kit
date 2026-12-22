import { ChevronDown } from 'lucide-react';
import { forwardRef, useId } from 'react';
import type { ReactNode, SelectHTMLAttributes } from 'react';

import { controlClassNames, Field, getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
  placeholder?: string;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  {
    'aria-describedby': describedBy,
    'aria-invalid': ariaInvalid,
    children,
    className,
    description,
    error,
    id,
    label,
    placeholder,
    required,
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
        <select
          aria-describedby={getFieldDescriptionIds(
            controlId,
            description,
            error,
            describedBy,
          )}
          aria-invalid={ariaInvalid ?? (error ? true : undefined)}
          className={joinClassNames(
            controlClassNames,
            'appearance-none pr-10',
            Boolean(error) &&
              'border-border-danger bg-danger-subtle hover:border-border-danger',
          )}
          id={controlId}
          ref={ref}
          required={required}
          {...props}
        >
          {placeholder ? (
            <option disabled value="">
              {placeholder}
            </option>
          ) : null}
          {children}
        </select>
        <ChevronDown
          aria-hidden="true"
          className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-foreground-muted"
          size={16}
          strokeWidth={1.75}
        />
      </div>
    </Field>
  );
});
