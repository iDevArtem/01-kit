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
  return (
    <Field controlId={id} label={label} className="kit-slider">
      <span aria-hidden="true" className="type-label">{value}{suffix}</span>
      <input
        id={id}
        name={name}
        type="range"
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
