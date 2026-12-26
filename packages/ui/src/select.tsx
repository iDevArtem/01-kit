'use client';

import { Check, ChevronDown } from 'lucide-react';
import {
  Children, Fragment, forwardRef, isValidElement, useEffect, useId, useImperativeHandle,
  useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type SelectHTMLAttributes,
} from 'react';
import { Checkbox } from './checkbox';
import { Field, getFieldDescriptionIds } from './field';
import { nextIndex } from './navigation-keys';
import { usePosition } from './overlays';
import { Radio } from './radio';

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  description?: ReactNode;
  error?: ReactNode;
  label?: ReactNode;
  placeholder?: string;
}

type Option = { value: string; label: string; disabled: boolean; group?: string };

function choices(children: ReactNode, disabled = false, group?: string): Option[] {
  return Children.toArray(children).flatMap(child => {
    if (!isValidElement<{ value?: string | number; label?: string; disabled?: boolean; children?: ReactNode }>(child)) return [];
    const props = child.props;
    if (child.type === Fragment) return choices(props.children, disabled, group);
    if (child.type === 'optgroup') return choices(props.children, disabled || props.disabled, props.label);
    const text = Children.toArray(props.children).join('');
    return [{ value: String(props.value ?? text), label: props.label ?? text, disabled: disabled || !!props.disabled, group }];
  });
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { children, className, description, error, id, label, placeholder, required, disabled, multiple, ...props }, ref,
) {
  const uid = useId();
  const controlId = id ?? uid;
  const listId = uid + '-list';
  const native = useRef<HTMLSelectElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const inline = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const search = useRef({ text: '', time: 0 });
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(-1);
  const options = choices(children);
  const direct = options.length <= 5;
  const initial = props.defaultValue ?? (multiple ? [] : placeholder ? '' : options.find(o => !o.disabled)?.value);
  const [local, setLocal] = useState(() => [initial ?? ''].flat().map(String));
  const selected = props.value === undefined ? local : [props.value].flat().map(String);
  const active = options.findIndex(o => selected.includes(o.value));
  const summary = options.filter(o => selected.includes(o.value)).map(o => o.label).join(', ');
  const describedBy = getFieldDescriptionIds(controlId, description, error, props['aria-describedby']);
  const invalid = props['aria-invalid'] ?? (error ? true : undefined);
  const accessible = {
    'aria-label': props['aria-label'],
    'aria-labelledby': props['aria-labelledby'] ?? (label && !props['aria-label'] ? uid + '-label' : undefined),
    'aria-describedby': describedBy, 'aria-invalid': invalid,
  };

  useImperativeHandle(ref, () => native.current!);
  usePosition(trigger, list, open, 'bottom');
  // Dynamic option lists and native reset may change the selection without a change event.
  useLayoutEffect(() => {
    if (props.value !== undefined) return;
    const values = Array.from(native.current!.selectedOptions, item => item.value);
    if (values.length !== local.length || values.some((value, i) => value !== local[i])) setLocal(values);
  }, [children, local, props.value, multiple, placeholder]);
  useEffect(() => {
    const field = native.current!;
    const form = field.form;
    const reset = () => queueMicrotask(() => setLocal(Array.from(field.selectedOptions, item => item.value)));
    form?.addEventListener('reset', reset);
    return () => form?.removeEventListener('reset', reset);
  }, [props.form]);
  useLayoutEffect(() => {
    if (open && (disabled || direct)) {
      list.current?.hidePopover();
      setOpen(false);
    } else if (open) {
      list.current?.children[cursor]?.scrollIntoView({ block: 'nearest' });
    }
  }, [cursor, open, disabled, direct]);

  function focusControl() {
    const group = inline.current;
    const input = group?.querySelector<HTMLInputElement>('input:checked:enabled') ??
      group?.querySelector<HTMLInputElement>('input:enabled');
    (input ?? trigger.current)?.focus();
  }

  function choose(index: number) {
    const field = native.current;
    const option = options[index];
    if (!field || field.matches(':disabled') || !option || option.disabled) return;
    if (multiple) {
      setCursor(index);
      const item = field.options[index];
      item.selected = !item.selected;
    } else {
      list.current?.hidePopover();
      if (field.value === option.value) return;
      field.value = option.value;
    }
    field.dispatchEvent(new Event('input', { bubbles: true }));
    field.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function navigate(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key;
    if (open && (key === 'Enter' || key === ' ')) {
      event.preventDefault();
      choose(cursor);
      return;
    }
    if (key === 'Tab' || key === 'Escape') {
      if (open && key === 'Escape') event.preventDefault();
      list.current?.hidePopover();
      return;
    }
    const start = open ? cursor : active;
    let next = nextIndex(options, start, key, 'vertical');
    if (key.length === 1 && key !== ' ') {
      const now = Date.now();
      const text = (now - search.current.time < 650 ? search.current.text : '') + key.toLowerCase();
      search.current = { time: now, text };
      next = options.findIndex(item => !item.disabled && item.label.toLowerCase().startsWith(text));
    }
    if (next < 0) return;
    event.preventDefault();
    setCursor(next);
    list.current?.showPopover();
  }

  return (
    <Field className={className} controlId={controlId} description={description} error={error}
      label={label && <span id={uid + '-label'}>{label}</span>} required={required}>
      <div className="kit-select">
        {/* Keep the existing ref, change event, browser validation and form submission contract. */}
        <select {...props} defaultValue={props.defaultValue ?? (placeholder && !multiple && props.value === undefined ? '' : undefined)} className="sr-only pointer-events-none appearance-none" ref={native}
          aria-hidden="true" tabIndex={-1} id={controlId} required={required} disabled={disabled} multiple={multiple}
          aria-describedby={describedBy} aria-invalid={invalid}
          onMouseDown={event => { props.onMouseDown?.(event); event.preventDefault(); }}
          onClick={event => { props.onClick?.(event); event.preventDefault(); focusControl(); }}
          onFocus={event => { props.onFocus?.(event); focusControl(); }}
          onChange={event => {
            if (props.value === undefined) setLocal(Array.from(event.target.selectedOptions, item => item.value));
            props.onChange?.(event);
          }}>
          {!multiple && placeholder && <option disabled value="">{placeholder}</option>}
          {children}
        </select>
        {direct ? (
          <div {...accessible} ref={inline} className="kit-inline-choices" role={multiple ? 'group' : 'radiogroup'}
            aria-required={multiple ? undefined : required}>
            {options.map((item, index) => {
              const Control = multiple ? Checkbox : Radio;
              return <Control key={item.value} form="" name={multiple ? undefined : uid}
                value={item.value} label={item.label} disabled={disabled || item.disabled}
                checked={selected.includes(item.value)}
                onChange={event => { event.stopPropagation(); choose(index); }} />;
            })}
          </div>
        ) : (
          <>
            <button {...accessible} ref={trigger} type="button" className="kit-select-trigger type-body"
              role="combobox" aria-expanded={open} aria-controls={listId} aria-required={required}
              aria-activedescendant={open && cursor >= 0 ? listId + cursor : undefined}
              disabled={disabled} tabIndex={props.tabIndex} popoverTarget={listId} onKeyDown={navigate}
              onClick={() => setCursor(active >= 0 ? active : options.findIndex(item => !item.disabled))}
              onBlur={() => list.current?.hidePopover()}>
              <span>{summary || placeholder}</span><ChevronDown size={16} aria-hidden="true" />
            </button>
            <div ref={list} id={listId} role="listbox" aria-multiselectable={multiple} className="kit-popup" popover="auto"
              aria-labelledby={accessible['aria-labelledby']} aria-label={accessible['aria-label']}
              data-open={open} onToggle={event => setOpen(event.newState === 'open')}
              onMouseDown={event => event.preventDefault()}>
              {options.map((item, index) => (
                <div key={item.value} id={listId + index} role="option" aria-selected={selected.includes(item.value)}
                  aria-disabled={item.disabled || undefined} data-current={index === cursor}
                  onClick={() => choose(index)}>
                  <span>{item.group && <small>{item.group} · </small>}{item.label}</span>
                  {selected.includes(item.value) && <Check size={16} aria-hidden="true" />}
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </Field>
  );
});
