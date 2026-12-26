'use client';

import { useId } from 'react';
import { Field } from './field';

export interface SliderProps {
  label: string;
  name?: string;
  value: number;
  onValueChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  suffix?: string;
  disabled?: boolean;
}

export function Slider({
  label, name, value, onValueChange, min = 0, max = 100, step = 1, suffix = '', disabled,
}: SliderProps) {
  const id = useId();
  const fraction = max > min ? Math.max(0, Math.min(1, (value - min) / (max - min))) : 0;
  return (
    <Field controlId={id} label={label} className="kit-slider">
      <span aria-hidden="true" className="type-label">{value}{suffix}</span>
      <input
        id={id}
        name={name}
        type="range"
        style={{ backgroundSize: String(fraction * 100) + "% 6px, 100% 6px" }}
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={suffix ? `${value}${suffix}` : undefined}
        disabled={disabled}
        onChange={(event) => onValueChange(event.target.valueAsNumber)}
      />
    </Field>
  );
}
