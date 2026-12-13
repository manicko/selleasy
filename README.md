# SellEasy

SellEasy is a Windows x64 project for preparing product photographs and classified listings. Image processing and deployment run locally. Codex and OpenCode share the project instructions and skills. Listing research and agent work use the tools available in your signed-in client.

## Install from a private GitHub repository

With Git for Windows installed, clone the private repository using your normal GitHub authentication. Run these commands from the cloned folder in Command Prompt:

```bat
install.cmd
doctor.cmd
```

The installer uses Windows PowerShell. It reuses compatible installed Python, uv, and darktable when available. It downloads the pinned uv release if needed, installs Python 3.14 when missing, and restores ImageMagick, ExifTool, darktable, and the patched `photo-xmp` environment. It uses a checksum-verified standalone 7-Zip executable for the ImageMagick archive. Installation needs access to the release hosts and PyPI for uncached dependencies. Downloads, caches, tool binaries, and the virtual environment stay outside Git. The installer creates empty data folders on a fresh checkout. It preserves any existing files in them.

If the compatible darktable installation is not detected, pass its root with `install.cmd -DarktableDirectory "path to darktable"`. A missing darktable installation uses the official current-user installer. Inspect an incompatible registered installation before changing it. `install.cmd -DownloadDirectory "path to verified archives"` reuses a complete or partial cache of pinned downloads. See [the versioned tool manifest](dependencies/tools.json) and the [Python runtime](dependencies/runtime.txt) and [build locks](dependencies/build.txt).

`doctor.cmd` checks the pinned tools, locked Python packages, required workflows and skills, and local smoke tests using disposable synthetic images. It also checks for installed client executables by discovery. Model availability and sign-in depend on the chosen client and provider.

## Use Codex or OpenCode

- **Codex.** Open the repository as a trusted project in your [Codex client](https://learn.chatgpt.com/docs/cli). The project configuration supplies the model defaults and specialist roles. Invoke a workflow with `$photo-edit`, `$product-identify`, `$listing-write`, `$price-research`, or `$listing-prepare`.
- **OpenCode.** Open the repository in [OpenCode](https://opencode.ai/docs/) and connect [OpenCode Go](https://opencode.ai/docs/console/go/) with `/connect`. The project defaults to DeepSeek V4.1 Flash, with Qwen3.8 Flash for unresolved visual cases and GLM-5.3 for engineering blockers. If DeepSeek is absent from the model picker, check whether Global is enabled under Regions in the OpenCode Console. Ask for `@photo-edit` or the `photo-edit` skill and provide the listing folder.

Install and authenticate your preferred agent client separately. Installation, updates, and smoke tests work with neither client running. Local CLI photo work uses `components/scripts/Use-PhotoTools.ps1` to load the tool paths in the current PowerShell process. Store originals in `data/input/<listing>`. See [photo editing](PHOTO_EDITING.md) and [listing preparation](LISTING_PREPARATION.md).

## Update and roll back

Run `git pull --ff-only` from the default branch. Run `install.cmd` again when the dependency lock, installer, or photo-xmp patch changes, then run `doctor.cmd`. Repeated installation reuses the already provisioned tools and a matching Python install stamp.

Each approved release uses a Git tag such as `v1.2.0`. To roll back, use a separate checkout or worktree at the previous tag and run that version's installer and doctor. Open it separately in the client. Listing originals and outputs stay in your current worktree. If distributing a downloadable package, attach it manually to the matching private GitHub Release. Publication requires an authorized GitHub repository and access.

## Troubleshooting

- If a previous run reported `LZMA codec is unsupported`, update with `git pull --ff-only` and rerun `install.cmd`. It reuses the downloaded archive after verifying its checksum and extracts it with the standalone 7-Zip tool.
- If a previous run stalls in `Expand-Archive` on ExifTool, stop that run, update with `git pull --ff-only`, and rerun `install.cmd`. The updated installer extracts the verified ZIP directly and reports elapsed time. Completed downloads remain available for reuse.
- A download hash mismatch means the archive differs from the lock. Inspect or replace the cached file with the exact official artifact before retrying.
- For an outdated or incomplete native tool folder, move the affected directory under `components/tools` to a backup outside the project and rerun the installer. Existing tools from older deployments can require this migration. Back up `components/tools/photo-xmp` and reinstall if the venv is broken.
- In a managed shell, ExifTool's Windows launcher may be blocked. Run the full doctor in ordinary PowerShell on the destination. `doctor.cmd -SkipExifTool` verifies the remaining checks and explicitly reports the skipped one. If Defender intervenes, stop the affected installation and inspect the named file and detection in Protection History.
- If the sRGB profile or `fc-match` check fails, verify the standard Windows sRGB ICC profile and installed fonts. Optional local darktable AI masking requires a separate compatible runtime and model. See [darktable AI settings](https://docs.darktable.org/usermanual/5.6/en/preferences-settings/ai/).
