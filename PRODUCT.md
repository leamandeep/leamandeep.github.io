# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: **hiring managers and remote-sensing / geospatial professionals** evaluating Aman Deep as an ML × Earth-observation practitioner. Their job is to quickly judge capability and fit — scanning the body of work, the technical depth behind it, and reachable proof — with as little friction as possible.

Secondary (not the lead audience): peers and learners who read the technical write-ups.

## Product Purpose

A personal professional home for Aman Deep (ML × Earth observation). It showcases his work through two kinds of content — **experiments** (write-ups with approaches and numbers) and **demos** (working, interactive playgrounds) — alongside **reading** notes on papers and models.

Success = a hiring manager or remote-sensing professional forms a clear, positive read on his capability and can reach him with no hassle. The experience must feel **professional, clean, low-clutter, modern, and easy to walk through.**

## Positioning

The work is shown, not just described: hands-on experiments that carry real **approaches and numbers**, plus **working demos/playgrounds** the visitor can try — not only static write-ups. This is the differentiator over a plain blog or a GitHub README.

## Operating Context

Content is authored as Markdown/MDX via the Keystatic CMS in `pnpm dev`, built to a static site (Astro), and deployed on Netlify. Posts are organized into three visible log types the visitor navigates by: **work** (experiments), **reading** (paper/model notes), and **demo** (playgrounds).

## Capabilities and Constraints

- Three-way content split — **work / reading / demo** — is a confirmed, correct product decision and must stay visible in the UI. The interactive/playground section is named **"demo"** (the user's term for "playground"); do not rename it "playground."
- Static output (no server-side APIs); interactive bits are client-side React/Svelte islands.
- Existing design system and voice (see Brand Commitments) are binding for future work.
- **Open / deferred (user-flagged, not yet built):** the site currently reads as static; the user wants more **interactivity**, specifically an **interactive SVG**, as a future effort ("we will look at some another day"). Do not treat as in-scope now.

## Brand Commitments

- Name / voice: Aman Deep, first-person, confident but plain ("I build AI that reads the planet"). Restrained, professional, modern — minimal, low-clutter, low-noise.
- The finalized design system in `AGENTS.md` (Geist type, off-white/#1B1B1B themes, spacing-driven hierarchy, work/reading/demo separation, month-only lowercase list headings) is a confirmed constraint and remains authority for refinements.

## Evidence on Hand

Real, linkable assets found in code (do not fabricate others):
- GitHub: https://github.com/leamandeep
- LinkedIn: https://linkedin.com/in/leamandeep
- Email: mailto:deep.aman6174@gmail.com
- Open-source demo repo: https://github.com/leamandeep/vlm_satellite_segmentation
- Working interactive demo: Land Cover Segmentation (`logType: demo`).
- Posts: 3 `work` (experiments), 1 `reading`, 1 `demo`.

**Absent — must not be invented without the user:** CV/résumé, Google Scholar, ORCID, Hugging Face, datasets, peer-reviewed publications, testimonials, employer logos.

## Product Principles

1. **Reduce friction to the work and to contact** — a visitor reaches any project and the "reach out" action with no hassle.
2. **Show, don't tell** — prefer working demos and real numbers over claims.
3. **Clarity over density** — the three-way split and clean hierarchy exist so capability reads at a glance.
4. **Professional restraint** — modern, clean, low-clutter; expression lives in precise detail, not ornament.
5. **Preserve the confirmed system** — voice, design system, and work/reading/demo structure are durable.

## Accessibility & Inclusion

No product-specific accessibility standard was stated by the user. Open decision — confirm whether a target such as WCAG AA is required. (The existing theme is keyboard/contrast-conscious but has no formal requirement on record.)
