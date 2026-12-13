# SellEasy

SellEasy is a Windows x64 project for preparing product photographs and classified listings. Image processing and deployment run locally. Codex and OpenCode share the project instructions and skills. Listing research and agent work use the tools available in your signed-in client.

## Install or migrate an existing checkout

Use Windows 10/11 x64 with WinGet (Microsoft App Installer) and Git for Windows. Clone the repository using your normal GitHub authentication. From the project root in PowerShell:

```powershell
.\install.cmd
.\doctor.cmd
```

The installer checks existing executable versions before installing anything. For every required native tool it honors an explicit path, then searches existing project-local tools, saved paths, an optional custom search root, PATH, registry registrations (including DisplayIcon and UninstallString), system and per-user application folders, WinGet, Scoop, Chocolatey and Start menu shortcut targets. It refreshes the current process PATH after installations. WinGet installs missing or incompatible native tools except uv, which is bootstrapped using Python and pip when necessary. Verified absolute paths are saved in `.selleasy/tools.json` (local to this machine). The machine/user PATH is not edited by SellEasy; third-party installers may update it. ImageMagick uses the native x64 Q16-HDRI Inno installer, not the MSIX package.

| Tool | WinGet ID | Required version |
| --- | --- | --- |
| Git | `Git.Git` | Existing working Git, otherwise catalog version |
| uv | pip (isolated bootstrap environment if missing) | 0.11.28 |
| Python | `Python.Python.3.14` | 3.14.x; install 3.14.0 if missing |
| darktable | `darktable.darktable` | 5.6.2 |
| ImageMagick | `ImageMagick.ImageMagick` | 7.1.2-37 Q16-HDRI (WinGet 7.1.2.37) |
| ExifTool | `OliverBetz.ExifTool` | 13.68 |

See the [versioned manifest](dependencies/tools.json). The installer does not silently substitute a different version if a pinned package is unavailable. Some package installations, notably native ImageMagick, may require UAC approval. Run as the normal user and let WinGet elevate individual installers when needed. Update Microsoft App Installer if the catalog or command is unsupported.

The Python environment remains at `components/tools/photo-xmp` for compatibility with the workflows and skills. `uv` installs the locked [runtime](dependencies/runtime.txt) and [build](dependencies/build.txt) dependencies from PyPI, and builds `photo-xmp` from its pinned Git revision. A separate Git checkout receives the Windows output-path patch; the actual imported renderer and package versions must pass verification before the install stamp is written. An older unpatched environment is repaired even if its old stamp matches. No manually downloaded archives, 7-Zip, or new upstream fork are required.

Migration does not remove existing portable tools, caches, data, or photos. Compatible old native tool directories in `components/tools`, managed Python in `.selleasy/python`, and uv in `.selleasy/uv-bootstrap` are selected automatically before system locations. The resolver verifies the actual CLI and version; a GUI executable or registry entry alone is not sufficient. An incompatible old Python environment is moved aside before recreation; if recreation fails it is restored. Old folders can be reviewed and cleaned manually only after the new doctor succeeds. The existing `.selleasy` and `components/tools` exclusions in `.gitignore` already cover generated state. Do not commit machine-specific paths or installed programs.

To provide a verified tool from a custom installation path:

```powershell
.\install.cmd -DarktableDirectory 'D:\Apps\darktable' -ExifToolPath 'D:\Apps\ExifTool\ExifTool.exe'
```

Other overrides: `-ImageMagickPath`, `-PythonPath`, `-UvPath`, `-GitPath`. An explicit override has priority over automatic discovery. For several unregistered portable applications in one folder, use `-ToolSearchRoot 'D:\Apps'` (bounded search, up to four directory levels). For discovery diagnostics, use `install.cmd -Verbose`. The resolver does not search arbitrary locations across all drives. The selected paths are saved after successful installation. To explicitly reinstall the project Python package from the pinned source, use `.\install.cmd -Repair`. The previous `-DownloadDirectory` option is obsolete and ignored with a warning.

## Use Codex or OpenCode

Install and authenticate your preferred agent client separately. Both are optional for installation and smoke tests.

- Codex: open the repository as a trusted project in your [Codex client](https://learn.chatgpt.com). Invoke `$se-photo-edit`, `$se-product-identify`, `$se-listing-write`, `$se-price-research`, `$se-listing-prepare`, or `$se-background-remove`.
- OpenCode: open the repository in [OpenCode](https://opencode.ai) and connect [OpenCode Go](https://opencode.ai/go) with `/connect`. The project defaults to DeepSeek V4.1 Flash, with Qwen3.8 Flash for unresolved visual cases and GLM-5.3 for engineering blockers. If DeepSeek is absent from the model picker, check whether Global is enabled under Regions in the OpenCode Console. Ask for `@se-photo-edit` or the `se-photo-edit` skill and provide the listing folder.

The doctor searches for clients beyond PATH, including WinGet, npm and common install directories, registry and Start menu evidence. It does not confuse installation evidence with authentication or a verified working CLI. Supply `-OpenCodePath` or `-CodexPath` to help discovery of a custom installation. Client absence is not an installation failure.

For interactive PowerShell sessions, initialize the environment once. For agents whose shell calls start fresh processes, use `se-tool.cmd` instead: every invocation restores the verified tool paths and environment without modifying global PATH.

```powershell
& .\components\scripts\Use-PhotoTools.ps1
photo-xmp doctor
# Independent shell invocations:
.\se-tool.cmd photo-xmp doctor
.\se-tool.cmd magick -version
.\se-tool.cmd exiftool -ver
```

Store originals in `data/input/<listing>` or explicitly select the loose files directly under `data/input` as one listing (never mix them with nested listings). See [photo editing](PHOTO_EDITING.md) and [listing preparation](LISTING_PREPARATION.md). All eight skills have the `se-` prefix in directories, YAML names and invocation references. Restart your agent client after the source update. Skill renames are part of the source tree, not installation-time edits; apply the Git update rather than overlaying new skill folders onto old ones.

## Background removal

Normal setup includes local CPU BiRefNet General and COD in an isolated `.selleasy/rembg` environment. Models are downloaded once, verified, and cached under `.selleasy/rembg-models`. See [background removal](BACKGROUND_REMOVAL.md) for the pinned packages, commands, reproducible mask exclusions and model licensing. To deliberately skip this component, run `install.cmd -SkipBackgroundRemoval` and `doctor.cmd -SkipBackgroundRemoval`; this is partial verification. Existing native tools, photo-xmp environment and data are retained. The background requirement manifest is separate from the native lock so adding background support does not invalidate the photo-xmp install stamp.

## Update and roll back

Run `git pull --ff-only` from the default branch, then `install.cmd` and `doctor.cmd` after dependency changes. Repeat installation reuses compatible installed executables and a verified Python install stamp. To roll back source changes, use a separate checkout at the previous tag; system-installed tools are shared between checkouts and are not automatically downgraded by Git. Keep listing originals and outputs in the current worktree.

## Troubleshooting

- Missing WinGet: install/update Microsoft App Installer using the official Microsoft Store or WinGet release. If a pinned version cannot be resolved, run `winget show --id <package-id> --exact --versions` and inspect the output. Do not bypass installer hash checks.
- Tool installed but not discovered: pass its explicit path to `install.cmd`. The resolver checks versions, not just filenames. WinGet exit 0x8A15002B means no applicable update, not proof that the required executable works. For darktable the required executable is `darktable-cli.exe`, not merely `darktable.exe`. If the catalog refuses installation because a newer version is already present, review the conflict rather than forcing an uninstall or downgrade.
- Missing Windows output-path patch: run `install.cmd -Repair`. The `photo-xmp` Git checkout is retained on build failures for inspection.
- Lossless render failure: `doctor.cmd` reports the location of synthetic test files and `darktable-render.log`. A zero darktable exit alone does not count as a successful render. The doctor verifies TIFF output, JPEG dimensions, color profile, compression limit, metadata and original hash, as well as local duplicate/selection tests and workflow files.
- darktable 5.6.2 is not on the pinned upstream photo-xmp render-tested list (5.2.1, 5.6.1). The local smoke render remains required. Do not suppress a real conversion or export failure.
- In a managed shell, ExifTool may be blocked. Use ordinary PowerShell on the destination. `doctor.cmd -SkipExifTool` reports partial verification explicitly. If Defender intervenes, inspect its detection in Protection History; do not disable protection.
- If sRGB or Fontconfig checks fail, verify the standard Windows sRGB ICC profile and installed fonts. Native darktable AI masking is separate from the installed raster segmentation workflow.
