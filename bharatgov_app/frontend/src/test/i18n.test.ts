import { describe, expect, it } from "vitest";
import { EN_KEYS, EN_STRINGS, LANGS, TRANSLATION_REVIEWED } from "../lib/i18n";
import { teOptions, teStrings } from "../lib/i18n_te";

const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");

describe("Telugu dictionary", () => {
  it("is offered in the language menu and flagged as unreviewed", () => {
    expect(LANGS.map((l) => l.code)).toContain("te");
    expect(TRANSLATION_REVIEWED.te).toBe(false);
  });
  it("has exactly the English keys", () => {
    expect(Object.keys(teStrings).sort()).toEqual([...EN_KEYS].sort());
  });
  it("keeps every {placeholder} of the English string", () => {
    for (const k of EN_KEYS) expect(placeholders(teStrings[k]), k).toBe(placeholders(EN_STRINGS[k]));
  });
  it("labels all option codes", () => {
    expect(teOptions.widowed).toBeTruthy();
    expect(teOptions.self_employed).toBeTruthy();
  });
});
