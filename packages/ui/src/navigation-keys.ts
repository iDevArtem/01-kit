// Menus and tab lists both wrap at the ends and skip unavailable choices.
export function nextIndex(
  items: readonly { disabled?: boolean }[], current: number, key: string, axis: 'horizontal' | 'vertical',
) {
  const forward = axis === 'horizontal' ? 'ArrowRight' : 'ArrowDown';
  const back = axis === 'horizontal' ? 'ArrowLeft' : 'ArrowUp';
  if (![forward, back, 'Home', 'End'].includes(key)) return -1;
  const step = key === back || key === 'End' ? -1 : 1;
  let index = key === 'Home' ? -1 : key === 'End' ? 0 : current;
  for (let count = 0; count < items.length; count++) {
    index = (index + step + items.length) % items.length;
    if (!items[index].disabled) return index;
  }
  return -1;
}
