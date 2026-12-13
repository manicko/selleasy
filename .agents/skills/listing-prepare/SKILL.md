---
name: listing-prepare
description: Coordinate product identification, user confirmation, independent verification, description writing, and optional price research for one Selleasy listing. Use for preparing a complete listing from its original photographs.
---

# Prepare a listing

Resolve one listing and read the project's `LISTING_PREPARATION.md`. Load each named project skill at its stage, using its `SKILL.md` under `.agents/skills` if it is not already in context.

Start with `$product-identify`, wait for confirmation of the model, and handle independent verification as directed. Pass the confirmed facts to `$listing-write` and honor the user's choice of styles and number of variants. Ask whether the user wants market research, then use `$price-research` only when requested. Reuse completed stages when their confirmations and evidence are available.

Save the assembled, approved materials as `data/output/<listing>/LISTING.md` using the existing output folder. Carry forward material uncertainties and report any unavailable verification. This workflow can run independently of photo editing.
