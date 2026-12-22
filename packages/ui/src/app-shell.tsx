import type { ReactNode } from 'react';
import { Badge } from './badge';

export interface AppShellProps {
  variant?: 'default' | 'flush';
  sidebar?: ReactNode;
  header?: ReactNode;
  children: ReactNode;
}

export function AppShell({ variant = 'default', sidebar, header, children }: AppShellProps) {
  return (
    <div className="kit-shell" data-layout={variant}>
      <div>
        {sidebar && <aside>{sidebar}</aside>}
        <div>
          {header && <header>{header}</header>}
          <div className="kit-shell-content">{children}</div>
        </div>
      </div>
    </div>
  );
}

export interface NavigationProps<T extends string = string> {
  label: string;
  value: T;
  items: readonly { value: T; label: string; icon?: ReactNode; count?: number }[];
  onValueChange: (value: T) => void;
}

export function Navigation<T extends string>({ label, value, items, onValueChange }: NavigationProps<T>) {
  return (
    <nav className="kit-nav" aria-label={label}>
      {items.map((item) => (
        <button
          key={item.value}
          type="button"
          className="type-label"
          aria-current={value === item.value ? 'page' : undefined}
          onClick={() => onValueChange(item.value)}
        >
          {item.icon}<span>{item.label}</span>
          {item.count !== undefined && (
            <Badge variant={value === item.value ? 'accent' : 'neutral'}>{item.count}</Badge>
          )}
        </button>
      ))}
    </nav>
  );
}
