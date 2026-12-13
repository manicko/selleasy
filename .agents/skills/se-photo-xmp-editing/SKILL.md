---
name: se-photo-xmp-editing
description: Non-generative photo development and creative color grading with editable darktable XMP sidecars, with or without a reference. Use for 调色、修图、肤色优化、主体提亮、风格化调色、参考图匹配、直方图/语义区域分析、darktable XMP 编写与可复现全尺寸导出。
---

# Photo development with editable XMP

Develop from the untouched original and deliver an editable darktable XMP with
a reproducible full-resolution sRGB export. Use `photo-xmp` for authoring,
inspection, masks, validation, and rendering; this skill supplies photographic
decisions. Discover supported modules and exact flags from CLI help. Inspect
darktable source or extend the CLI only for an uncovered capability or a
demonstrated encoding discrepancy. Do not generate or borrow replacement pixels
unless the user changes the task.

## Establish the intended result

For a narrow edit or fixed mask experiment, preserve its requested operation,
strength, and boundary. In broader development, feedback about a defect keeps
the original photographic brief active: repair its cause and reassess the whole
result, including successful parts affected by the repair.

For broader development, use an actual user-designated image as a visual
reference when supplied. Otherwise translate the text and photograph into a
style brief using [style-briefs.md](references/style-briefs.md). A creator's name
is a description to interpret, not a visual reference or a preset name.

Record a short color story, the intended overall lightness of the scene, and
two or three visible relationships to preserve and improve. Bright surroundings
may support an airy portrait; a quieter setting may suit an intimate one. Judge
the requested atmosphere at viewing size as well as skin, vitality and material
detail. This gives the edit a destination beyond technical correction.

When skin is material to the edit, read
[skin-tone-optimization.md](references/skin-tone-optimization.md).
Choose **sweet portrait / 糖水人像** when the full brief calls for a bright, clean,
soft, refined, person-led result. Fresh, airy daylight portraits usually select
its `open` finish; explicit high-key selects `very-open`, deliberately stronger
natural shaping selects `natural-shaped`. These describe the developed face,
not the scene's exposure or the person's complexion. Source shade/backlight
does not require dark skin, and luminous skin does not require a bright
background. For this branch read
[scene-adaptive-sweet-portrait.md](references/scene-adaptive-sweet-portrait.md).
Read [sweet-portrait-self-calibration.md](references/sweet-portrait-self-calibration.md)
when a portrait endpoint remains uncertain or a documented audit is needed.

## Default to a short development loop

Build one complete first look with coordinated tone and color changes, render
once, and review it against the brief and available reference. Revise the most
important visible limitation, then recheck affected qualities. There is no
candidate quota or fixed round limit: an accepted first look needs no invented
alternative, and a visible defect still needs repair after several rounds.

Use visual review by default. Add semantic samples, statistics or audit records
only to answer a concrete uncertainty or satisfy a requested evidence deliverable.
Portraits, reference matching and batches do not automatically require them.
Reading a diagnostic reference does not activate all its tools or examples.

Keep one compact task record, reusing an existing log: source metadata and hash,
brief, current XMP hash/render, export settings, and the current decision or
unresolved issue. Retain useful renders as decisions occur; do not produce a
report for every stage. Stop developing when the brief and delivery checks are
satisfied, then package the accepted result.

## Establish tools and source integrity

Run `photo-xmp doctor` once per environment and inspect the runtime and
`workflow_tools` report. Use `capabilities` and command help as needed. Diagnose
a missing selected tool once; repair it within authorized setup or use a
documented equivalent. See [toolchain-setup.md](references/toolchain-setup.md).
If selecting native AI masks, discover the installed doctor's flags and require
a successful runtime/model load as described in the masking guide.

Keep source bytes unchanged. Record SHA-256, dimensions, ICC profile, EXIF
orientation, darktable version, and brief. Keep XMPs, previews, analysis, and
finals distinguishable. Resolve this skill directory as `PHOTO_XMP_SKILL_DIR`;
run its standalone Python helpers with `uv run` for PEP 723 dependencies.

Choose implicit source-dependent darktable defaults or inheritance from this
photograph's own XMP. Never transplant camera profiles, White Balance,
orientation, denoise calibration, or masks from another image. Continue an
accepted stage with `--input-xmp`. Direct edits patch supplied fields of an
existing module; use `--replace` only to reset it deliberately.

## Build only the processing the photograph needs

1. **Geometry and capture.** Resolve orientation, crop, and perspective before
   coordinates. Inspect noise, highlight headroom, haze, and technical color.
   Use White Balance/Color Calibration for an actual capture error; denoise and
   haze removal only for their diagnosed problems. See
   [technical-foundation.md](references/technical-foundation.md).
2. **Tone and attention.** Choose bright-material/sky placement alongside scene
   lightness, midtone slope, black anchors and subject/environment allocation.
   Preserve material depth while opening the intended light; compare control
   response as well as mask coverage using
   [tonal-hierarchy.md](references/tonal-hierarchy.md). The tonal parent may
   contain both global and local structure.
3. **Skin and materials.** Separate unwanted cast removal, needed luminosity,
   and lip/cheek vitality. A measurement sample excluding lips does not make
   an editing mask exclude them. Prefer targeted hue/color correction over
   blanket skin desaturation when only yellow/orange is excessive; preserve
   legitimate warmth in the setting as well as lips and cheeks.
4. **Palette.** Organize environment families and accents with Color Balance
   RGB, Color Equalizer, or deliberate channel curves as appropriate. Keep
   accepted skin and materials independent from look strength. Read
   [creative-color-grading.md](references/creative-color-grading.md).
5. **Local finish and detail.** Use local light, grade protection, or material
   correction only for a remaining visible need. Select the boundary the edit
   requires using [masking-workflow.md](references/masking-workflow.md), including
   its coverage checks at the applied strength. After tone/color are stable,
   apply justified scale-specific detail treatment and inspect native details.

These jobs can share a round. In a set, select a completed visual anchor
and settle difficult-light representatives beside it before extending the look.
Use the [coherent-set workflow](references/creative-color-grading.md#develop-a-coherent-set)
for recurring materials and cross-image acceptance.
One control may suffice; pixel-pipeline order differs from history append order,
so inspect actual renders.

## Compare useful alternatives

Keep useful accepted states as they occur. Technical, tonal, skin, grade and
final are decision roles, not required export stages. Several roles may share
a render. Before broad color/tone work that can disturb accepted skin/materials,
retain its current render for regression; use an approved reference when one
exists. Do not reconstruct invented parents to fill an audit. Broad figure lighting
belongs to tonal structure, even if its mask happens to include skin.

Choose the next comparison from what most limits the completed photograph at
viewing size. Resolve that before polishing a smaller feature. Change one
photographic relationship while preserving successful ones; this can require
several coordinated controls. Create an alternative only when it tests an
unresolved choice or the user asks for options; reuse existing candidates when
they already test it. Establish the requested skin finish visually before
treating its parent as accepted. If it still looks underlit or the endpoint is
uncertain, use the portrait guide's targeted comparison. First confirm the
intended difference is visible. A nominal parameter change tests little if the
relevant material barely moves. If the
best remains an improving endpoint with headroom, extend that choice; if a
candidate is plainly excessive, refine it before deciding the weaker one wins.

Use anonymous labels or swap comparison order when choosing close alternatives.
First assess the full composition at intended size, then face/material context,
then 100% details. Enlarging a preview is useful for sample placement, but does
not establish native detail quality. Record what the chosen candidate gains and
what it preserves. Avoid treating extra brightness, desaturation, contrast, or
style strength as improvement in itself.

For a claimed single-parameter experiment, `audit_xmp_axis.py` checks XMP
structure and decoded `--vary-parameter` paths. `params` alone is a container,
not proof of a single axis. Blend-only refinement has a narrower inspection
scope documented in the masking workflow.

Upstream changes invalidate the affected downstream evidence: geometry changes
coordinates; technical color changes skin/palette judgments; substantial tone
changes require rechecking color, parametric masks and highlights; a grade needs
skin/material regression; denoise or resize changes detail judgments.

Reuse unchanged renders, region maps and accepted decisions. A set overview and
relevant face/figure views can be existing images viewed together; create boards
only when they make comparison easier. Inspect consequential local masks through
the masking guide's surface review during development. Recheck only evidence
invalidated by a later change; the final export can supply native-detail review.

## Analyze what needs explanation

Use measurement for an uncertain cast, clipping, tonal compression, skin/limb
relationship or set mismatch. Name the question first, then use
[region-design.md](references/region-design.md) and `analyze_photo.py` to place
and visually verify only relevant samples. Compare aligned geometry; references
need their own regions. Reuse inspected maps and use `--no-plots` when only
updated statistics are useful.

Read lightness, color, texture and semantic content together. Whole-frame or
dark-clothing-dominated subject medians cannot certify a face; a near-white
area increase alone does not prove clipping. A numeric cue calls for a contextual
look, not automatically a new candidate or full audit. Correct a visible defect;
retain a justified light/material difference without manufacturing an alternative.

## Accept and deliver

First view each completed look alone at its intended size: does its atmosphere
fulfil the brief? Then compare useful alternatives and inspect native detail,
checking the declared relationships and actual light. In a set, transfer
relationships across light classes rather than slider values. Use
[diagnostics.md](references/diagnostics.md) for a visible failure; preserve
successful parts while repairing its actual cause.

For portraits, inspect face/limb color and lightness, lip/cheek vitality, changed
materials and mask behavior in context. For a set, also compare skin and recurring
materials beside the chosen anchor. Confirmed defects or unresolved visual
uncertainty keep the affected image in revision; a missing optional report does
not. Detailed evidence acceptance is available in the
[optional portrait audit](references/sweet-portrait-self-calibration.md#optional-strict-audit),
with its additional records and comparison requirements.

Run `photo-xmp validate` on the final XMP. Produce one full-resolution sRGB export
with fresh-config `photo-xmp render`, or reuse an already inspected export made
from that exact source, XMP, runtime and export configuration. Inspect its native
detail, dimensions, orientation and profile, and recheck source SHA-256. Resolve
invalid parameters, unknown modules, conversion warnings, invalid masks or
unintended global application. Width/height flags are for deliberate previews.
Deliver one clearly named image and editable XMP per final look; keep diagnostics
outside finals. Include relevant runtime/export settings in the task record so
the result can be reproduced.

A second fresh-config render and `verify_pixels.py` comparison are needed when
the user requests reproduction proof, the runtime/export pipeline changes, or output
stability is in doubt. Do not rerender an unchanged accepted export merely for
packaging. Pixel comparison measures decoded pixels without ICC conversion; use
a justified small tolerance for multithreading/JPEG rounding when necessary.
Use `build_delivery_manifest.py` when a machine-readable provenance package is
requested or useful for a handoff; per-image manifests are optional otherwise.

Run darktable renders serially by default. Fresh configs isolate databases but
do not prove concurrent pixel pipelines stable; use higher concurrency only
after it works in this environment. Lightweight analysis and XMP construction
can run in parallel.

<!-- selleasy-background-integration-v1 -->
## SellEasy background handoff
Keep the original and editable XMP intact. For a requested background change, first render the developed image to a full-resolution opaque sRGB working file; hand that file to `$se-background-remove`. BiRefNet PNG masks are external raster derivatives, not native darktable XMP masks. Do not claim that they can be imported into darktable without a separately verified conversion. Re-render and regenerate the mask after crop, rotation or other geometry changes. Keep the final composite and mask separate from the XMP. See [BACKGROUND_REMOVAL.md](../../../BACKGROUND_REMOVAL.md).
