"use client";
import { Input } from "@zeroone-delivery/ui";
import { useAccount } from "./session";
import { field } from "./private-page";
export function reauth(fields: FormData) {
  return { password: field(fields, "password"), factor: field(fields, "factor").trim() || null };
}

export function Proof({ factor }: { factor: boolean }) {
  const { t } = useAccount();
  return (
    <>
      <Input
        required
        name="password"
        type="password"
        autoComplete="current-password"
        label={t.oldPassword}
        maxLength={512}
      />
      {factor && (
        <Input
          required
          name="factor"
          autoComplete="one-time-code"
          label={t.factor}
          maxLength={64}
          spellCheck={false}
        />
      )}
    </>
  );
}
