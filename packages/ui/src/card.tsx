import type { ComponentPropsWithoutRef, ReactNode } from 'react';
import { joinClassNames } from './utils';

export interface CardProps extends ComponentPropsWithoutRef<'article'> {
  media?: ReactNode;
  footer?: ReactNode;
  actions?: ReactNode;
}

export function Card({ media, footer, children, actions, className, ...props }: CardProps) {
  return (
    <article className={joinClassNames('kit-card', className)} {...props}>
      {media && <div className="kit-card-media">{media}</div>}
      <div className="kit-card-body">{children}</div>
      {footer && <footer>{footer}</footer>}
      {actions && <div className="kit-card-actions">{actions}</div>}
    </article>
  );
}

export interface CardGridProps extends ComponentPropsWithoutRef<'div'> {
  size?: 'sm' | 'md' | 'lg';
}

export function CardGrid({ size = 'md', className, ...props }: CardGridProps) {
  return <div className={joinClassNames('kit-card-grid', className)} data-size={size} {...props} />;
}
