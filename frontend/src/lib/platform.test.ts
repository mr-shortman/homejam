import { describe, expect, it } from "vitest";
import { hasDataPlan, isIos } from "./platform";

function nav(userAgent: string, platform: string, maxTouchPoints = 0) {
  return { userAgent, platform, maxTouchPoints };
}

describe("isIos", () => {
  it("is true for iPhone, iPad and iPod user agents", () => {
    expect(isIos(nav("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", "iPhone", 5))).toBe(true);
    expect(isIos(nav("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)", "iPad", 5))).toBe(true);
    expect(isIos(nav("Mozilla/5.0 (iPod touch; CPU iPhone OS 15_0 like Mac OS X)", "iPod", 5))).toBe(true);
  });

  it("is true for iPadOS reporting MacIntel with touch points", () => {
    expect(isIos(nav("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 5))).toBe(true);
  });

  it("is false for a Mac without touch points", () => {
    expect(isIos(nav("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 0))).toBe(false);
  });

  it("is false for Android and Windows", () => {
    expect(isIos(nav("Mozilla/5.0 (Linux; Android 14; Pixel 8)", "Linux armv8l", 5))).toBe(false);
    expect(isIos(nav("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Win32", 0))).toBe(false);
  });
});

describe("hasDataPlan", () => {
  const of = (connection?: object) => hasDataPlan({ connection } as unknown as Navigator);

  it("knows mobile data and the wish to save data", () => {
    expect(of({ type: "cellular" })).toBe(true);
    expect(of({ type: "wifi", saveData: true })).toBe(true);
    expect(of({ type: "wifi", saveData: false })).toBe(false);
  });

  it("is false where the browser says nothing", () => {
    expect(of()).toBe(false);
    expect(of({ effectiveType: "4g", saveData: false })).toBe(false);
  });
});
