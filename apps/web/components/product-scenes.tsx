// Lightweight cover artwork for a generated product. No external requests.
import { Layers } from "lucide-react";

function cover(start: string, finish: string) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">
    <defs><linearGradient id="g" x2="1" y2="1">
      <stop stop-color="${start}"/><stop offset="1" stop-color="${finish}"/>
    </linearGradient></defs>
    <rect width="800" height="400" fill="url(#g)"/>
    <g fill="none" stroke="white" stroke-opacity=".17" stroke-width="24">
      <circle cx="585" cy="240" r="122"/><circle cx="585" cy="240" r="186"/>
      <circle cx="585" cy="240" r="250"/><circle cx="585" cy="240" r="314"/>
    </g></svg>`;
  const image = { src: "data:image/svg+xml," + encodeURIComponent(svg), width: 800, height: 400 };
  return { landscape: image, portrait: image };
}

export const scenes = [cover("#172454", "#647ae7"), cover("#13384b", "#29ac98"), cover("#431d52", "#da608f")];

export function Mark() {
  return <Layers size={28} aria-hidden="true" />;
}
