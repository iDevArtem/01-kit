import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from 'lucide-react';
import type { ReactNode } from 'react';
import { IconButton } from './icon-button';

const icons = { info: Info, success: CircleCheck, warning: TriangleAlert, danger: CircleAlert };

export type NoticeProps = {
  tone?: keyof typeof icons;
  children: ReactNode;
  action?: ReactNode;
} & (
  | { closeLabel: string; onDismiss: () => void }
  | { closeLabel?: never; onDismiss?: never }
);

export function Notice({ tone = 'info', children, action, closeLabel, onDismiss }: NoticeProps) {
  const Icon = icons[tone];
  return (
    <div className="kit-notice" data-tone={tone}>
      <Icon size={18} aria-hidden="true" />
      <div className="type-body-small" role={tone === 'danger' ? 'alert' : 'status'}>{children}</div>
      {action}
      {onDismiss && (
        <IconButton size="sm" variant="ghost" label={closeLabel} onClick={onDismiss}>
          <X size={16} aria-hidden="true" />
        </IconButton>
      )}
    </div>
  );
}
