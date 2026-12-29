type NavigatorInfo = Pick<Navigator, "userAgent" | "platform" | "maxTouchPoints">;

export function isIos(nav: NavigatorInfo = navigator): boolean {
  if (/iPhone|iPad|iPod/.test(nav.userAgent)) return true;
  return nav.platform === "MacIntel" && nav.maxTouchPoints > 1;
}

export function isAndroid(nav: Pick<Navigator, "userAgent"> = navigator): boolean {
  return /Android/.test(nav.userAgent);
}

export function isTouchDevice(): boolean {
  return (
    typeof window.matchMedia === "function" && window.matchMedia("(hover: none)").matches
  );
}

/** The connection costs by the amount, as far as the browser tells: only Chromium does, and the kind of network only on phones. */
export function hasDataPlan(nav: Navigator = navigator): boolean {
  const { connection } = nav as Navigator & { connection?: { saveData?: boolean; type?: string } };
  return connection?.saveData === true || connection?.type === "cellular";
}
