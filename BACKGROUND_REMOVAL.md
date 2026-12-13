# Local background removal with BiRefNet

## Setup and diagnostics

Run `install.cmd` and `doctor.cmd` from the project root. The installer uses the existing verified Python 3.14 and uv executable by absolute path. It creates `.selleasy/rembg`, installs the requirements in `dependencies/background.txt` (CPU only) and downloads/caches General and COD weights through rembg into `.selleasy/rembg-models`. No changes are made to the photo-xmp environment. There is no global PATH change and no image is sent to a service. Initial setup needs network access and substantial free space (allow several GB for dependencies and both model files). Inference runs locally after setup; no CUDA installation is required.

The pinned package versions are rembg 2.0.91 and ONNX Runtime 1.32.0; the two allowed ONNX artifacts are BiRefNet General epoch 244 (MD5 `7a35a0141cbbc80de11d9c9a28f52697`) and COD epoch 125 (MD5 `f6d0d21ca89d287f17e7afe9f5fd3b45`), matching the pinned rembg source. The upstream MD5 is an integrity/version check, not a signature. Transitive packages are resolved by uv from compatible wheels, not a fully locked graph. The package metadata allows Python 3.14, and ONNX Runtime publishes a Windows x64 CPython 3.14 wheel. The installer checks the package versions, import, provider, dependency consistency and both upstream model checksums. The doctor runs both real models on a generated fixture and verifies dimensions, PNG alpha/mask equality, profile and source integrity. It retains diagnostic files in the printed temporary directory. A synthetic smoke test verifies runtime/output structure, not segmentation accuracy on a particular product. Synthetic mask IoU at threshold 128 is reported as a diagnostic, with a warning for low IoU or constant alpha; synthetic shapes are not an acceptance benchmark for photos. A constant mask on an actual input is rejected.

Use `install.cmd -SkipBackgroundRemoval` and `doctor.cmd -SkipBackgroundRemoval` only if you explicitly need a partial installation/check without model downloads. Normal invocation includes background removal. If the ONNX import fails with a Windows DLL error, inspect the reported exception and verify the x64 Microsoft Visual C++ Redistributable is installed; do not disable security software. If a cached model checksum fails, move that single named model aside and rerun the installer. Existing verified tools and the core environment remain intact when background setup fails.

## Commands

Use an opaque, developed RGB image, preferably a full-resolution sRGB TIFF or PNG rendered by photo-xmp. A simple standalone cutout can start from an original RGB JPEG. Outputs are full-size oriented 8-bit PNG files. Embedded input ICC profiles are converted to sRGB; unprofiled RGB is assumed sRGB. For each result, a grayscale alpha mask and JSON record are saved next to it unless a different mask path is supplied. Choose new output paths; existing files and `data/input` cannot be overwritten.

```powershell
.\remove-background.cmd remove "data/previews/item/developed.tif" "data/previews/item/general.png"
.\remove-background.cmd remove "data/previews/item/developed.tif" "data/previews/item/cod.png" --model birefnet-cod
.\remove-background.cmd remove "data/previews/item/developed.tif" "data/previews/item/white.png" --background "#FFFFFF"
.\remove-background.cmd remove "data/previews/item/developed.tif" "data/previews/item/refined.png" --model birefnet-general --alpha-matting
```

The default produces an RGBA cutout with unchanged developed RGB samples and a soft alpha mask. Matting is optional and estimates foreground color at the edges; inspect it against the default. A `--background` color yields an opaque RGB composite while keeping the alpha mask separately. To use a supplied image background or preserve a separately approved contact shadow, composite the cutout with ImageMagick; the tool does not invent a shadow or automatically recreate an obscured object. Final listing JPEG encoding is still governed by the existing photo export standard. For transparency-only delivery retain PNG.

## Mask cleanup and repeatable exclusions

Try `--decontaminate` when fine edges carry old background color. Use `--post-process-mask` (the upstream `-ppm` equivalent) only as a reviewed variant: it produces binary alpha and can erase fine detail. They are not mandatory defaults. `--alpha-matting` is an alternative edge estimation method, not something to stack with `--decontaminate`. Example:

```powershell
.\remove-background.cmd remove developed.png first.png --decontaminate
.\remove-background.cmd remove developed.png cleaned.png --reuse-mask first.mask.png --edits mask-edits.json --decontaminate
```

A saved default-named `.mask.png` requires its sibling `.background.json`. Reuse checks original developed image SHA-256, oriented size, saved mask hash and model checksum before using the mask without neural inference. For a different geometry or development hash, create a new mask. Use new output paths for every revision. A custom `--mask` name should not be used for reuse unless it follows the default naming convention and has the matching record.

Example `mask-edits.json` (replace the size, hash and vertices with those of the actual developed frame):

```json
{
  "schema": 1,
  "source_sha256": "<64 hex digits>",
  "size": [1600, 1200],
  "exclusions": [
    {"polygon": [[0.10, 0.15], [0.20, 0.15], [0.20, 0.25], [0.10, 0.25]], "reason": "Unrelated background fragment, verified against original"}
  ]
}
```

Coordinates are normalized x/y in [0,1] on the oriented developed image; exclusions zero alpha inside the polygon. This is manual editing, not auto-removal of genuine cords, wear or accessories. Save a separate recipe per frame. The JSON provenance includes the recipe, its hash, previous mask hash, alpha range, bounding box, and soft coverage. Review every correction at full resolution. A source XMP remains the actual darktable recipe; raster mask/compositing provenance belongs in JSON, not in an XMP that claims to reproduce a composite.

## Workflow and acceptance

1. Review the originals and perform duplicate detection/selection before editing. The original background remains the default. Obtain an explicit background choice and approve a representative preview before applying the style to all selected photos.
2. Develop the original with editable XMP and render losslessly. Resolve crop/orientation before creating an alpha mask. Use General first; compare COD on difficult low-contrast boundaries, never assume COD always wins. A mask is image-specific; regenerate after changes to geometry.
3. Inspect the mask, original and composite at listing size and full resolution. Preserve shape, markings, damage, transparent/reflective parts and included accessories. Correct visible halos, edge spill, holes and implausible contact shadows. If the result cannot be made credible, preserve the original background or request manual refinement.
4. Store masks, composites and provenance in a preview or working subfolder, outside numbered marketplace finals. Connect the record to the original and the XMP in edit notes. The JSON includes source hash, model and checksum, dimensions, mask/output hashes, provider and requested matting/background. Final framing and export remain ImageMagick operations. The raster mask is not a native darktable XMP mask.
5. Identification and pricing depend on originals and confirmed facts, not the cutout. A labeled cutout is only an auxiliary comparison aid. Description writing must not trigger background replacement.

## Skill namespace

The shared agent skills use the `se-` prefix in both directory names and YAML names. Invoke `$se-background-remove` in Codex or request the `se-background-remove` skill in OpenCode. The other workflows keep their existing responsibilities. The source update includes actual directory renames and updated local references and handoffs. Apply the Git patch to an existing checkout, or extract the full archive into a new directory. A simple overlay cannot remove old directories. Upstream URLs, license files and all skill helper/reference files are retained. Commit the actual directory renames and all modified references. The doctor checks namespace and explicit cross-skill references without rewriting the source.

## Upstream references

- rembg 2.0.91: https://pypi.org/project/rembg/2.0.91/
- ONNX Runtime 1.32.0: https://pypi.org/project/onnxruntime/1.32.0/
- BiRefNet: https://github.com/ZhengPeng7/BiRefNet

The BiRefNet upstream General and COD weight pages are MIT-labeled (see https://huggingface.co/ZhengPeng7/BiRefNet and https://huggingface.co/ZhengPeng7/BiRefNet-COD). Verify weight/data terms for your intended use. The agent used `bria-rmbg`; do not make it the default for commercial listings without confirming the applicable BRIA license. In pinned rembg 2.0.91, this alias points to RMBG 2.0 (commercial agreement required: https://huggingface.co/briaai/RMBG-2.0). No cloud backend is enabled by this implementation.
