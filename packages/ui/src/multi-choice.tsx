'use client';

import { useId, type ReactNode } from 'react';
import { Checkbox } from './checkbox';

export interface MultiChoiceProps {
  label: string;
  name?: string;
  options: readonly { value: string; label: ReactNode; disabled?: boolean }[];
  value: readonly string[];
  onValueChange: (values: string[]) => void;
  disabled?: boolean;
  error?: string;
}

export function MultiChoice({
  label, name, options, value, onValueChange, disabled, error,
}: MultiChoiceProps) {
  const id = useId();
  return (
    <fieldset
      className="kit-multi"
      disabled={disabled}
      aria-invalid={error ? true : undefined}
      aria-describedby={error ? id : undefined}
    >
      <legend className="type-label">{label}</legend>
      <div>
        {options.map((option) => (
          <Checkbox
            key={option.value}
            {...option}
            name={name}
            disabled={disabled || option.disabled}
            checked={value.includes(option.value)}
            onChange={(event) => onValueChange(event.target.checked
              ? [...value, option.value]
              : value.filter((item) => item !== option.value))}
          />
        ))}
      </div>
      {error && <p id={id} className="type-body-small text-danger">{error}</p>}
    </fieldset>
  );
}
