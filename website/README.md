# The website with the documentation

Static pages from Markdown, for GitHub Pages or any other place. No framework: `src/build.ts` and Node are enough.

```sh
pnpm install
pnpm dev                 # http://localhost:4321, builds again after a change
pnpm build               # dist/, also opens straight from the disk
pnpm typecheck && pnpm test
```

| Path | Content |
|---|---|
| `content/<locale>/` | One language: a Markdown file per page, and `locale.json` with all other texts and the words of the search |
| `src/site.ts` | Areas, their chapters and pages |
| `src/style.css` | The look: neutral ground, large type, hairlines. The only color is the accent; it comes from the cover that somebody picks on the start page, so any hue has to work |
| `src/home.ts`, `src/client/start.ts` | The start page and what moves on it. Without JavaScript or with little motion everything is there at once |
| `src/markdown.ts` | The Markdown and its additions, described at the top of the file |
| `src/client/` | What runs in the browser: search, planner, tabs, start page |
| `src/check.ts` | What a page has to fulfil |
| `src/screenshots.ts` | Takes the pictures of the app in `images/`, light and dark. The start page and all pages show the one that fits |

The app is described as it is: button names stand in `[[…]]` and are compared with the texts of the app, error messages come from
`frontend/src/i18n/errors.ts`, and a test finds variables and commands that no page mentions.

## Change a page

1. Change `content/en/<page>.md`, and the same in `content/de/`.
2. `pnpm stamp de <page>` notes that the German page fits the new English one.
3. The other languages show a hint with a link to the English page until somebody translates the change and stamps them as well.
   `pnpm check` lists what is behind.

A new heading needs an id, `## Title {#id}`, and a line `::also …` with other words for the search. Is it an answer to a question people
ask? Add the question to `search.cases` in `locale.json`.

## Translate

A folder in `content/` is a language, its name the code (`it`, `pl`). There is nothing to register. Copy the files of `content/en/`,
translate them, and run `pnpm check it` until it says "fine", then `pnpm stamp it`.

**Write as somebody who grew up with the language and explains the app to a friend.** Address the reader informally where that is usual for
apps in this language, and stay with one form. Translate meaning, not words: short sentences, plain words, no English sentence structure.
Use the technical terms that people really use in this language, also when they are English ones (server, playlist, backup). Use the
quotation marks, number format and typography of the language. The names of the areas (Set up, Use, Run, Help) stand in the bar at the top, so
one short word each.

Translate:

- `title`, `description` and `also` at the top, headings, text, tables, titles of boxes and tabs, captions of images.
- `::also` lines: not word by word. Write what people in this language type into a search for this section: everyday words, synonyms, whole
  questions, and the English terms they use as well.
- Comments in code blocks.
- `::error code` becomes `::error code | what the message means`. The app shows the English message, this line explains it.
- `locale.json`, everything but the keys. `{q}`, and the keys in `[…]` stay (`[Enter]` may get its local name). `diagram` and `scene`
  texts have to stay short. `\n` in a headline starts a new line of at most 20 characters. `manifest` is a text with links: translate the
  words, keep the targets.

Keep exactly:

- Names in `[[…]]`. The app speaks English and German, so other languages show its English buttons. Where the meaning is not obvious, add it
  in the sentence or in brackets behind it: `[[Keep all]] (zachowaj wszystkie)`.
- Names of questions and answers of `setup.sh` in bold, in English for the same reason, with the meaning behind them.
- Ids `{#…}`, the order of the sections, link targets, `::apps`, image names, commands, file names, variables.
- The number of rows of tables, and every fact and number.

`search` in `locale.json`:

- `stopWords`: words of this language that say nothing about a topic (a, is, how, my, can, please), and the English ones.
- `synonyms`: each list is one meaning, single words only. Take over the English lists and add the words of this language to each, in their
  basic form, without accents if you like: accents do not matter in the search.
- `endings`: common endings of nouns, verbs and adjectives of this language, that are cut off to compare word forms. At most 30.
- `cases`: the questions of the English file as people would ask them in this language, some with a typo. The target stays. `pnpm check`
  fails when the section is not among the first three results. Then add better words to its `::also` line or to `synonyms`, rather than bending
  the question.
