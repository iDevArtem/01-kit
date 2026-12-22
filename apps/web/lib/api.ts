import { createClient, type ApiError } from "@zeroone-delivery/api-client";
import type { components, paths } from "./schema";

export type Model = components["schemas"];
export type Locale = Model["Locale"];
export type Theme = Model["Theme"];
export type Session = Model["SessionView"];
export type Profile = Model["Profile"];
export type Edit = Model["EditProfile"];
export type Preferences = Pick<Profile, "theme" | "locale">;
type Watch = { generation: () => number; invalidate: () => void };
let active: Watch | undefined;

export function watchSession(generation: Watch["generation"], invalidate: Watch["invalidate"]) {
  const current = { generation, invalidate };
  active = current;
  return () => {
    if (active === current) active = undefined;
  };
}

export function sessionChanged() {
  active?.invalidate();
}

export const apiOrigin = process.env.NEXT_PUBLIC_API_ORIGIN ?? "";

function observeSession() {
  const scope = active;
  if (!scope) return;
  const generation = scope.generation();
  return ({ code }: ApiError) => {
    if (
      scope === active &&
      scope.generation() === generation &&
      ["auth.expired", "auth.changed", "auth.csrf"].includes(code)
    )
      scope.invalidate();
  };
}

export const request = createClient<paths>((...args) => fetch(...args), observeSession, apiOrigin);
