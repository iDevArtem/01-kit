'use client';

import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { Notice, type NoticeProps } from './notice';

export interface ToastProps {
  open: boolean;
  children: ReactNode;
  closeLabel: string;
  onDismiss: () => void;
  tone?: NoticeProps['tone'];
  /** Milliseconds. Zero keeps the message visible until dismissed. */
  duration?: number;
}

export function Toast({
  open, children, closeLabel, onDismiss, tone = 'info', duration = tone === 'danger' ? 0 : 5000,
}: ToastProps) {
  const panel = useRef<HTMLDivElement>(null);
  const dismiss = useRef(onDismiss);
  useLayoutEffect(() => { dismiss.current = onDismiss; }, [onDismiss]);

  useLayoutEffect(() => {
    const layer = panel.current;
    if (!open || !layer) return;
    layer.showPopover();
    return () => layer.hidePopover();
  }, [open]);

  useEffect(() => {
    const layer = panel.current;
    if (!layer || !open || duration <= 0) return;
    let remaining = duration;
    let started = 0;
    let timer: number | undefined;
    function update() {
      const paused = document.hidden || layer?.matches(':hover, :focus-within');
      if (paused && timer !== undefined) {
        window.clearTimeout(timer);
        timer = undefined;
        remaining -= performance.now() - started;
      } else if (!paused && timer === undefined) {
        started = performance.now();
        timer = window.setTimeout(() => dismiss.current(), remaining);
      }
    }
    const events = ['pointerenter', 'pointerleave', 'focusin', 'focusout'];
    events.forEach((event) => layer.addEventListener(event, update));
    document.addEventListener('visibilitychange', update);
    update();
    return () => {
      window.clearTimeout(timer);
      events.forEach((event) => layer.removeEventListener(event, update));
      document.removeEventListener('visibilitychange', update);
    };
  }, [duration, open]);

  return (
    <div ref={panel} className="kit-toast" popover="manual">
      {open && <Notice tone={tone} onDismiss={onDismiss} closeLabel={closeLabel}>{children}</Notice>}
    </div>
  );
}
