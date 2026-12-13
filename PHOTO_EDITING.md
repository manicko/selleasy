# Selleasy local photo editing
## Listing photo workflow

Work on one listing at a time. Prefer `data/input/<listing>`. If originals are loose directly in `data/input`, ask the user to confirm they belong to one listing and agree on a safe output folder name, then scan direct files only (`--flat-only`). Do not rename/move originals, include files from nested listings, or treat a root directory containing several listings as one product. The user chooses the listing and describes the desired result in everyday language. Codex chooses the editing settings and uses the installed Photo XMP Editing and ImageMagick skills with the local tools.
1. **Review the originals, background, and duplicates.** Run [local duplicate detection](#duplicate-detection-and-selection) on the complete listing before model calls or editing. Inspect the proposed groups and get the user's choice if duplicates exist. Review lighting, framing, and the details that show the product's actual condition. If the background has not been decided, offer to keep the original background as the default or replace it with a background the user chooses.
2. **Agree on the look.** Use [Rich Natural](#rich-natural-default-style) by default. Discuss the desired brightness, color, contrast, and framing with the user and follow any specific brief. Keep the product's real colors, materials, proportions, and visible wear recognizable.
3. **Show a representative preview.** Choose a representative original and save a rendered preview under `data/previews/<listing>`. If a clear brief is already approved, show one. If the user is choosing between uncertain styles or background parameters, generate 2–4 genuinely distinct variants on that same frame and use the preview grid below; do not make four near-identical variants or require a grid for every edit. Explain the visible differences briefly.
4. **Approve the style.** Refine that preview based on feedback. Wait for the user's approval before applying the style to the rest of the set.
5. **Edit the selected set.** Apply the approved look to the selected originals, or to all originals if requested. Adjust each image independently for its light, orientation, and framing. Include the representative image in the final set, reusing its approved export when it already meets the final settings.
6. **Review, order, and save.** Compare the whole edited set for visual consistency and each export against its original for accurate color, shape, surface detail, and visible defects. Check [background integration](#background-integration) when applicable, decide the [publication order](#photo-selection-and-publication-order), and verify the [photo export standard](#photo-export-standard). Save the ordered exports in the listing's existing `data/output/<listing>` folder.
Keep one short record per listing with the approved look, the representative preview, and the render settings. Retain the native XMP for each darktable-developed photo. A raster composite has a separate JSON recipe, mask and asset references; never invent an XMP or imply darktable rendered a composite it did not create. Use the existing manual preview and review steps for the next listing.
## Rich Natural default style
Make the existing photograph look richer and more polished through color and tone. Preserve the original background by default and maintain a believable lighting direction. Develop the original pixels through reversible darktable XMP adjustments and use ImageMagick for framing checks and export. Preserve the product's geometry, material, texture, markings, actual colors, and visible condition. A request for richer color or a professional finish calls for this treatment.
If the user chooses a replacement background during the initial review or explicitly requests one, apply the [background integration checks](#background-integration).
| Area | What to aim for |
| --- | --- |
| Light and tone | Correct exposure only where the capture needs it. If the original is already bright enough, keep its overall brightness and shape the midtones for more depth. Keep shadows readable and soften the brightest tones without flattening reflections. |
| Color | Correct unwanted color casts, then build richness with selective vibrance in muted colors. Keep steel, white labels, and other neutrals faithful to the source. Reduce overall saturation if selective color still looks exaggerated. |
| Detail and depth | Add restrained local contrast and sharpening where the source contains real texture. Use small, local tonal adjustments within the original scene to separate the product from its surroundings. |
Check for excessive saturation, artificial HDR, washed-out color, clipped highlights, crushed shadows, edge halos, harsh sharpening, plastic texture, and color shifts. Use the original as the reference for markings, materials, wear, and fine detail. Keep product reconstruction and replacement pixels out of the workflow.
Build one representative preview and compare it with its original at listing size. Check that the added richness is visible while the overall brightness and neutral materials still look credible. Inspect fine textures, lettering, and reflections at full resolution where needed. If the preview feels flat, adjust midtone contrast or selective color and compare again. After approval, adapt the adjustments to each frame and record the XMP and shared appearance in the edit notes.
## Duplicate detection and selection

Run the local scan before asking a visual model to inspect images or doing expensive edits. It uses SHA-256 for exact matches, orientation-normalized pHash and dHash for candidate similarity, and windowed grayscale SSIM to check structure. The scan uses the project's existing Pillow and NumPy. Its cache is keyed by original filenames, content hashes, and thresholds. It creates a numbered contact sheet and `duplicates.json` without changing the originals.
```powershell
$py = './components/tools/photo-xmp/Scripts/python.exe'
$scan = @('./components/scripts/photo_selection.py', './data/input/item', './data/previews/item/selection')
& $py @scan
```
For loose originals, use `se-tool.cmd python components/scripts/photo_selection.py data/input data/previews/<listing>/selection --flat-only` (substitute the actual listing name). Use the same `--flat-only` flag for every review of that scan. The duplicate thresholds and scoring remain unchanged.
Treat the numbered groups as candidates until differences have been checked. A local score cannot establish buyer relevance. Use a lightweight visual model only when the contact sheet or a detail crop leaves a meaningful difference unresolved. Preserve separate images for distinctive markings, accessories, configurations, damage, details, or useful alternative angles. Keep unresolved images separate. For large sets, show each numbered contact sheet page.
Use `originals` in `duplicates.json` to show the full original relative filenames.
When duplicates are confirmed, present the groups, original filenames, contact sheets, and recommended count. Wait for one of these choices before excluding any photograph:

1. Automatically select the best photograph from each confirmed group.
2. Let the user select photographs manually by their contact-sheet numbers.
3. Process all photographs, including duplicates.
Keep the completed selection in the scan's `selection.json`. Record only confirmed groups in `confirmed_groups`, with IDs from the contact sheet. Use the scan's `scan_key`, the selected `option`, and, for option 2, the user's `selected_ids`. Under option 3, keep every original in the editing set regardless of the later publication review. Preserve all originals on disk for every option.
### Automatic quality scoring

Use the ratings below only after the user chooses automatic selection. Score each criterion from 0 to 10. The helper computes the weighted total out of 100 using `sum(score * weight) / 10`.
| Rating key | Criterion | Weight |
| --- | --- | --- |
| `sharpness` | Sharpness and product detail | 30% |
| `composition` | Composition and product visibility | 25% |
| `exposure` | Exposure and highlight/shadow detail | 20% |
| `information` | Informative value and viewing angle | 10% |
| `color` | Color accuracy and contrast | 10% |
| `artifacts` | Noise and technical artifacts | 5% |
Pass product regions as an ID-to-box JSON object using `--regions`, for example `{"1":[0.15,0.12,0.91,0.88]}`. The local metrics report sharpness, clipped highlights and shadows, luminance range, and a noise proxy inside the object. Use those signals when scoring technical criteria and inspect product detail crops when a metric is inconclusive. Use visual judgment for framing, completeness, viewing angle, color fidelity, and artifacts that the metrics cannot distinguish.
Focus on issues hard to recover through retouching such as motion blur, missed focus, clipped detail, and incomplete product visibility. Ignore replaceable background quality.
After the user chooses option 1, add `ratings` as an ID-to-criteria object and optionally retain `product_boxes` in the same review JSON to record the metrics with the scores. Run the same scan command with `--review <review.json>` to compute and cache the decision. Within two PQS points, prefer sharpness, complete product visibility, and original detail, in that order. The record contains groups, scores, selected and excluded photos, and selection reasons.
Keep unique photos outside duplicate groups regardless of their scores.
Use `--thresholds <thresholds.json>` to override `phash`, `dhash`, `ssim`, and the ambiguous hash `margin`. The defaults (`16`, `13`, `0.58`, and `3`) were checked against two Korkmaz sets and synthetic copies of a project original. The SSIM threshold applies to coarse central windows with bounded alignment for modest shifts in framing. Lower hash limits and higher SSIM make grouping stricter. Compare test pairs on original project photos before changing the defaults.
Keep thresholds conservative and use borderline pairs for review rather than silently grouping them. If a format cannot be decoded, resolve that frame with local tools before completing the selection. Apply marketplace ordering and sequential output names after editing and quality checks.
## Background integration

Follow `$se-background-remove` and [BACKGROUND_REMOVAL.md](BACKGROUND_REMOVAL.md) for approved removal/replacement: develop with native XMP, render an opaque lossless working file, segment it with BiRefNet General, compare COD for difficult edges, review and retain the mask, then compose and export. Use `--decontaminate` for visible edge spill; compare with the original. `--post-process-mask` is optional and binarizes the mask, so do not enable it indiscriminately for thread, thin cables, transparent material or fine details. Preserve soft alpha by default. Review the cutout on both a contrasting temporary color and the intended surface at 100%.

Keep per-frame manual exclusions in a separate `mask-edits.json` tied to the developed source hash, oriented dimensions and reasons. Reuse an existing verified mask with `--reuse-mask` to avoid repeated inference. Do not mix mask operations into the duplicate-selection `selection.json`; they describe different stages and geometry. Do not apply a polygon from one frame to another. Do not delete isolated components based on size alone: they may be genuine accessories, threads or cables.

For a custom generated scene, choose one numeric convention for all layers (e.g. float RGB in [0,1] until one final conversion). Validate shape, dtype, range and finite values; sample representative wall/table regions and compare actual luminance with the approved target before reviewing the preview. Examine clipping fractions and the contact shadow separately. Normalize shadow opacity or use physically plausible transmittance/soft compression if shadows stack; do not accept a flattened black band. A final range clamp is legitimate for encoding, but is not a substitute for validating the scene. The choice of scene geometry, reflections and shadow model remains per listing until several real workflows justify a shared scene engine.

If a hand holds the item, prefer another useful frame or a legitimate detail crop that does not conceal relevant condition or accessories. Do not invent occluded product pixels. An original including the hand can remain if it uniquely documents scale, a marking or condition; discuss exclusion when needed. For new photos, recommend placing equipment on a stable surface rather than holding it when practical.


When replacing or modifying a background, review the mask and the composite together. Inspect critical boundaries at original resolution before export, especially where the edge crosses light and dark areas. Correct visible cutout seams, white or dark halos, background color spill, jagged edges, and artificial outlines. Check the corrected boundary again at full resolution.
Adjust the transition to the material and original light. Preserve fine detail, transparency, and reflections. Keep solid edges defined and use softness where the original optics or material call for it. Match lighting direction, tonal transitions, and contact shadows to the new surface so the product looks naturally photographed there. Reject composites with excessive feathering, lost details, or a pasted-on appearance.
## Photo selection and publication order
Review the entire set together and choose the strongest clear photograph of the actual item as the cover. Prioritize frames that show appearance, condition, and value. Sequence overall views, alternate angles, important features, included accessories, labels, markings, and condition details according to the product. Make sure real defects and signs of wear remain clearly documented in the selected set. Recommend excluding redundant, low-quality, or uninformative images and preserve their originals.
Save the selected JPEGs directly in the listing's existing output folder as `001.jpg`, `002.jpg`, `003.jpg`, and so on, with the cover at `001.jpg`. Keep all original filenames and bytes intact. Record the mapping from each numbered output to its original relative path and XMP sidecar in the listing's edit notes. Keep the approved settings or asset references needed to reproduce any background composite. Check the numbered sequence for gaps and review it in order before delivery.
Deliver the photo set directly in the listing's output folder, with the numbered JPEGs, matching XMP sidecars, and edit notes. Do not create ZIP files or other archives for photo delivery.
## Photo export standard

| Setting | Default |
| --- | --- |
| Aspect ratio | 1:1 |
| Target dimensions | 1200 × 1200 px |
| Format | JPEG with an embedded sRGB profile |
| Starting JPEG quality | 90 |
| Maximum file size | 1 MB per image (1,000,000 bytes) |
Use the approved preview to set the subject scale, placement, and margins for the set. Apply a square crop only if essential details fit. When the square needs more room, use an approved canvas margin or preserve the original framing as an exception. Keep the product's proportions intact. Downsize large photos and preserve the native pixel size of smaller photos inside any added margin. Allow a different aspect ratio or resolution for detail views and marketplace requirements.
Record exceptions and apply the file size limit or the marketplace's stricter limit.
Render the XMP to a lossless working file. Encode the final JPEG at quality 90. If it exceeds the limit, use ImageMagick's `jpeg:extent` to fit the limit from the same working file. Check the actual byte count, dimensions, format, color profile, and visible detail. If compression visibly damages important detail, consider a smaller export that preserves the framing and review it against the original. Record the final dimensions and encoding settings with the listing's XMP sidecars.
## Preview comparison and final verification

For an uncertain look, render 2–4 actual candidate previews using the same representative frame and approved framing. Label what changes (not the model name alone) and create one comparison board. Example from the root:

```powershell
.\se-tool.cmd python components/scripts/preview_grid.py data/previews/item/choices.png data/previews/item/light.png data/previews/item/dark.png data/previews/item/table-a.png data/previews/item/table-b.png --labels Light Dark Table-A Table-B
.\se-tool.cmd python components/scripts/verify_exports.py data/output/item
.\se-tool.cmd python components/scripts/verify_exports.py data/output/item --manifest data/output/item/export-manifest.json --source-root data/input/item
```

The grid groups existing renders; it does not invent or automatically render four styles. Save the approved choice and reuse the recipe/scene settings across selected frames, adjusting geometry, masks and illumination independently. The final verifier checks numbered JPEG continuity, decodability, dimensions, RGB mode, nonrotated EXIF, embedded ICC with an sRGB description, and the byte limit. It does not assess visual fidelity. The optional JSON manifest maps every export to its unchanged original and permits explicitly documented dimension exceptions. Example (substitute the real original SHA-256 from the initial scan):

```json
{"exports":[{"file":"001.jpg","source":"camera.jpg","source_sha256":"<64 hex digits>","size":[1200,1200]}]}
```

For a nonstandard size, record `size` and a nonempty `reason`. Save the mapping and approved background recipe with the listing. Keep all auxiliary JPEGs in subfolders or previews, not beside the numbered marketplace JPEGs.

## Start a PowerShell session

```powershell
# Open PowerShell in the SellEasy repository root.
& .\components\scripts\Use-PhotoTools.ps1
photo-xmp doctor
```

Run the setup script once per interactive PowerShell process. For independent agent shell calls prefer `se-tool.cmd <tool> ...` (aliases: `photo-xmp`, `magick`, `exiftool`, `darktable`, `uv`, `git`, `python`, `python-runtime`, `background`). It loads the verified paths and environment on every call; it does not change the global PATH. It reads verified paths from the machine-local `.selleasy/tools.json`, configures Fontconfig and enables UTF-8 for Python paths and output. If a native path is stale or missing, run `install.cmd` again. Invoke `$se-photo-edit` from a Codex session opened in this project to follow the listing workflow using the installed Photo XMP Editing and ImageMagick skills.
| Installed component | Version or revision | Location |
| --- | --- | --- |
| Photo XMP Editing | `812a674f1c8fd55c7d40c49e15a4ecfba8d269ff` | `.agents/skills/se-photo-xmp-editing` |
| ImageMagick skill | `661f6a79af554bc8dde726805b757a35b3a6224a` | `.agents/skills/se-image-manipulation-image-magick` |
| `photo-xmp` | 0.1.1 at `bbb3df1dcd5a5ad03543b5931d271ea5f155461f` with the Windows export path fix | `components/tools/photo-xmp` |
| darktable and its bundled Fontconfig | 5.6.2, Windows x64 | Discovered local or system installation |
| ImageMagick | 7.1.2-37 Q16-HDRI, native Windows x64 | Discovered local or system installation |
| ExifTool | 13.68, Oliver Betz's Windows x64 build | Discovered local or system installation |
| Python and `uv` | Python 3.14.x and `uv` 0.11.28 | Discovered local or system installation |
## Command reference for an individual frame

Keep camera files in `data/input`. Save disposable previews in `data/previews` and accepted JPEGs and XMP sidecars in `data/output`. Quote paths with spaces. Use a fresh destination name when revising an edit.
```powershell
$source = 'data/input/item/photo.jpg'  # Substitute an existing source file.
$sidecar = 'data/output/item/001.jpg.xmp'  # Map to the original in the edit notes.
$export = 'data/output/item/001.jpg'  # Use 001 when this frame is the cover.
$preview = 'data/previews/item/photo.jpg'
$render = 'data/previews/item/photo-render.tif'
$profilePath = Join-Path $env:WINDIR 'System32/spool/drivers/color/sRGB Color Space Profile.icm'
New-Item -ItemType Directory -Force 'data/output/item', 'data/previews/item' | Out-Null
$sourceHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
exiftool -ImageWidth -ImageHeight -Orientation -ICC_Profile:ProfileDescription $source
magick $source -auto-orient -resize '1200x1200>' -quality 90 $preview
# Example adjustment for a photo that is slightly underexposed.
photo-xmp edit exposure --source $source --exposure 0.10 --output $sidecar
photo-xmp validate $sidecar
photo-xmp render --source $source --xmp $sidecar --output $render --fresh-config
# Use this framing when a centered layout with a neutral margin is approved.
$framing = @('-resize', '1200x1200>', '-background', '#eeeeee', '-gravity', 'center', '-extent', '1200x1200')
magick $render -auto-orient -profile $profilePath @framing -quality 90 $export
if ((Get-Item -LiteralPath $export).Length -gt 1000000) {
    magick $render -auto-orient -profile $profilePath @framing -quality 90 -define jpeg:extent=1000000 $export
}
magick identify -format '%m %wx%h %[colorspace] %[profile:icc] quality=%Q' $export
(Get-Item -LiteralPath $export).Length -le 1000000
(Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -eq $sourceHash
```
Run one command at a time and check each result. The size and hash checks should return `True`. Compare the export with the source at listing size and at 100%. Keep the product's color, texture, proportions and visible wear representative of the item. Use capture corrections such as orientation, modest exposure or white balance, and framing. For an approved background change, follow the background integration checks. Leave scratches, dents, stains and other condition details visible.
Include the original-to-export mapping when handing off an editable version.
## Reinstall or update
1. When restoring/updating the upstream skills, retain their licenses and helper files, place them in the existing namespaced directories and retain the SellEasy names, handoffs and references. Run the skill audit after updating. [Photo XMP Editing source](https://github.com/f1shh/my-skills/tree/812a674f1c8fd55c7d40c49e15a4ecfba8d269ff) · [ImageMagick skill source](https://github.com/github/awesome-copilot/tree/661f6a79af554bc8dde726805b757a35b3a6224a/skills/image-manipulation-image-magick)
2. Run `install.cmd` in the project root. Existing compatible native tools are reused. WinGet installs missing system tools with the versions specified in `dependencies/tools.json`; missing uv is installed through pip, then uv builds the isolated Python environment using the pinned Git revision of photo-xmp, the Windows patch, and the runtime and build locks. No manual archive extraction is necessary.
3. To repair an existing unpatched installation, use `install.cmd -Repair`. See [README.md](README.md) for path overrides and version conflicts.
4. Run `doctor.cmd` and confirm the synthetic edit, validation, lossless render, and JPEG checks pass before using the installation on a listing. Use `se-tool.cmd` for independent shell calls or initialize `Use-PhotoTools.ps1` once in an interactive session.
## Verification and limits
- Earlier project verification demonstrated ImageMagick conversion of a 320 × 240 JPEG to a 120 × 90 PNG preview and a Chinese caption using the existing Microsoft YaHei font. To annotate with a font file, use `fc-match -f '%{file}' 'sans-serif:lang=zh-cn'` and pass the forward-slash path to `magick -font`.
- Earlier project tests authored and validated an exposure sidecar, rendered JPEGs and checked original SHA-256 hashes, including paths in Cyrillic directories. The WinGet installation must pass its own local smoke tests; these previous results do not prove a new installation is functional.
- The pinned `photo-xmp` lists darktable 5.2.1 and 5.6.1 as upstream-tested versions, so its doctor flags 5.6.2 as untested. The Windows patch passes forward slashes to darktable's export path parser, which treats backslashes as escapes. Both upstream skill directories retain their helper/reference files and licenses, with SellEasy namespace and integration notes.
- Earlier ExifTool verification in ordinary Windows PowerShell succeeded while a managed sandbox blocked its launcher with a Windows DLL relocation error. Use regular PowerShell for ExifTool metadata reads when that happens. In the sandbox, `magick identify -format '%wx%h %[orientation] %[profiles]'` can check basic image properties.
- Standard edits, exports and previews run locally. First-time installation and uncached `uv` helpers may need an internet connection to fetch packages. For an already cached helper, `uv --offline run --script <helper.py>` uses local dependencies. Native prompted AI masks and external G’MIC remain outside this setup; raster BiRefNet segmentation is separate.
