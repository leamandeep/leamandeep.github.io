---
version: 1
slug: "src-pages-playground-lidar-vlm-astro"
primary_target: "src/pages/playground/lidar-vlm.astro"
related_targets: []
---

# Surface brief — /playground/lidar-vlm/

- **Scope:** `src/pages/playground/lidar-vlm.astro`
- **Mode:** Experience
- **Audience:** hiring managers and remote-sensing professionals arriving from the playground index.
- **Job:** try the LiDAR-VLM playground: upload an image or LAS file, see the staged input and pipeline progress, orbit an empty full-bleed survey grid that will hold the point cloud.
- **Proof:** live three.js stage, real client-side validation, stage-aware progress bar, no backend calls yet.
- **Constraints:** site header/footer and monochrome paper-and-ink system; image PNG/JPEG <=10 MB; LAS/LAZ <=50 MB; empty 3D scene; no backend; no vertical scrolling panel.

## Direction contract

- **THESIS:** A full-screen survey instrument where the LiDAR grid is the page, not a boxed widget, and the controls sit in one floating left-hand console that collapses instead of scrolling.
- **OWN-WORLD:** Paper-and-ink tokens, Geist Mono instrumentation, hairline-bordered 10px console with backdrop blur over a live infinite procedural grid; no teal except the one inline highlight rule.
- **STORY:** The visitor lands on an open 3D survey space, understands they can upload an image or LAS/LAZ tile, drops a file, sees it staged with pipeline progress waiting for the backend, and orbits the empty grid.
- **FIRST VIEWPORT:** Full-viewport three.js grid; floating left console (~19rem) holding title, back link, top progress bar, upload dropzone, staged tile card, pipeline stages and scene options; quiet readouts bottom-right; site header fixed above.
- **FORM:** whole-surface extension in established world; composition pinned by user answers ("Menu and option should be floating on left side ... put them in something that could be ajustable ... Add grid accross whole space ... grid should all area"; seed: 5ec45e2cbcfec318).
- **FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance".
