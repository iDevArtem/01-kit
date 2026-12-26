import { useId } from 'react';
import type { InputHTMLAttributes, ReactNode } from 'react';

import { ChoiceText } from './choice-text';
import { getFieldDescriptionIds } from './field';
import { joinClassNames } from './utils';

export interface SwitchProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  description?: ReactNode;
  label: ReactNode;
}

export function Switch({
  'aria-describedby': describedBy,
  className,
  description,
  disabled,
  id,
  label,
  ...props
}: SwitchProps) {
  const generatedId = useId();
  const controlId = id ?? generatedId;

  return (
    <label
      className={joinClassNames(
        'kit-switch group flex min-h-control items-center gap-2',
        disabled ? 'cursor-not-allowed' : 'cursor-pointer',
        className,
      )}
    >
      <span className="relative flex h-5 w-9 shrink-0">
        <input
          {...props}
          aria-describedby={getFieldDescriptionIds(
            controlId,
            description,
            undefined,
            describedBy,
          )}
          className="kit-switch-input peer absolute inset-0 m-0 cursor-inherit appearance-none rounded-full opacity-0"
          disabled={disabled}
          id={controlId}
          role="switch"
          type="checkbox"
        />
        <span
          aria-hidden="true"
          className="kit-switch-track pointer-events-none absolute inset-0 rounded-full bg-border-strong transition-[background-color,border-color] duration-fast ease-standard peer-checked:bg-accent peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus peer-disabled:bg-surface-muted"
        >
          <span className="kit-switch-thumb absolute left-0.5 top-0.5 size-4 rounded-full bg-surface shadow-sm transition-transform duration-fast ease-standard peer-disabled:bg-surface-subtle" />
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
