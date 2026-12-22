import type { ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';
import { Badge } from './badge';

export interface ListGroupProps {
  label: string;
  count?: number;
  children: ReactNode;
}

export function ListGroup({ label, count, children }: ListGroupProps) {
  return (
    <details className="kit-list" open>
      <summary className="type-label">
        <ChevronDown size={16} aria-hidden="true" />
        {label}
        {count !== undefined && <Badge variant="accent">{count}</Badge>}
      </summary>
      <ul aria-label={label}>{children}</ul>
    </details>
  );
}

export interface ListItemProps {
  leading?: ReactNode;
  children: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
}

export function ListItem({ leading, children, meta, actions }: ListItemProps) {
  return (
    <li className="kit-list-item">
      {leading}
      <div className="kit-list-text">{children}</div>
      {meta && <div className="kit-list-meta">{meta}</div>}
      {actions && <div className="kit-list-actions">{actions}</div>}
    </li>
  );
}

export interface TableProps {
  label: string;
  children: ReactNode;
}

export function Table({ label, children }: TableProps) {
  return (
    <div className="kit-table" role="region" aria-label={label} tabIndex={0}>
      <table>
        <caption className="sr-only">{label}</caption>
        {children}
      </table>
    </div>
  );
}
