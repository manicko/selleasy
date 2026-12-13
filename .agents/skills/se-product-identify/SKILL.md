---
name: se-product-identify
description: Identify the product in a Selleasy listing, research key specifications, get the user's confirmation, and have a separate agent verify the findings. Use when a listing needs model identification or fact checking.
---

# Identify the product

Resolve the listing and follow stages 1–5 of the project's `LISTING_PREPARATION.md`. Review all original photos, prioritize markings and primary sources, and present a concise table of buyer-relevant specifications with sources and uncertainty.

Wait for the user's confirmation before asking a separate agent to independently verify the identity and key facts. Resolve discrepancies, return a changed identification for confirmation, and report when visual search or a separate agent is unavailable.

Return the identification, specifications, observed condition and accessories, sources, and verification status. Hand these facts to `$se-listing-write` or `$se-listing-prepare` when requested.

<!-- selleasy-background-integration-v1 -->
## Optional visual aid, not evidence replacement
If background clutter obstructs visual comparison, an auxiliary cutout may be prepared using `$se-background-remove` only when useful. Keep it under previews, label it a derivative, and verify all identification, labels, accessories, condition and independent review against the originals. Do not infer missing details from a mask.
