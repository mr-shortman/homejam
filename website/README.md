# Homejam documentation

The [user guide](https://mr-shortman.github.io/homejam/docs/) is a static site generated from Markdown with Node 24.
Run these commands in `website/`.

```sh
pnpm install
pnpm dev                 # http://localhost:4321/docs/ with automatic rebuilds
pnpm build               # open dist/index.html directly or host all of dist/
pnpm check               # links, button labels, search results and translations
pnpm typecheck && pnpm test
```

## GitHub Pages

1. In [Settings → Pages](https://github.com/mr-shortman/homejam/settings/pages), under **Build and deployment**, set **Source** to
   **GitHub Actions**. The workflow builds the site from `website/`. The repository's `docs/` folder holds technical notes.
2. Merge through `develop` into `main`. Changes to the website and its inputs trigger the
   [Website workflow](../.github/workflows/website.yml). To publish again, use **Actions → Website → Run workflow** and select `main`.
3. Check that the [project address](https://mr-shortman.github.io/homejam/) and
   [documentation address](https://mr-shortman.github.io/homejam/docs/) both open the guide.

If deployment branches are restricted under **Settings → Environments → github-pages**, allow `main` there.
The [Pages publishing guide](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site#publishing-with-a-custom-github-actions-workflow)
explains how GitHub creates the environment. The workflow uses GitHub's built-in token.

The workflow tests the pages, then uploads all of `website/dist/`. The two entry files, `index.html` and `docs/index.html`, go straight
to `docs/<locale>/overview.html`. The language picker saves the reader's preference. Otherwise the browser languages decide, with
English as the fallback and for readers without JavaScript. Page links and assets are relative. The build takes `PAGES_BASE_URL`
from GitHub Pages for canonical URLs, the sitemap and the 404 page. For another host, set it to the project URL **before** `/docs/`.

## Files

| Path | Content |
|---|---|
| `content/<locale>/` | One language: a Markdown file per page, and `locale.json` with all other texts and the words of the search |
| `src/site.ts` | Areas, their chapters and pages |
| `src/build.ts`, `src/layout.ts` | Entry points, page layout, search index and sitemap |
| `src/style.css` | Typography, navigation, light and dark themes |
| `src/markdown.ts` | The Markdown and its additions, described at the top of the file |
| `src/client/` | Search, planner, tabs, language and theme selection |
| `src/check.ts` | What a page has to fulfil |
| `src/screenshots.ts` | Captures light and dark versions of the app in `images/` |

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
- `locale.json`, everything but the keys. `{q}` and the keys in `[…]` stay (`[Enter]` may get its local name). Keep the
  `diagram` and `songWay` labels short enough for their boxes.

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
