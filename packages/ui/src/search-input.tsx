'use client';

import { Search, X } from 'lucide-react';
import { useRef, useState } from 'react';
import type { ChangeEvent, InputHTMLAttributes, ReactNode } from 'react';

import { IconButton } from './icon-button';
import { Input } from './input';

export interface SearchInputProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  'defaultValue' | 'type' | 'value'
> {
  clearLabel?: string;
  defaultValue?: string;
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
  onValueChange?: (value: string) => void;
  value?: string;
}

export function SearchInput({
  clearLabel = 'Clear search',
  defaultValue = '',
  onChange,
  onValueChange,
  value,
  ...props
}: SearchInputProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [internalValue, setInternalValue] = useState(defaultValue);
  const currentValue = value ?? internalValue;

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    if (value === undefined) {
      setInternalValue(event.target.value);
    }
    onChange?.(event);
    onValueChange?.(event.target.value);
  }

  function handleClear() {
    const input = inputRef.current;
    if (!input) return;
    // Use the native setter so React observes the same input event as a keyboard edit.
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
    setter?.call(input, '');
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.focus();
  }

  return (
    <Input
      {...props}
      leadingIcon={<Search size={16} strokeWidth={1.75} />}
      onChange={handleChange}
      ref={inputRef}
      trailingSlot={
        currentValue && !props.disabled && !props.readOnly ? (
          <IconButton label={clearLabel} onClick={handleClear} size="sm" variant="ghost">
            <X aria-hidden="true" size={16} strokeWidth={1.75} />
          </IconButton>
        ) : undefined
      }
      data-kit-search=""
      type="search"
      value={currentValue}
    />
  );
}
