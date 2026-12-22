'use client';

import { X } from 'lucide-react';
import { useId, useLayoutEffect, useRef, type ReactNode, type RefObject } from 'react';
import { IconButton } from './icon-button';
import { Heading } from './typography';

export interface DialogProps {
  open: boolean;
  title: string;
  closeLabel: string;
  onDismiss: () => void;
  variant?: 'modal' | 'panel';
  busy?: boolean;
  className?: string;
  header?: ReactNode;
  dismissible?: boolean;
  initialFocus?: RefObject<HTMLElement | null>;
  children: ReactNode;
  actions?: ReactNode;
}

export function Dialog({ open, ...props }: DialogProps) {
  return open ? <OpenDialog {...props} /> : null;
}

function OpenDialog({
  title, closeLabel, onDismiss, variant = 'modal', busy, initialFocus, className, header, dismissible = true, children, actions,
}: Omit<DialogProps, 'open'>) {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);
  const outside = useRef(false);

  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const origin = document.activeElement;
    dialog.showModal();
    const target = initialFocus?.current;
    if (target && dialog.contains(target)) target.focus({ preventScroll: true });
    return () => {
      dialog.close();
      // A second dialog can be unmounted in the same commit as its parent.
      queueMicrotask(() => {
        if (origin instanceof HTMLElement && origin.isConnected && document.activeElement === document.body) {
          origin.focus({ preventScroll: true });
        }
      });
    };
  }, [initialFocus]);

  const dismiss = () => { if (!busy && dismissible) onDismiss(); };
  return (
    <dialog
      ref={ref}
      className={className ? `kit-dialog ${className}` : 'kit-dialog'}
      data-variant={variant}
      aria-labelledby={id}
      aria-busy={busy || undefined}
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onPointerDown={(event) => {
        outside.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        if (outside.current && event.target === event.currentTarget) dismiss();
        outside.current = false;
      }}
    >
      <header>
        <Heading className={header ? 'sr-only' : undefined} id={id} variant="heading-2">{title}</Heading>
        {header}
        {dismissible && <IconButton size="sm" label={closeLabel} variant="ghost" disabled={busy} onClick={dismiss}>
          <X size={18} aria-hidden="true" />
        </IconButton>}
      </header>
      <div className="kit-dialog-body">{children}</div>
      {actions && <footer>{actions}</footer>}
    </dialog>
  );
}
