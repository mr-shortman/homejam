/**
 * The Markdown of the pages. A small part of the language, plus what this website needs:
 *
 *   ## Title {#id}            headings need an id, the same one in both languages
 *   ::also word, other words  what people type into the search when they mean this section
 *   ::apps web, android       which apps can do it
 *   ::error code              heading with the text the app shows for this error
 *   ::error code | meaning    the same in a language the app does not speak, with what the text means
 *   ::planner                 a part drawn by `widgets.ts`
 *   :::tip … :::              also note, warning, details Title, tabs with lines like `== Name`
 *   [[Settings → Devices]]    buttons and pages of the app; a test looks each one up in its texts
 *   [k:Shift+→]               keys
 *   [text](page#id)           other pages by their slug
 */

export interface Section {
  id: string;
  level: number;
  title: string;
  also: string[];
  /** Plain text for the search. */
  text: string;
  /** Beginning of the section for the preview of the search. */
  preview: string;
}

export interface Rendered {
  html: string;
  sections: Section[];
  /** Slugs with or without `#id`. */
  links: string[];
  labels: string[];
  images: string[];
}

export interface Context {
  /** Title of the page: the text before the first heading belongs to it. */
  title: string;
  also: string[];
  errorText: (code: string) => string;
  widget: (name: string, argument: string) => string;
  image: (name: string, alt: string) => string;
  calloutTitle: (kind: string) => string;
  copyLabel: string;
}

export function escapeHtml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

const PREVIEW_BLOCKS = 2;
const CALLOUTS = new Set(["tip", "note", "warning"]);
const LIST_ITEM = /^(\s*)(?:[-*]|(\d+)\.)\s+(.*)$/;
const BLOCK_START = /^(?:#{2,4} |```|::|\||\s*(?:[-*]|\d+\.)\s|!\[)/;

/** Text of inline Markdown without its marks. */
export function plain(source: string): string {
  return source
    .replace(/\[\[(.+?)\]\]/g, (_, label: string) => label.replace(/\{\w+\}/g, "…"))
    .replace(/\[k:(.+?)\]/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/(^|\W)\*(\S.*?)\*/g, "$1$2");
}

export function render(source: string, context: Context): Rendered {
  const links: string[] = [];
  const labels: string[] = [];
  const images: string[] = [];
  let section: Section = { id: "", level: 1, title: context.title, also: context.also, text: "", preview: "" };
  const sections = [section];
  let previewed = 0;
  let depth = 0;
  let tabGroup = 0;

  function open(level: number, title: string, id: string): string {
    section = { id, level, title: plain(title), also: [], text: "", preview: "" };
    sections.push(section);
    previewed = 0;
    return `<h${level} id="${id}">${inline(title)}<a class="anchor" href="#${id}" aria-label="#">#</a></h${level}>`;
  }

  function heard(text: string): void {
    section.text += `${text} `;
  }

  function inline(text: string): string {
    const kept: string[] = [];
    const keep = (html: string) => `\u0000${kept.push(html) - 1}\u0000`;
    let out = text.replace(/`([^`]+)`/g, (_, code: string) => keep(`<code>${escapeHtml(code)}</code>`));
    out = escapeHtml(out);
    out = out.replace(/\[\[(.+?)\]\]/g, (_, path: string) => {
      const parts = path.split(" → ");
      labels.push(...parts);
      return keep(`<span class="ui">${parts.map((part) => `<b>${part.replace(/\{\w+\}/g, "…")}</b>`).join('<i aria-hidden="true"></i>')}</span>`);
    });
    out = out.replace(/\[k:(.+?)\]/g, (_, keys: string) =>
      keep(keys.split("+").map((key) => `<kbd>${key}</kbd>`).join(" + ")),
    );
    out = out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label: string, target: string) => {
      if (/^https?:/.test(target)) return `${keep(`<a href="${target}" rel="noopener">`)}${label}${keep("</a>")}`;
      links.push(target);
      const [slug, id] = target.split("#");
      const href = `${slug ? `${slug}.html` : ""}${id ? `#${id}` : ""}`;
      return `${keep(`<a href="${href}">`)}${label}${keep("</a>")}`;
    });
    out = out.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(^|[^\w*])\*(\S[^*]*?)\*/g, "$1<em>$2</em>");
    // Twice: what is kept may contain kept parts, like code in a link.
    for (let round = 0; round < 2; round++) out = out.replace(/\u0000(\d+)\u0000/g, (_, index: string) => kept[Number(index)] ?? "");
    return out;
  }

  function code(lines: string[], info: string): string {
    const title = /title="([^"]+)"/.exec(info)?.[1];
    const text = lines.join("\n");
    heard(text);
    const body = escapeHtml(text).replace(/(^|\n[ \t]*|[ \t]{2,})(#[^\n]*)/g, '$1<span class="comment">$2</span>');
    return (
      `<figure class="code">${title ? `<figcaption>${escapeHtml(title)}</figcaption>` : ""}` +
      `<pre tabindex="0"><code>${body}</code></pre>` +
      `<button type="button" class="copy" data-copy>${escapeHtml(context.copyLabel)}</button></figure>`
    );
  }

  function table(lines: string[]): string {
    const cells = (line: string) =>
      line.replace(/^\||\|\s*$/g, "").split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
    const [head = "", , ...rows] = lines;
    const titles = cells(head);
    for (const row of [head, ...rows]) heard(`${cells(row).map(plain).filter(Boolean).join(" · ")}.`);
    const hasHead = titles.some((title) => title !== "");
    return (
      `<div class="table" tabindex="0"><table>` +
      (hasHead ? `<thead><tr>${titles.map((title) => `<th scope="col">${inline(title)}</th>`).join("")}</tr></thead>` : "") +
      `<tbody>${rows.map((row) => `<tr>${cells(row).map((cell) => `<td>${inline(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    );
  }

  function list(lines: string[]): string {
    const first = LIST_ITEM.exec(lines[0] ?? "");
    const ordered = first?.[2] !== undefined;
    const items: string[][] = [];
    for (const line of lines) {
      const match = LIST_ITEM.exec(line);
      if (match && (match[1] ?? "").length === 0) items.push([match[3] ?? ""]);
      else items.at(-1)?.push(line.replace(/^ {1,3}/, ""));
    }
    const html = items.map((item) => {
      const body = blocks(item);
      const only = /^<p>((?:(?!<p>)[\s\S])*?)<\/p>/.exec(body);
      return `<li>${only && !item.includes("") ? body.replace(only[0], only[1] ?? "") : body}</li>`;
    });
    return ordered ? `<ol class="steps">${html.join("")}</ol>` : `<ul>${html.join("")}</ul>`;
  }

  function container(kind: string, argument: string, lines: string[]): string {
    if (CALLOUTS.has(kind)) {
      const title = argument || context.calloutTitle(kind);
      heard(title);
      return `<aside class="callout ${kind}"><p class="callout-title">${inline(title)}</p>${blocks(lines)}</aside>`;
    }
    if (kind === "details") {
      heard(plain(argument));
      return `<details><summary>${inline(argument)}</summary><div>${blocks(lines)}</div></details>`;
    }
    if (kind === "tabs") {
      const tabs: { name: string; lines: string[] }[] = [];
      for (const line of lines) {
        const name = /^== (.+)$/.exec(line)?.[1];
        if (name) tabs.push({ name, lines: [] });
        else tabs.at(-1)?.lines.push(line);
      }
      const group = `tabs-${++tabGroup}`;
      const buttons = tabs.map(({ name }, index) => {
        heard(name);
        return `<button type="button" role="tab" id="${group}-${index}" aria-controls="${group}-${index}-panel" aria-selected="${index === 0}"${index === 0 ? "" : ' tabindex="-1"'}>${escapeHtml(name)}</button>`;
      });
      const panels = tabs.map(
        (tab, index) =>
          `<div role="tabpanel" id="${group}-${index}-panel" aria-labelledby="${group}-${index}"><p class="tab-name">${escapeHtml(tab.name)}</p>${blocks(tab.lines)}</div>`,
      );
      return `<div class="tabs"><div role="tablist">${buttons.join("")}</div>${panels.join("")}</div>`;
    }
    throw new Error(`Unknown container :::${kind}`);
  }

  function directive(name: string, argument: string): string {
    if (name === "also") {
      section.also.push(...argument.split(",").map((term) => term.trim()));
      return "";
    }
    if (name === "error") {
      const [code = "", meaning] = argument.split(" | ");
      const html = open(3, context.errorText(code), code);
      section.also.push(code, code.replace(/_/g, " "));
      if (!meaning) return html;
      section.also.push(meaning);
      return `${html}\n<p class="meaning">${inline(meaning)}</p>`;
    }
    return context.widget(name, argument);
  }

  function blocks(lines: string[]): string {
    const out: string[] = [];
    const push = (html: string, quotable = true) => {
      if (html === "") return;
      out.push(html);
      if (depth === 1 && quotable && previewed < PREVIEW_BLOCKS) {
        previewed++;
        section.preview += html;
      }
    };
    depth++;
    let at = 0;
    while (at < lines.length) {
      const line = lines[at] ?? "";
      if (line.trim() === "") {
        at++;
        continue;
      }
      const heading = /^(#{2,4}) (.+?)(?: \{#([\w-]+)\})?$/.exec(line);
      if (heading) {
        const title = heading[2] ?? "";
        const id = heading[3];
        if (!id) throw new Error(`Heading without an id: ${title}`);
        push(open((heading[1] ?? "").length, title, id), false);
        at++;
        continue;
      }
      if (line.startsWith("```")) {
        const end = lines.findIndex((other, index) => index > at && other.trim() === "```");
        if (end < 0) throw new Error(`Code without an end: ${line}`);
        push(code(lines.slice(at + 1, end), line.slice(3)));
        at = end + 1;
        continue;
      }
      const box = /^:::(\w+)\s*(.*)$/.exec(line);
      if (box) {
        let open = 1;
        let end = at + 1;
        for (; end < lines.length; end++) {
          const other = lines[end] ?? "";
          if (/^:::\w/.test(other)) open++;
          else if (other.trim() === ":::" && --open === 0) break;
        }
        if (open > 0) throw new Error(`Container without an end: ${line}`);
        push(container(box[1] ?? "", box[2] ?? "", lines.slice(at + 1, end)));
        at = end + 1;
        continue;
      }
      const command = /^::(\w+)\s*(.*)$/.exec(line);
      if (command) {
        push(directive(command[1] ?? "", command[2] ?? ""), false);
        at++;
        continue;
      }
      const image = /^!\[(.*)\]\(([\w-]+)\)$/.exec(line);
      if (image) {
        images.push(image[2] ?? "");
        push(context.image(image[2] ?? "", image[1] ?? ""), false);
        at++;
        continue;
      }
      if (line.startsWith("|")) {
        let end = at;
        while ((lines[end] ?? "").startsWith("|")) end++;
        push(table(lines.slice(at, end)));
        at = end;
        continue;
      }
      if (LIST_ITEM.test(line)) {
        let end = at + 1;
        for (; end < lines.length; end++) {
          const other = lines[end] ?? "";
          if (other === "" && !/^(?:\s{2,}\S|[-*] |\d+\. )/.test(lines[end + 1] ?? "")) break;
          if (other !== "" && !/^\s{2,}/.test(other) && !LIST_ITEM.test(other)) break;
        }
        push(list(lines.slice(at, end)));
        at = end;
        continue;
      }
      let end = at + 1;
      while (end < lines.length && (lines[end] ?? "").trim() !== "" && !BLOCK_START.test(lines[end] ?? "")) end++;
      const text = lines.slice(at, end).map((part) => part.trim()).join(" ");
      heard(plain(text));
      push(`<p>${inline(text)}</p>`);
      at = end;
    }
    depth--;
    return out.join("\n");
  }

  const html = blocks(source.split("\n"));
  return { html, sections, links, labels, images };
}
