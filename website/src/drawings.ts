/** The logo and the two diagrams. */
import type { LocaleTexts } from "./locale.ts";

/** The note of the logo. */
export const LOGO =
  '<svg class="logo" viewBox="6 3 54 58" aria-hidden="true"><path d="M26 9a4 4 0 0 1 8 0V45A14 14 0 1 1 26 32.350z"/><path d="M37.500 7.500A2.500 2.500 0 0 1 40.200 5A22 22 0 0 1 59 23.800A2.500 2.500 0 0 1 56.500 26.500H40A2.500 2.500 0 0 1 37.500 24z"/></svg>';

const WIDTH = 168;
const HEIGHT = 66;

function box(x: number, y: number, [title = "", line = ""]: readonly string[], kind = ""): string {
  return `<g class="box ${kind}" transform="translate(${x} ${y})"><rect width="${WIDTH}" height="${HEIGHT}" rx="16"/><text x="${WIDTH / 2}" y="29" class="name">${title}</text><text x="${WIDTH / 2}" y="49">${line}</text></g>`;
}

/** Arrows point from the side that connects. */
export function partsDiagram(text: LocaleTexts["diagram"]): string {
  return `<figure class="diagram"><div class="scroll" tabindex="0"><svg viewBox="0 0 860 270" role="img" aria-label="${text.label}">
  <defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
  <g class="lines">
    <path d="M170 135H226" marker-end="url(#tip)"/>
    <path d="M86 168V236H226" class="extra" marker-end="url(#tip)"/>
    <path d="M314 203V172" class="extra" marker-end="url(#tip)"/>
    <path d="M398 122C440 122 420 34 456 34" marker-end="url(#tip)"/>
    <path d="M460 135H402" class="extra" marker-end="url(#tip)"/>
    <path d="M460 236C420 236 440 148 402 148" class="extra" marker-end="url(#tip)"/>
    <path d="M630 135H686" class="extra" marker-end="url(#tip)"/>
  </g>
  ${box(2, 102, text.apps)}${box(230, 102, text.server, "main")}${box(460, 1, text.sources)}${box(460, 102, text.bridge, "extra")}${box(690, 102, text.speakers)}${box(460, 203, text.analyzer, "extra")}
  ${box(230, 203, text.node, "extra")}
  </svg></div></figure>`;
}

export function songWay({ label, steps }: LocaleTexts["songWay"]): string {
  return `<div class="way" role="img" aria-label="${label}">${steps.map((step) => `<span>${step}</span>`).join("<i></i>")}</div>`;
}
