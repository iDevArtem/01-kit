import type { ComponentPropsWithoutRef } from 'react';

import { joinClassNames } from './utils';

const headingElements = {
  h1: 'h1',
  h2: 'h2',
  h3: 'h3',
} as const;

const headingVariants = {
  display: 'type-display font-sans',
  'editorial-heading': 'type-editorial-heading font-serif',
  'editorial-title': 'type-editorial-title font-serif',
  'heading-1': 'type-heading-1 font-sans',
  'heading-2': 'type-heading-2 font-sans',
  'heading-3': 'type-heading-3 font-sans',
} as const;

export interface HeadingProps extends ComponentPropsWithoutRef<'h2'> {
  as?: keyof typeof headingElements;
  variant?: keyof typeof headingVariants;
}

export function Heading({
  as = 'h2',
  className,
  variant = 'heading-2',
  ...props
}: HeadingProps) {
  const Element = headingElements[as];

  return (
    <Element
      className={joinClassNames(
        'text-balance text-foreground',
        headingVariants[variant],
        className,
      )}
      {...props}
    />
  );
}

const textTones = {
  accent: 'text-accent',
  danger: 'text-danger',
  disabled: 'text-foreground-disabled',
  muted: 'text-foreground-muted',
  primary: 'text-foreground',
  secondary: 'text-foreground-secondary',
} as const;

const textVariants = {
  body: 'type-body',
  'body-small': 'type-body-small',
  caption: 'type-caption',
  label: 'type-label',
} as const;

export interface TextProps extends ComponentPropsWithoutRef<'p'> {
  tone?: keyof typeof textTones;
  variant?: keyof typeof textVariants;
}

export function Text({
  className,
  tone = 'primary',
  variant = 'body',
  ...props
}: TextProps) {
  return (
    <p
      className={joinClassNames(
        'text-pretty',
        textTones[tone],
        textVariants[variant],
        className,
      )}
      {...props}
    />
  );
}
