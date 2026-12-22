"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { ChevronDown, ChevronUp, LogIn } from "lucide-react";
import { Dialog } from "@zeroone-delivery/ui";
import { useRouter } from "next/navigation";
import { slug } from "@/lib/product";
import { Auth } from "@/components/auth";
import { KitLink, Toolbar } from "@/components/brand";
import { useAccount } from "@/components/session";
import { Mark, scenes } from "@/components/scenes";
import styles from "./home.module.css";

export default function Page() {
  if (slug !== "01-kit") return <Auth mode="login" standalone />;
  return <Showcase />;
}

function Showcase() {
  const { t, session } = useAccount();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open && session?.user) router.replace("/account");
    if (new URLSearchParams(window.location.hash.slice(1)).has("tgWebAppData")) setOpen(true);
  }, [session, router, open]);
  const gallery = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  const last = active === scenes.length - 1;
  const next = last ? 0 : active + 1;

  useEffect(() => {
    if (!gallery.current) return;
    const panels = Array.from(gallery.current.children);
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.intersectionRatio >= 0.5) setActive(panels.indexOf(entry.target));
      }
    }, { threshold: 0.5 });
    for (const scene of panels) observer.observe(scene);
    return () => observer.disconnect();
  }, []);

  return (
    <main className={styles.home}>
      <header>
        <a className={styles.logo} href="#scene-1" aria-label="01">
          <Mark />
        </a>
        <button
          className={styles.login}
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          aria-label={t.login}
          title={t.login}
        >
          <LogIn size={24} aria-hidden="true" />
        </button>
      </header>
      <div ref={gallery} aria-hidden="true">
        {scenes.map((image, i) => (
          <div className={styles.scene} id={`scene-${i + 1}`} key={image.landscape.src}>
            <picture className={styles.background}>
              <source media="(orientation: portrait)" srcSet={image.portrait.src} />
              <Image src={image.landscape} fill unoptimized alt="" loading={i === 0 ? "eager" : "lazy"} />
            </picture>
          </div>
        ))}
      </div>
      <footer>
        <KitLink />
        <nav>
          {scenes.map((image, i) => (
            <a key={image.landscape.src} href={`#scene-${i + 1}`} aria-current={i === active ? "step" : undefined}>
              0{i + 1}
            </a>
          ))}
        </nav>
        <a className={styles.arrow} href={`#scene-${next + 1}`} aria-label={`0${next + 1}`}>
          {last ? <ChevronUp /> : <ChevronDown />}
        </a>
      </footer>
      <Dialog open={open} className={styles.panel} title={t.login} closeLabel={t.close}
        header={<Toolbar />} busy={busy} onDismiss={() => setOpen(false)}>
        <Auth mode="login" onBusy={setBusy} />
      </Dialog>
    </main>
  );
}
