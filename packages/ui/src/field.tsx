import type { ReactNode } from 'react';

import { joinClassNames } from './utils';

export const controlClassNames =
  'type-body min-w-0 min-h-control-touch w-full rounded-control border border-border bg-surface-subtle px-4 text-foreground transition-[background-color,border-color,color] duration-fast ease-standard placeholder:text-foreground-muted hover:border-border-strong hover:bg-surface disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-foreground-disabled tablet:min-h-control';

export interface FieldProps {
  children: ReactNode;
  className?: string | undefined;
  controlId: string;
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
  required?: boolean | undefined;
}

export function getFieldDescriptionIds(
  controlId: string,
  description: ReactNode,
  error: ReactNode,
  describedBy?: string,
) {
  return (
    [
      describedBy,
      description ? `${controlId}-description` : undefined,
      error ? `${controlId}-error` : undefined,
    ]
      .filter(Boolean)
      .join(' ') || undefined
  );
}

export function Field({
  children,
  className,
  controlId,
  description,
  error,
  label,
  required,
}: FieldProps) {
  return (
    <div className={joinClassNames('grid min-w-0 gap-2', className)}>
      {label ? (
        <label className="type-label w-fit text-foreground" htmlFor={controlId}>
          {label}
          {required ? (
            <span aria-hidden="true" className="ml-1 text-danger">
              *
            </span>
          ) : null}
        </label>
      ) : null}
      {children}
      {description ? (
        <p
          className="type-body-small text-pretty text-foreground-muted"
          id={`${controlId}-description`}
        >
          {description}
        </p>
      ) : null}
      {error ? (
        <p className="type-body-small text-pretty text-danger" id={`${controlId}-error`}>
          {error}
        </p>
      ) : null}
    </div>
  );
}
