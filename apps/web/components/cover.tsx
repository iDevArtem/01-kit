"use client";

import { useState } from "react";
import Image from "next/image";
import { scenes } from "./scenes";
import s from "./cover.module.css";

const covers = [scenes[1], scenes[0], scenes[2]];

export function Cover({
  title,
  label,
  kicker,
  compact = false,
}: {
  title: string;
  label: string;
  kicker?: string;
  compact?: boolean;
}) {
  const [scene, setScene] = useState(0);
  const { portrait, landscape } = covers[scene];
  return (
    <div className={s.cover} data-compact={compact} data-catalog={!!kicker}>
      <picture>
        <source media="(max-width: 620px)" srcSet={portrait.src} />
        <Image src={landscape} fill alt="" unoptimized loading="eager" />
      </picture>
      <div>
        {kicker && <span className={s.kicker}>{kicker}</span>}
        <h1>{title}</h1>
      </div>
      <div className={s.scenes} role="group" aria-label={label}>
        {covers.map((_, i) => (
          <button
            key={i}
            aria-pressed={i === scene}
            aria-label={`${label} ${i + 1}`}
            onClick={() => setScene(i)}
          >
            0{i + 1}
          </button>
        ))}
      </div>
    </div>
  );
}
