import type { ReactNode } from 'react';

export interface AvatarProps {
  name: string;
  image?: ReactNode;
  size?: 'sm' | 'md' | 'lg';
}

export function Avatar({ name, image, size = 'md' }: AvatarProps) {
  const parts = name.trim().split(/\s+/);
  const initials = (parts.length > 1 ? [parts[0], parts[parts.length - 1]] : parts)
    .map((part) => Array.from(part)[0]).join('').toUpperCase();
  return (
    <span className="kit-avatar" data-size={size} role="img" aria-label={name} title={name}>
      {image ?? (initials || '?')}
    </span>
  );
}

export interface AvatarGroupProps {
  label: string;
  people: readonly (Pick<AvatarProps, 'name' | 'image'> & { id: string })[];
  limit?: number;
}

export function AvatarGroup({ label, people, limit = 3 }: AvatarGroupProps) {
  const visible = people.slice(0, Math.max(1, limit));
  const other = people.slice(visible.length);
  return (
    <span className="kit-avatars" role="group" aria-label={label}>
      {visible.map(({ id, name, image }) => <Avatar key={id} name={name} image={image} size="sm" />)}
      {other.length > 0 && (
        <Avatar size="sm" name={other.map(({ name }) => name).join(', ')} image={`+${other.length}`} />
      )}
    </span>
  );
}
