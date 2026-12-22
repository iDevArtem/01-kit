import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { joinClassNames } from './utils';

const buttonVariants = {
  danger:
    'border-border-danger bg-danger text-danger-foreground shadow-sm hover:bg-danger-hover active:bg-danger-hover active:shadow-none',
  ghost:
    'border-transparent bg-transparent text-foreground-secondary hover:border-border hover:bg-surface-subtle hover:text-foreground active:bg-surface-muted',
  primary:
    'border-accent bg-accent text-accent-foreground shadow-sm hover:border-accent-hover hover:bg-accent-hover active:border-accent-active active:bg-accent-active active:shadow-none',
  secondary:
    'border-border bg-surface-subtle text-foreground shadow-sm hover:border-border-strong hover:bg-surface active:bg-surface-muted active:shadow-none',
} as const;

const buttonSizes = {
  lg: 'min-h-control-touch px-6',
  md: 'min-h-control-touch px-5 tablet:min-h-control',
  sm: 'min-h-control px-4 tablet:min-h-control-sm tablet:px-3',
} as const;

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  leadingIcon?: ReactNode;
  loading?: boolean;
  size?: keyof typeof buttonSizes;
  trailingIcon?: ReactNode;
  variant?: keyof typeof buttonVariants;
}

export function Button({
  'aria-busy': ariaBusy,
  children,
  className,
  disabled,
  leadingIcon,
  loading = false,
  size = 'md',
  trailingIcon,
  type = 'button',
  variant = 'primary',
  ...props
}: ButtonProps) {
  return (
    <button
      aria-busy={loading || ariaBusy || undefined}
      className={joinClassNames(
        'type-label inline-flex min-w-0 max-w-full items-center justify-center gap-2 [overflow-wrap:anywhere] rounded-control border',
        'transition-[background-color,border-color,color,box-shadow] duration-fast ease-standard',
        'disabled:cursor-not-allowed disabled:border-border disabled:bg-surface-muted disabled:text-foreground-disabled disabled:shadow-none',
        buttonVariants[variant],
        buttonSizes[size],
        className,
      )}
      disabled={disabled || loading}
      type={type}
      {...props}
    >
      {loading ? (
        <span
          aria-hidden="true"
          className="size-icon-sm shrink-0 animate-spin rounded-full border-2 border-current border-r-transparent motion-reduce:animate-none"
        />
      ) : (
        leadingIcon
      )}
      {children}
      {loading ? null : trailingIcon}
    </button>
  );
}
