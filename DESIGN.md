---
name: Aman Deep — ML × Earth Observation
description: A quiet, monochrome professional home where the work is the only color.
colors:
  # --- one accent: the text highlight (the only chromatic token) ---
  false-color: "#cdf0e6"
  false-color-dark: "#2f4a44"
  # --- light surfaces & ink ---
  paper: "#f6f6f4"
  ink: "#111111"
  graphite: "#5d5d5c"
  fog: "#8c8c8a"
  hairline: "#e4e3df"
  code: "#efeee9"
  # --- dark surfaces & ink ---
  charcoal: "#1b1b1b"
  chalk: "#ededeb"
  ash: "#a3a3a0"
  shadow-line: "#343433"
  code-dark: "#262625"
typography:
  display:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  card:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1.1875rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.75
    letterSpacing: "-0.02em"
  row:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "-0.02em"
  label:
    fontFamily: "'Geist Mono', 'SF Mono', SFMono-Regular, ui-monospace, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  card: "10px"
  pill: "9999px"
spacing:
  page-top: "6rem"
  gutter: "1.5rem"
  measure: "42rem"
  row-gap: "1.25rem"
components:
  highlight-light:
    backgroundColor: "{colors.false-color}"
    rounded: "2px"
  highlight-dark:
    backgroundColor: "{colors.false-color-dark}"
    rounded: "2px"
  tag-pill:
    backgroundColor: "{colors.code}"
    textColor: "{colors.graphite}"
    rounded: "{rounded.pill}"
    padding: "0.25em 0.75em"
  tag-pill-hover:
    backgroundColor: "{colors.code}"
    textColor: "{colors.ink}"
  table:
    backgroundColor: "{colors.code}"
    rounded: "{rounded.lg}"
---

# Design System: Aman Deep — ML × Earth Observation

## Overview

**Creative North Star: "The Quiet Instrument"**

This site behaves like a calibrated reading device for a remote-sensing scientist's work. The interface itself recedes — a near-monochrome field of paper-and-ink grays, generous whitespace, and a single hairline border doing the work that boxes and shadows usually do. Nothing competes with the content. Hierarchy comes from weight and spacing, not from size jumps or color, so a hiring manager or remote-sensing professional can scan work → reading → playground in seconds and reach out without friction.

The one place the system turns chromatic is a **cool-teal text highlight** ("False Color") — a deliberate, rare signal reserved for emphasis inside prose. Its rarity is the design: when color does appear, it means something, the way a single flagged value stands out on an otherwise neutral readout. Light mode stays crisp and clean; dark mode adds a fine, almost-imperceptible grain that gives the charcoal field a matte, physical feel without adding clutter.

The aesthetic is modern, restrained, and professional by subtraction — the opposite of a decorated portfolio. Every surface earns its place or disappears.

**Key Characteristics:**
- Monochrome paper-and-ink; the only color is the teal highlight.
- Hierarchy from weight (500) + spacing, never from size steps or dividers.
- Flat by default — depth from a soft gradient backdrop, never from box-shadows.
- Dark mode carries a subtle grain; light mode stays clean.
- Body text sits in soft gray; headings, links, and emphasis pop back to full ink.

## Colors

A disciplined monochrome with exactly one drop of color. Grays carry structure; **False Color** teal is the sole accent, used only as a text highlight.

### Primary
- **False Color** (`#cdf0e6` light / `#2f4a44` dark): the entire chromatic budget. Applied only as the `==highlight==` behind inline text to flag the one phrase that matters on a page. It is never used for buttons, links, headers, or fills — see The One Drop of Color Rule.

### Neutral — light
- **Paper** (`#f6f6f4`): the page background (over a soft white→warm gradient wash).
- **Ink** (`#111111`): primary text — headings, links, strong, emphasis.
- **Graphite** (`#5d5d5c`): body prose text and secondary labels. Body sitting in gray (not ink) is intentional.
- **Fog** (`#8c8c8a`): tertiary text — dates, meta, muted decoration, focus outlines.
- **Hairline** (`#e4e3df`): borders, table rules, tag outlines. The system's entire notion of "edge."
- **Code Surface** (`#efeee9`): code blocks, table headers, tag-pill fills, tab containers.

### Neutral — dark
- **Charcoal** (`#1b1b1b`): page background (over a dark gradient + grain).
- **Chalk** (`#ededeb`): primary text.
- **Ash** (`#a3a3a0`): body / secondary text.
- **Shadow Line** (`#343433`): borders and rules.
- **Code Surface (dark)** (`#262625`): code and tinted surfaces.

### Data tokens
- **No Data** (`--nodata`, `#0d0d0c` light / `#f2f2f0` dark): the void color for interactive pixel grids — a satellite pixel with no observation at all (cloud-covered, masked) renders in this token, so "missing" is never confused with "dark but present". It is the inverse of the page, and it is the only solid fill a data grid carries.

### Named Rules
**The One Drop of Color Rule.** False-Color teal appears only as the inline text highlight — ≤1 moment per screen. Its power is scarcity; spend it and it stops meaning anything.

**The Gray-Body Rule.** Prose body text is graphite/ash, not full ink. Full ink is reserved for headings, links, and `strong`, so emphasis reads without changing size.

## Typography

**Display Font:** Geist (variable, with system-sans fallback)
**Body Font:** Geist (same family — this is a single-family system)
**Label/Mono Font:** Geist Mono (dates, meta, tags, code, measurement)
**Accent / Cursive Font:** Caveat (variable, self-hosted, `--cursive`) — the handwriting voice, used once: the "p.s." note under the home hero. Never inside blog prose.

**Character:** Geist is neutral, technical, and quietly modern — right for a scientific home base. Italic is a real self-hosted face, not synthesized (`font-synthesis: none`). Hierarchy is built from weight and vertical rhythm, so the type feels calm and editorial rather than loud.

### Hierarchy
- **Display** (500, 1.5rem, line-height 1.3, −0.01em): the page heading (`work`, `writing`, `playground`) and post titles. Lowercase for page headings. The single largest size in the system.
- **Card** (500, 1.1875rem, line-height 1.3): the index-card title (`--font-size-card`) — one step below Display, used only for card headings.
- **Body** (400, 1rem, line-height 1.75, −0.02em): all prose. Measure clamped near the `42rem` content width (~65–75ch). In-text subheads reuse Body size at weight 500 — no step up.
- **Row** (400, 0.9375rem): the shared "15px list-row" metric — post titles in lists and accordion headers. One token (`--font-size-row`) so list density stays identical everywhere.
- **Label** (Geist Mono, 0.8125rem): dates, reading counts, tags, code. Tabular numerals (`tnum`) for dates so columns align.

### Named Rules
**The Hierarchy-From-Weight Rule.** Emphasis comes from weight (regular 400 → bold 500) and spacing, not from growing the type. There is no "big subtitle." Bold is 500, never 700.

## Layout

A single centered reading column (`--content-width`, max ~`42rem`), top-heavy whitespace (`6rem` top padding, `1.5rem` side gutters) that relaxes to `4rem`/`1.35rem` under 768px, where the side margin collapses to `0 auto`. Content flows as a vertical list; the home page groups work / writing / playground into flat collapsible accordions (max 3 rows each), with full lists living on the dedicated `/work`, `/writing`, and `/playground` pages. Lists are newest-first, month-only lowercase group headings. Row gap is `1.25rem`; a title sits left, its date right on the same baseline (grid: `minmax(0,1fr) 2.5rem`). Density is the design — generous air between groups, tight alignment within a row.

## Elevation & Depth

**This system uses no box-shadows.** Depth is conveyed entirely by (1) the soft two-layer gradient *backdrop* that sits behind all content and crossfades between light and dark via opacity, (2) hairline borders for edges, and (3) `backdrop-blur` reserved for genuine overlays only — the full-screen image viewer and the floating code-copy control. Blur is a *state* treatment (something is on top of content), never surface decoration. Dark mode layers a fine SVG-noise grain over the charcoal gradient for a matte, physical texture; light mode stays flat and clean.

### Named Rules
**The Flat-By-Default Rule.** Surfaces carry no shadow. If depth is needed, it comes from the backdrop wash, a hairline border, or (for overlays only) blur — never from a drop shadow.

## Shapes

Gently rounded, quietly confident — a small set of reused steps, not arbitrary radii. Focus rings are the system's most distinctive shape: a **1.5px dashed** outline in Fog with a small corner radius (`rounded.sm` 4px) — deliberately manual-feeling, not a default glow. Small interactive elements — tag chips, social/link embeds, the code-copy control, the tokenization diagram's tokens — use `rounded.md` (6px). Cards, tables, and tabs use `rounded.lg` (8px). Sticky diagram stages and callout frames use `rounded.card` (10px). Tags are full pills (`rounded.pill` 9999px; the interactive demo's control pills use 999px). Data micro-chips — a pixel-grid cell or a scale swatch at ~11–36px — use **2px**, below `rounded.sm`, because 4px would turn them into blobs. There are no hard-offset block shadows and no one-sided accent borders.

## Components

### Text Highlight (the signature element)
- **Shape:** 2px corner radius, inline padding so the wash clears the glyphs.
- **Light / Dark:** False-Color teal (`#cdf0e6` / `#2f4a44`); text color inherits its host.
- The single moment of color on any page.

### Handwritten Note (the hero p.s.)
- Caveat at 1.5rem, weight 500, Graphite (not ink), tilted −1.2°, no background — one note, on the home hero only. It is the system's single human hand; blog prose stays entirely in Geist.

### Tag Pill
- **Style:** Code-surface fill, hairline (2px) border, pill radius, Geist Mono label in graphite.
- **Hover:** text lifts to ink and border warms to fog; fill unchanged.
- **Active:** tinted surface with a graphite border.

### Post List Row
- **Layout:** title left (Row size, weight 400), date right (Label, tabular), on a baseline grid.
- **Hover:** sibling rows dim to ~0.4 opacity; the hovered row restores to full and the title carries a single authored `cubic-bezier(0.16,1,0.3,1)` nudge — the one deliberate motion moment.
- No dividers, no cards, no arrows.

### Home Hero & Index
- **Hero:** a large lowercase statement (`clamp(2.5rem,7vw,3.75rem)`, 500) with the single **False Color** teal highlight (`--mark`) on one key word — the intended one moment of color. Below it a lede, then contact links as plain text + a **tilted arrow** (`→` rotated ~−40°) with a thin teal underline.
- **Index (`LogIndex.astro`):** used on the home and the work/writing/playground pages. Each row is `number (mono) · title (Display 1.5rem, 500) · date (mono)`, hairline-separated; hover tints the row faintly and lifts the number to ink. Staggered rise-in, reduced-motion safe.
- On the home each log-type is its own numbered section with an `all <label> →` link to its page. (The old `PostCards` grid was removed — cards read as clutter; the numbered index is the system's work list.)

### Links (prose)
- Always underlined; underline in Fog, shifting to Ink on hover. Plain underlined links ("show me more") replace button chrome.

### Code & Tables
- Code blocks on the code-surface with a floating blur-backed copy control; tables use a hairline grid, 8px radius, header row on the code surface.

### Navigation
- Minimal: a single site-title link (bold, ink) plus a sun/moon theme toggle (CSS-driven from `html.dark`). No link bar — the accordions are the navigation.

## Do's and Don'ts

### Do:
- **Do** keep hierarchy in weight (400→500) and spacing; keep the Display at 1.5rem as the ceiling.
- **Do** reserve False-Color teal for the inline text highlight only.
- **Do** convey edges with a hairline border (`#e4e3df` / `#343433`), not shadows or filled boxes.
- **Do** use Geist Mono only for data: dates, counts, tags, code.
- **Do** keep light mode grain-free and dark-mode grain subtle (~12%, overlay blend).
- **Do** preserve the work / reading / **playground** split and the "15px row" density token.

### Don't:
- **Don't** add box-shadows, gradients on components, gradient text, or a one-sided accent border on a rounded box.
- **Don't** reach 700-weight or a "big subtitle" — the jump from body to a large heading is a costume this system rejects.
- **Don't** use teal for buttons, links, fills, or headers; it is highlight-only.
- **Don't** add grain to light mode or make dark-mode grain heavy enough to read as dirt.
- **Don't** replace the dashed focus ring with a solid glow, or the underline links with buttons.
