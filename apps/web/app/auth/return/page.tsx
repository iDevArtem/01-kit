"use client";
import { ExternalLogin } from "@/components/external-login";
import { useAccount } from "@/components/session";
import { Brand } from "@/components/brand";

export default function ReturnPage() {
  const { t } = useAccount();
  return (
    <main className="wrap content callback">
      <Brand />
      <h1>{t.externalLogin}</h1>
      <ExternalLogin callback />
    </main>
  );
}
