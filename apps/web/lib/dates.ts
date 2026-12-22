export function accountDate(locale: string, timeZone = "UTC", time = true) {
  const options = { dateStyle: "medium", timeStyle: time ? "short" : undefined } as const;
  try {
    return new Intl.DateTimeFormat(locale, { ...options, timeZone });
  } catch {
    return new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" });
  }
}
