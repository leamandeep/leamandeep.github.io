# AGENTS.md — leamandeep.github.io

Personal site of Aman Deep (ML × Earth observation), built on the **Astro Chiri** theme.

## Commands (pnpm ONLY — never npm/yarn)

- `pnpm dev` — dev server with Keystatic CMS (runs link-metadata script first)
- `pnpm build` — typecheck + build; must pass before committing
- `pnpm new` — scaffold a new post (`scripts/new-post.ts`)
- `pnpm typecheck` / `pnpm lint` / `pnpm format` — run before finishing any task

## Project structure

- Content: `src/content/posts/**.mdx` (frontmatter schema in `src/content.config.ts`)
  - Every post has `logType: "work" | "reading" | "playground"` — this distinction must stay visible in the UI
  - About page: `src/content/about/about.md`
- Theme config: `src/config.ts` (site info, layout, date/post options) — never hardcode values that belong here
- Components: `src/components/{layout,ui,widgets}/`
- Styles: `src/styles/` — `global.css` defines `--sans` / `--serif` / `--mono` and theme tokens;
  self-hosted fonts are declared in `src/styles/fonts.css` with woff2 files in `public/fonts/`
- Markdown pipeline: custom remark/rehype plugins in `src/plugins/` (wired in `astro.config.ts`)
- Imports from `src/` use the `@/` alias (e.g. `@/utils/date`)
- Data plots use **Chart.js** (installed), themed via `PixelCropExplorer.astro`: monochrome series
  from CSS tokens, mono axes, dark-mode-aware (re-reads tokens on theme change), reduced-motion
  safe. Real data goes in the component's arrays; keep the optical/SAR (or measured) series truthful.
- Interactive pixel figures (`TemporalEncodingGrid.astro`, `PixelCropExplorer.astro`) are 6×6
  grayscale grids; click or arrow-key to select. Shades interpolate `--pixel-low` → `--pixel-high`,
  and missing data paints `--nodata`. Never introduce hues here — the theme is black/gray.
- Caveat (`--cursive`) is the handwriting voice, used only for the home hero's "p.s." note.
  Do not use cursive inside blog prose.
- Feeds/OG: `src/pages/{rss.xml.ts,atom.xml.ts,open-graph/}` — keep new post routes covered by these

## Conventions

- Static output (`output: "static"`) — no server-side APIs; interactive bits are React/Svelte islands
- TypeScript strict; keep `astro check` clean
- Match existing code style: no semicolons in `.ts`? — follow Prettier (`pnpm format` decides)
- Prefer modifying Chiri's components over adding parallel ones; keep the theme minimal

## Design system (navthings-inspired, finalized)

- Font: Geist / Geist Mono / Geist Italic everywhere, incl. KaTeX math (post.css overrides)
- Light: off-white #f6f6f4; Dark: neutral #1B1B1B; soft gradient backdrop,
  crossfaded via html::before/::after opacity. Grain is dark-mode-only
  (subtle SVG-noise overlay); light mode stays clean.
- Blog body text is gray (--text-secondary); headings/strong stay --text-primary.
  Bold weight is 500 (medium). Hierarchy comes from spacing, not size.
- Home = a bold Hero statement (large lowercase headline with a single teal
  `--mark` highlight on a key word) + labeled contact links with a tilted arrow
  (→ rotated ~‑40°), then playground / work / writing as bold **numbered indexes**
  (`LogIndex.astro`: 01..NN, title left, date right, hairline rows, staggered
  entrance). No cards, no accordions.
- /work, /writing, /playground reuse the same `LogIndex.astro` numbered index under a
  lowercase page heading. The legacy 15px-row `PostList.astro` (month-grouped)
  now lives only on /tags/[tag].
- Backdrop: soft gradient (light #f6f6f4 wash / dark #09251c wash) — grain
  texture on dark mode only (subtle, overlay-blend); light mode has no grain
- Color: monochrome paper-and-ink; the only accent is the cool-teal text
  highlight (--mark), used solely as the inline ==highlight==. See DESIGN.md.
- Dark-mode images: after the light image line add `![](name-dark.svg "dark")`;
  rehype-dark-images pairs them and CSS swaps per theme
- Theme toggle icons are CSS-driven (html.dark class) — never toggle icons in JS
