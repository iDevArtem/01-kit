import "@fontsource-variable/inter/wght.css";
import "./globals.css";
import type { ReactNode } from "react";
import { name, slug, defaultLocale, preferencePrefix } from "@/lib/product";
import { cookies } from "next/headers";
import { SessionProvider } from "@/components/session";
import { localeOf } from "@/lib/i18n";

export const metadata = { title: name, robots: { index: false, follow: false } };

export default async function Layout({ children }: { children: ReactNode }) {
  const jar = await cookies();
  const locale = localeOf(jar.get(preferencePrefix + "-locale")?.value ?? defaultLocale);
  const theme = jar.get(preferencePrefix + "-theme")?.value === "dark" ? "dark" : "light";
  return (
    <html lang={locale} data-theme={theme} data-product={slug}>
      <body>
        <SessionProvider initial={{ locale, theme }}>{children}</SessionProvider>
      </body>
    </html>
  );
}
