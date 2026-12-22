import type { ComponentPropsWithoutRef } from 'react';

import { joinClassNames } from './utils';

const badgeVariants = {
  accent: 'bg-accent-subtle text-accent-active',
  danger: 'bg-danger-subtle text-danger',
  neutral: 'bg-surface-muted text-foreground-secondary',
  success: 'bg-success-subtle text-success',
  warning: 'bg-warning-subtle text-warning',
} as const;

export interface BadgeProps extends ComponentPropsWithoutRef<'span'> {
  variant?: keyof typeof badgeVariants;
}

export function Badge({ className, variant = 'neutral', ...props }: BadgeProps) {
  return (
    <span
      className={joinClassNames(
        'type-caption inline-flex min-h-5 items-center rounded-full px-2',
        badgeVariants[variant],
        className,
      )}
      {...props}
    />
  );
}
