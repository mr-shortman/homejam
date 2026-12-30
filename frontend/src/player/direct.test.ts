import { expect, it } from "vitest";
import { directUrl, resetDirect, setDirectAvailable } from "./direct";

it("asks for no node when the page does not allow it", () => {
  const url = "/api/tracks/1/stream?v=x";
  const violation = (effectiveDirective: string) =>
    document.dispatchEvent(Object.assign(new Event("securitypolicyviolation"), { effectiveDirective }));
  setDirectAvailable(true);
  violation("img-src");
  expect(directUrl(url, "x")).toBe(`${url}&direct=1`);
  violation("media-src");
  // Another network does not change the page.
  resetDirect();
  expect(directUrl(url, "x")).toBe(url);
});
