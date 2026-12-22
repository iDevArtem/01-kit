import type { Model } from "./api";
import product from "../../../product.json";

export const { name, slug, locale: defaultLocale } = product;
export const preferencePrefix = slug === "01-kit" ? "kit" : slug;
export const uiCatalog = "uiCatalog" in product ? product.uiCatalog === true : true;

export function hasIntegrations(features: Model["Features"] | null) {
  return !!(features?.apiKeys || features?.bots || features?.google || features?.telegram);
}
