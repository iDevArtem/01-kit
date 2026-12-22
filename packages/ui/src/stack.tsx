import type { ComponentPropsWithoutRef } from 'react';

import { joinClassNames } from './utils';

const alignments = {
  center: 'items-center',
  end: 'items-end',
  start: 'items-start',
  stretch: 'items-stretch',
} as const;

const directions = {
  column: 'flex-col',
  row: 'flex-row',
} as const;

const gaps = {
  lg: 'gap-8',
  md: 'gap-5',
  sm: 'gap-3',
  xl: 'gap-12',
  xs: 'gap-2',
} as const;

export interface StackProps extends ComponentPropsWithoutRef<'div'> {
  align?: keyof typeof alignments;
  direction?: keyof typeof directions;
  gap?: keyof typeof gaps;
}

export function Stack({
  align = 'stretch',
  className,
  direction = 'column',
  gap = 'md',
  ...props
}: StackProps) {
  return (
    <div
      className={joinClassNames(
        'flex',
        alignments[align],
        directions[direction],
        gaps[gap],
        className,
      )}
      {...props}
    />
  );
}
