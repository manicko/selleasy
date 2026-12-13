# Selleasy

For photo editing, follow the [listing workflow in PHOTO_EDITING.md](PHOTO_EDITING.md#listing-photo-workflow). Use the installed Photo XMP Editing and ImageMagick skills with the local project tools. Review the selected listing and agree on the visual brief with the user, then obtain approval on a representative preview (or a labeled 2–4 variant board when the look is uncertain) before applying the style to the full set.

For product identification and listing preparation, follow [LISTING_PREPARATION.md](LISTING_PREPARATION.md). Work from all originals for one selected listing. Confirm the identification with the user, then have a separate agent verify the model and key specifications before preparing descriptions. Run this workflow independently of photo editing.

| Command | Responsibility |
| --- | --- |
| `$se-background-remove` | Local segmentation, mask review and cutout for approved background changes. |
| `$se-photo-edit` | Agree on a preview, edit the full photo set, and verify exports. |
| `$se-product-identify` | Identify the product, confirm it with the user, and verify its key specifications independently. |
| `$se-listing-write` | Propose styles and draft descriptions from confirmed facts. |
| `$se-price-research` | Research comparable asking prices and completed sales for a selected market. |
| `$se-listing-prepare` | Coordinate identification, writing, and optional price research. |

## Model routing

### OpenCode Go

- Use DeepSeek V4.1 Flash for routine work, initial visual judgment, product research, descriptions, and independent verification in a separate agent after user confirmation. Target 95% of tasks.
- Use the `visual-market` role with Qwen3.8 Flash when a visual ambiguity persists after local checks and assessment by the default model. Target 3% of tasks.
- Use the `complex-review` role with GLM-5.3 for engineering blockers that persist after a practical attempt with the default model. Target 2% of tasks.
- Use the percentages as planning targets. Route based on the actual task and reuse evidence from previous stages. Report unavailable models or independent verification.

### Codex

- Use `gpt-6-luna` at low reasoning effort for coordination, information extraction, initial product research, descriptions, and routine operations. Raise effort to medium when the task needs more analysis. Use Standard speed by default.
- Use the `visual-market` role (`gpt-6.1-terra`) for visual analysis, photo editing decisions, and market comparisons when a model change adds value. If the current model is already Terra, do this work in the current thread. Use the `independent-verifier` role (`gpt-6.1-terra`, medium) for the separate verification after user confirmation.
- Use the `complex-review` role (`gpt-6.2-sol`, medium) for an unresolved issue involving complex product identification, difficult photo corrections, conflicting sources, or a previous failed approach. Use higher reasoning only when needed. Use an Astra model only after explicit user approval for that task.

### Both clients

- Delegate only the work that needs the specialist model or an independent check. Pass relevant facts, settings, and sources in place of repeating completed work. For independent verification, pass the original evidence or identifiers and withhold the initial conclusion until the verifier reports.
- Use local deterministic tools for image processing, calculations, file operations, and formatting. For visual judgment, start with a reduced-resolution preview and inspect original-resolution crops when fine details matter. Reuse verified product facts, research sources, edit settings, and intermediate results.

<!-- selleasy-background-integration-v1 -->
## Background removal
Use `$se-background-remove` (or ask OpenCode for `se-background-remove`) for local object segmentation and mask/cutout generation. The original background remains the default. Integrate approved replacements into `$se-photo-edit` after the lossless developed render and before final framing. Use BiRefNet General first and compare COD on ambiguous edges; preserve all originals and product evidence. See [BACKGROUND_REMOVAL.md](BACKGROUND_REMOVAL.md).

For fresh shell calls use `se-tool.cmd` rather than assuming environment changes persist. Accept explicitly selected loose input files with `--flat-only`; never combine nested listings. For final delivery use `verify_exports.py` through the project Python and retain original hashes, real XMP and separate composite provenance.
