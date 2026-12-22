import type { ReactNode } from 'react';

import { joinClassNames } from './utils';

interface ChoiceTextProps {
  description?: ReactNode;
  disabled?: boolean | undefined;
  error?: ReactNode;
  id: string;
  label: ReactNode;
}

export function ChoiceText({ description, disabled, error, id, label }: ChoiceTextProps) {
  return (
    <span className="grid min-w-0 gap-1">
      <span
        className={joinClassNames(
          'type-body-small font-medium text-foreground',
          disabled && 'text-foreground-disabled',
        )}
      >
        {label}
      </span>
      {description ? (
        <span
          className={joinClassNames(
            'type-body-small text-pretty text-foreground-muted',
            disabled && 'text-foreground-disabled',
          )}
          id={`${id}-description`}
        >
          {description}
        </span>
      ) : null}
      {error ? (
        <span className="type-body-small text-pretty text-danger" id={`${id}-error`}>
          {error}
        </span>
      ) : null}
    </span>
  );
}
