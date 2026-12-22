import policy from "./credentials.json";
import type { Copy } from "./i18n";
export type Mode = "login" | "register" | "recover";
export function validate(
  mode: Mode,
  name: string,
  password: string,
  confirm: string,
  code: string,
): keyof Copy | null {
  if (!name || !password || (mode === "recover" && !code)) return "required";
  if (mode === "login" && name.includes("@"))
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(name) ? null : "invalidRequest";
  if (!new RegExp(policy.username).test(name) || policy.reserved.includes(name.toLowerCase()))
    return "reserved";
  if (mode !== "login") {
    const length = [...password.normalize("NFC")].length;
    if (length < policy.minPassword || length > policy.maxPassword) return "weak";
    if (password.normalize("NFC") !== confirm.normalize("NFC")) return "mismatch";
  }
  return null;
}
