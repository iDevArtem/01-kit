import drone from "@/app/couriers-1.webp";
import crew from "@/app/couriers-2.webp";
import dog from "@/app/couriers-3.webp";
import garage1 from "@/app/garage-1.webp";
import garage2 from "@/app/garage-2.webp";
import garage3 from "@/app/garage-3.webp";

export const scenes = [
  { landscape: drone, portrait: garage1 },
  { landscape: crew, portrait: garage2 },
  { landscape: dog, portrait: garage3 },
];

export function Mark() {
  return (
    <svg width="44" height="32" viewBox="0 0 44 32" aria-hidden="true">
      <g transform="translate(8 1) skewX(-14)">
        <path
          fill="currentColor"
          fillRule="evenodd"
          d="M10 0h5q7 0 7 8v12q0 10-10 10H7q-7 0-7-8V10Q0 0 10 0Zm1 6q-4 0-4 5v10q0 3 3 3h1q4 0 4-5V9q0-3-3-3Z"
        />
        <path fill="#ff579f" d="M24 5l7-5h6v30h-8V9l-5 3Z" />
      </g>
    </svg>
  );
}
