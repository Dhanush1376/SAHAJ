/**
 * Central brand configuration. The product name is not final: change it here and every screen,
 * the document title and the interface strings (via the `{brand}` placeholder) follow.
 * Static files that cannot read this module (index.html, public/brand/*.svg wordmarks,
 * site.webmanifest) carry the name too — update them alongside.
 */
export const BRAND = {
  name: "Sahaj",
  /** Short line used under the wordmark and in the document title. */
  tagline: "Government benefits, made simple",
  /** Colours used by the mark. Keep in sync with --brand / --accent in styles.css. */
  colors: { primary: "#7A1F2E", cream: "#F6ECDC", gold: "#D4A24C", goldDeep: "#B8862F", ink: "#18181B", onPrimary: "#FFFFFF" },
} as const;

export type Brand = typeof BRAND;
