import { forwardRef, useId } from 'react';
import type { ReactNode, TextareaHTMLAttributes } from 'react';

import { controlClassNames, Field, getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  {
    'aria-describedby': describedBy,
    'aria-invalid': ariaInvalid,
    className,
    description,
    error,
    id,
    label,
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
      <textarea
        aria-describedby={getFieldDescriptionIds(
          controlId,
          description,
          error,
          describedBy,
        )}
        aria-invalid={ariaInvalid ?? (error ? true : undefined)}
        className={joinClassNames(
          controlClassNames,
          'min-h-16 resize-y py-2',
          Boolean(error) &&
            'border-border-danger bg-danger-subtle hover:border-border-danger',
        )}
        id={controlId}
        ref={ref}
        required={required}
        {...props}
      />
    </Field>
  );
});
