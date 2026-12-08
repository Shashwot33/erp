import { describe, expect, it } from "vitest";

import { resources } from "./i18n";

describe("admin translations", () => {
  it("covers the same interface in English and Nepali", () => {
    expect(Object.keys(resources.ne.translation).sort()).toEqual(
      Object.keys(resources.en.translation).sort(),
    );
    for (const locale of Object.values(resources)) {
      expect(Object.values(locale.translation).every((value) => value.trim())).toBe(true);
    }
  });
});
