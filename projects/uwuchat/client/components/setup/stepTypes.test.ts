import { describe, it, expect } from "vitest";
import { initialStep, visibleStepsFor } from "./stepTypes";

describe("visibleStepsFor", () => {
  it("keeps every step when not local", () => {
    expect(visibleStepsFor(false)).toEqual([
      "name",
      "language",
      "recovery-key",
      "verify-email",
    ]);
  });

  it("leaves out the email check when local", () => {
    expect(visibleStepsFor(true)).toEqual([
      "name",
      "language",
      "recovery-key",
    ]);
  });
});

describe("initialStep", () => {
  it("starts with name until one is saved", () => {
    expect(initialStep(null)).toBe("name");
    expect(initialStep(null, true)).toBe("name");
    const noName = {
      display_name: "",
      preferred_language: "en",
    };
    expect(initialStep(noName, true)).toBe("name");
  });

  it("asks for language next", () => {
    const noLang = {
      display_name: "Sam",
      preferred_language: "",
    };
    expect(initialStep(noLang)).toBe("language");
    expect(initialStep(noLang, true)).toBe("language");
  });

  it("lands on recovery-key for hosted users before verify-email", () => {
    const saved = {
      display_name: "Sam",
      preferred_language: "en",
    };
    expect(initialStep(saved)).toBe("recovery-key");
    expect(initialStep(saved, false, false)).toBe("recovery-key");
    expect(initialStep(saved, false, true)).toBe("verify-email");
  });

  it("never lands on the email check when local", () => {
    const saved = {
      display_name: "Sam",
      preferred_language: "en",
    };
    expect(initialStep(saved, true)).toBe("language");
    expect(initialStep(saved, true, true)).toBe("language");
  });
});
