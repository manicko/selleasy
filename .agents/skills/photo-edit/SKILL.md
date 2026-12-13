---
name: photo-edit
description: Edit a Selleasy listing's original photos in a consistent visual style, with one preview for approval and marketplace-ready exports. Use for photo editing, retouching, or preparing a listing's photo set.
---

# Edit listing photos

Resolve one listing under `data/input` and read the listing workflow and export standard in the project's `PHOTO_EDITING.md`. Review the whole set, discuss the desired look in plain language, and wait for approval of one representative preview before editing the remaining photos.

Load `components/scripts/Use-PhotoTools.ps1` in the active PowerShell process. Use the installed `photo-xmp-editing` skill for reversible edits and the installed `image-manipulation-image-magick` skill for framing checks and final exports. Preserve the item's appearance and condition. Apply the approved look with per-frame corrections.

Review the complete set and verify the dimensions, sRGB profile, and file size of each export. Save final JPEGs and matching XMP sidecars in the listing output folder, preserving the originals and relative paths. Record framing or compression exceptions in the listing's edit notes.
