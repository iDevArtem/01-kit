import { CircleAlert, Inbox, LoaderCircle } from 'lucide-react';
import type { ReactNode } from 'react';
import { Heading, Text } from './typography';

export interface ProgressProps {
  label: string;
  value: number;
}

export function Progress({ label, value }: ProgressProps) {
  const percent = Number.isFinite(value) ? Math.min(100, Math.max(0, Math.round(value))) : 0;
  return (
    <span className="kit-progress type-caption">
      <progress value={percent} max={100} aria-label={label} />
      <span aria-hidden="true">{percent}%</span>
    </span>
  );
}

const stateIcons = { empty: Inbox, loading: LoaderCircle, error: CircleAlert };

export interface ContentStateProps {
  state: keyof typeof stateIcons;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function ContentState({ state, title, description, action }: ContentStateProps) {
  const Icon = stateIcons[state];
  return (
    <div className="kit-state" data-state={state}>
      <Icon aria-hidden="true" size={28} className={state === 'loading' ? 'animate-spin motion-reduce:animate-none' : ''} />
      <div role={state === 'error' ? 'alert' : 'status'}>
        <Heading as="h3" variant="heading-3">{title}</Heading>
        {description && <Text variant="body-small" tone="muted">{description}</Text>}
      </div>
      {action}
    </div>
  );
}

export interface SkeletonProps {
  shape?: 'line' | 'circle' | 'block';
  width?: string | number;
  height?: string | number;
}

export function Skeleton({ shape = 'line', width, height }: SkeletonProps) {
  return <span aria-hidden="true" className="kit-skeleton" data-shape={shape} style={{ width, height }} />;
}
