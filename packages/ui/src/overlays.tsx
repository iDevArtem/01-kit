'use client';

import { ChevronDown, X } from 'lucide-react';
import {
  cloneElement, useEffect, useId, useLayoutEffect, useRef, useState,
  type KeyboardEvent, type ReactElement, type ReactNode, type RefObject,
} from 'react';
import { Button } from './button';
import { IconButton } from './icon-button';
import { nextIndex } from './navigation-keys';

type Side = 'top' | 'bottom';

// The native top layer escapes clipping while keeping the surrounding theme.
export function usePosition(
  anchor: RefObject<HTMLElement | null>, layer: RefObject<HTMLElement | null>, open: boolean, side: Side,
) {
  useLayoutEffect(() => {
    const trigger = anchor.current;
    const panel = layer.current;
    if (!open || !trigger || !panel) return;
    const place = () => {
      const rect = trigger.getBoundingClientRect();
      const gutter = 10;
      const gap = 6;
      const width = document.documentElement.clientWidth;
      const height = document.documentElement.clientHeight;
      const above = rect.top - gap - gutter;
      const below = height - rect.bottom - gap - gutter;
      const preferredHeight = panel.scrollHeight + 2;
      const up = side === 'top' ? above >= preferredHeight || above > below
        : below < preferredHeight && above > below;
      panel.style.setProperty('--kit-available-height', Math.max(0, up ? above : below) + 'px');
      const left = rect.left + (rect.width - panel.offsetWidth) / 2;
      panel.style.left = Math.max(gutter, Math.min(left, width - panel.offsetWidth - gutter)) + 'px';
      panel.style.top = (up ? rect.top - panel.offsetHeight - gap : rect.bottom + gap) + 'px';
    };
    place();
    const observer = new ResizeObserver(place);
    observer.observe(trigger);
    observer.observe(panel);
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => {
      observer.disconnect();
      window.removeEventListener('scroll', place, true);
      window.removeEventListener('resize', place);
    };
  }, [anchor, layer, open, side]);
}

interface TriggerProps {
  label: string;
  disabled?: boolean;
  side?: Side;
}

export interface DropdownMenuItem {
  value: string;
  label: string;
  icon?: ReactNode;
  disabled?: boolean;
  danger?: boolean;
}

export interface DropdownMenuProps extends TriggerProps {
  items: readonly DropdownMenuItem[];
  onSelect: (value: string) => void;
}

export interface PopoverProps extends TriggerProps {
  closeLabel: string;
  children: ReactNode;
}

export function DropdownMenu(props: DropdownMenuProps) {
  return <Popup {...props} />;
}

export function Popover(props: PopoverProps) {
  return <Popup {...props} />;
}

function Popup(props: DropdownMenuProps | PopoverProps) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const fromEnd = useRef(false);
  const [open, setOpen] = useState(false);
  const menu = 'items' in props;
  const disabled = props.disabled || (menu && !props.items.some((item) => !item.disabled));
  usePosition(button, panel, open, props.side ?? 'bottom');

  useLayoutEffect(() => {
    const layer = panel.current;
    if (!open || !layer) return;
    if (disabled) {
      layer.hidePopover();
      return;
    }
    const targets = layer.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:enabled');
    const first = menu ? targets[fromEnd.current ? targets.length - 1 : 0] : layer.querySelector('button');
    // Wait for the browser to finish showing the native popover.
    const frame = requestAnimationFrame(() => {
      if (!layer.matches(':popover-open')) return;
      first?.focus({ preventScroll: true });
      fromEnd.current = false;
    });
    return () => cancelAnimationFrame(frame);
  }, [open, menu, disabled]);

  function close() {
    panel.current?.hidePopover();
    button.current?.focus({ preventScroll: true });
  }

  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.defaultPrevented) return;
    if (event.key === 'Escape' || (event.shiftKey && event.key === 'Tab' &&
      (menu || event.target === panel.current || event.target === panel.current?.querySelector('button')))) {
      event.preventDefault();
      close();
      return;
    }
    if (!menu) return;
    const buttons = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'));
    const current = buttons.findIndex((item) => item === event.target);
    const next = nextIndex(props.items, current, event.key, 'vertical');
    if (next !== -1) {
      event.preventDefault();
      buttons[next].focus();
    }
  }

  return (
    <>
      <Button ref={button} variant="secondary" disabled={disabled} popoverTarget={id}
        aria-haspopup={menu ? 'menu' : 'dialog'} aria-expanded={open} aria-controls={id}
        trailingIcon={<ChevronDown size={16} aria-hidden="true" />}
        onKeyDown={(event) => {
          if (!menu || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return;
          event.preventDefault();
          fromEnd.current = event.key === 'ArrowUp';
          panel.current?.showPopover();
        }}>
        {props.label}
      </Button>
      <div id={id} ref={panel} className="kit-popup" role={menu ? 'menu' : 'dialog'}
        aria-label={props.label} tabIndex={-1} popover="auto" data-open={open}
        onToggle={(event) => {
          if (event.target === event.currentTarget) setOpen(event.newState === 'open');
        }}
        onKeyDown={navigate}
        onBlur={(event) => {
          if (event.relatedTarget && event.relatedTarget !== button.current &&
            !event.currentTarget.contains(event.relatedTarget)) event.currentTarget.hidePopover();
        }}>
        {menu ? props.items.map((item) => (
          <button key={item.value} type="button" role="menuitem" tabIndex={-1} className="type-label"
            disabled={item.disabled} data-danger={item.danger || undefined}
            onClick={() => { close(); props.onSelect(item.value); }}>
            {item.icon && <span aria-hidden="true">{item.icon}</span>}
            {item.label}
          </button>
        )) : (
          <>
            <header className="type-label">
              {props.label}
              <IconButton label={props.closeLabel} onClick={close} size="sm" variant="ghost">
                <X size={16} aria-hidden="true" />
              </IconButton>
            </header>
            {props.children}
          </>
        )}
      </div>
    </>
  );
}

export interface TooltipProps {
  text: string;
  side?: Side;
  children: ReactElement<{ 'aria-describedby'?: string }>;
}

export function Tooltip({ text, side = 'top', children }: TooltipProps) {
  const id = useId();
  const anchor = useRef<HTMLSpanElement>(null);
  const layer = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);
  const hovering = useRef(false);
  const focused = useRef(false);
  const timeout = useRef<number | undefined>(undefined);

  function dismiss() {
    window.clearTimeout(timeout.current);
    setOpen(false);
  }

  useEffect(() => () => window.clearTimeout(timeout.current), []);
  useLayoutEffect(() => {
    const tip = layer.current;
    if (!open || !tip) return;
    tip.showPopover();
    function escape(event: globalThis.KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault();
        dismiss();
      }
    }
    document.addEventListener('keydown', escape, true);
    return () => {
      document.removeEventListener('keydown', escape, true);
      tip.hidePopover();
    };
  }, [open]);
  usePosition(anchor, layer, open, side);

  const description = [children.props['aria-describedby'], id].filter(Boolean).join(' ');
  return (
    <span ref={anchor} className="inline-flex max-w-full"
      onFocus={() => { focused.current = true; setOpen(true); }}
      onBlur={() => { focused.current = false; if (!hovering.current) dismiss(); }}
      onPointerEnter={(event) => {
        if (event.pointerType === 'touch') return;
        hovering.current = true;
        window.clearTimeout(timeout.current);
        timeout.current = window.setTimeout(() => setOpen(true), 300);
      }}
      onPointerLeave={() => {
        hovering.current = false;
        window.clearTimeout(timeout.current);
        if (!focused.current) timeout.current = window.setTimeout(() => setOpen(false), 150);
      }}>
      {cloneElement(children, { 'aria-describedby': description })}
      <span ref={layer} id={id} role="tooltip" className="kit-tooltip type-body-small" popover="manual">
        {text}
      </span>
    </span>
  );
}
