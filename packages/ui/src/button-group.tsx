import type { ComponentPropsWithoutRef } from 'react';

import { joinClassNames } from './utils';

export interface ButtonGroupProps extends Omit<
  ComponentPropsWithoutRef<'div'>,
  'aria-label'
> {
  label: string;
}

export function ButtonGroup({ children, className, label, ...props }: ButtonGroupProps) {
  return (
    <div
      aria-label={label}
      className={joinClassNames(
        'isolate inline-flex max-w-full [&>*:focus-visible]:z-10',
        '[&>*:not(:first-child)]:-ml-px [&>*:not(:first-child)]:rounded-l-none',
        '[&>*:not(:last-child)]:rounded-r-none',
        className,
      )}
      role="group"
      {...props}
    >
      {children}
    </div>
  );
}
