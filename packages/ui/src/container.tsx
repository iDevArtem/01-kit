import type { ComponentPropsWithoutRef } from 'react';

import { joinClassNames } from './utils';

const widths = {
  content: 'max-w-content',
  full: 'max-w-none',
  reading: 'max-w-reading',
  wide: 'max-w-wide',
} as const;

export interface ContainerProps extends ComponentPropsWithoutRef<'div'> {
  size?: keyof typeof widths;
}

export function Container({ className, size = 'content', ...props }: ContainerProps) {
  return (
    <div
      className={joinClassNames('mx-auto w-full px-page-gutter', widths[size], className)}
      {...props}
    />
  );
}
