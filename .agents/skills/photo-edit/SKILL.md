---
name: photo-edit
description: Edit a Selleasy listing's original photos with the Rich Natural default style, check background integration, and deliver numbered marketplace exports. Use for photo editing, retouching, or preparing a listing's photo set.
---

# Edit listing photos

Resolve one listing under `data/input` and read the listing workflow, duplicate selection, and export standard in the project's `PHOTO_EDITING.md`. Run `components/scripts/photo_selection.py` with the project Python before calling a visual model or editing. Resolve candidate groups conservatively and protect every distinctive detail. When duplicates are confirmed, show the numbered contact sheet and groups, and wait for the user's choice of automatic selection, manual selection, or processing all photos. Apply PQS after automatic selection is approved and save the selection record.

Start from the [Rich Natural default](../../../PHOTO_EDITING.md#rich-natural-default-style) unless the user specifies another look. Build the appearance from the original pixels using local, non-generative adjustments. Compare a representative preview with its original and refine it if it still looks flat or dull. Wait for approval before editing the remaining selected photos. Process all originals when the user chose that option.

Load `components/scripts/Use-PhotoTools.ps1` in the active PowerShell process. Use darktable through the installed `photo-xmp-editing` skill for reversible adjustments and the installed `image-manipulation-image-magick` skill for local framing checks and exports. Preserve the item's geometry, materials, real colors, markings, and condition. Apply the approved appearance with per-frame corrections.

For background changes, follow the guide's background integration checks. Inspect the mask and critical boundaries at original resolution. Refine them for the material, detail, and lighting. Correct visible seams, halos, spill, jagged edges, or unnatural contact shadows before accepting the export.

Review the whole set using the guide's publication-order rules. Choose the cover, rank the remaining selected images, and keep real wear and defects visible. Recommend excluding weak or redundant frames and preserve every original. Verify the export standard and save the selected JPEGs directly in the existing listing output folder as `001.jpg`, `002.jpg`, and onward. Map these names to the originals and XMP sidecars in the edit notes. Record framing or compression exceptions there.
