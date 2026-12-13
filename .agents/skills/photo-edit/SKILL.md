---
name: photo-edit
description: Color-grade original Selleasy listing photos with the Rich Natural style and deliver numbered marketplace exports. Use for natural photo enhancement, retouching, or preparing a listing's photo set.
---

# Edit listing photos

Resolve one listing under `data/input` and read the listing workflow, duplicate selection, and export standard in the project's `PHOTO_EDITING.md`. Run `components/scripts/photo_selection.py` with the project Python before calling a visual model or editing. Resolve candidate groups conservatively and protect every distinctive detail. When duplicates are confirmed, show the numbered contact sheet and groups, and wait for the user's choice of automatic selection, manual selection, or processing all photos. Apply PQS after automatic selection is approved and save the selection record.

During the initial review, offer the background choice if the user has not already made it. Offer to keep the original background as the default or replace it with a background the user chooses. Use the user's explicit choice in the preview.

Use the [Rich Natural default](../../../PHOTO_EDITING.md#rich-natural-default-style) for requests such as «сделай сочнее» or «как у фотографа». Apply color grading to the original photo pixels and preserve believable lighting. Build richness with selective vibrance and midtone contrast, holding overall brightness close to the source when exposure is already good. Keep steel and white labels neutral, retain texture in shadows, and control specular highlights. Compare one preview with its original at listing size and inspect critical details at full resolution. Wait for approval before applying the look across the selected set. Process all originals when the user chose that option.

Load `components/scripts/Use-PhotoTools.ps1` in the active PowerShell process. Use darktable through the installed `photo-xmp-editing` skill for reversible adjustments and the installed `image-manipulation-image-magick` skill for local framing checks and exports. Preserve the item's geometry, materials, real colors, markings, and condition. Apply the approved appearance with per-frame corrections.

If the user chooses a replacement background, follow the guide's background integration checks and correct visible seams, halos, spill, jagged edges, or unnatural contact shadows before accepting the export.

Review the whole set using the guide's publication-order rules. Choose the cover, rank the remaining selected images, and keep real wear and defects visible. Recommend excluding weak or redundant frames and preserve every original. Verify the export standard and save the selected JPEGs directly in the existing listing output folder as `001.jpg`, `002.jpg`, and onward. Map these names to the originals and XMP sidecars in the edit notes. Record framing or compression exceptions there.
