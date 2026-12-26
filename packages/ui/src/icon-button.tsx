import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { joinClassNames } from './utils';

const iconButtonVariants = {
  danger:
    'bg-danger-subtle text-danger hover:bg-danger hover:text-danger-foreground active:bg-danger-hover',
  ghost:
    'bg-transparent text-foreground-secondary hover:bg-surface-subtle hover:text-foreground active:bg-surface-muted',
  secondary:
    'bg-surface-subtle text-foreground-secondary hover:bg-surface hover:text-foreground active:bg-surface-muted active:shadow-none',
} as const;

const iconButtonSizes = {
  lg: 'size-control-touch',
  md: 'size-control-touch tablet:size-control',
  sm: 'size-control tablet:size-control-sm',
} as const;

export interface IconButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'aria-label' | 'children'
> {
  children: ReactNode;
  label: string;
  size?: keyof typeof iconButtonSizes;
  variant?: keyof typeof iconButtonVariants;
}

export function IconButton({
  children,
  className,
  label,
  size = 'md',
  type = 'button',
  variant = 'secondary',
  ...props
}: IconButtonProps) {
  return (
    <button
      aria-label={label}
      className={joinClassNames(
        'kit-button inline-flex shrink-0 items-center justify-center rounded-button',
        'transition-[background-color,border-color,color,box-shadow] duration-fast ease-standard',
        'disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-foreground-disabled disabled:shadow-none',
        iconButtonVariants[variant],
        iconButtonSizes[size],
        className,
      )}
      type={type}
      {...props}
    >
      {children}
    </button>
  );
}
