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
        'group flex min-h-control-touch items-start gap-3',
        disabled ? 'cursor-not-allowed' : 'cursor-pointer',
        className,
      )}
    >
      <span className="relative mt-0.5 flex h-6 w-10 shrink-0">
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
          className="kit-switch-track pointer-events-none absolute inset-0 rounded-full border border-border-strong bg-surface-muted transition-[background-color,border-color] duration-fast ease-standard peer-checked:border-accent peer-checked:bg-accent peer-hover:border-border-focus peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus peer-disabled:border-border peer-disabled:bg-surface-muted"
        >
          <span className="kit-switch-thumb absolute left-px top-px size-5 rounded-full border border-border-strong bg-surface shadow-sm transition-transform duration-fast ease-standard peer-disabled:bg-surface-subtle" />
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
