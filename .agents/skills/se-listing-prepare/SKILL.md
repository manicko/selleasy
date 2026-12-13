---
name: se-listing-prepare
description: Coordinate product identification, user confirmation, independent verification, description writing, and optional price research for one Selleasy listing. Use for preparing a complete listing from its original photographs.
---

# Prepare a listing

Resolve one listing and read the project's `LISTING_PREPARATION.md`. Load each named project skill at its stage, using its `SKILL.md` under `.agents/skills` if it is not already in context.

Start with `$se-product-identify`, wait for confirmation of the model, and handle independent verification as directed. Pass the confirmed facts to `$se-listing-write` and honor the user's choice of styles and number of variants. Ask whether the user wants market research, then use `$se-price-research` only when requested. Reuse completed stages when their confirmations and evidence are available.

Save the assembled, approved materials as `data/output/<listing>/LISTING.md` using the existing output folder. Carry forward material uncertainties and report any unavailable verification. This workflow can run independently of photo editing.

<!-- selleasy-background-integration-v1 -->
## Independent photo workflow
Photo editing is optional and separate from identification, description and price research. When the user requests publication-ready photos, route to `$se-photo-edit`; when they specifically request a cutout, route to `$se-background-remove` with their chosen background. Do not change photos automatically while writing the listing or use a cutout as the sole evidence of condition.
