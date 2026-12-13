# Toolchain setup and recovery

Read this when `photo-xmp doctor` reports a missing workflow tool, a helper fails
with `command not found`, ImageMagick cannot resolve a font, or a new machine is
being prepared. Keep core and optional capabilities distinct so one absent
utility does not disable unrelated editing work.

## Capability map

| Capability | Dependency | If unavailable |
| --- | --- | --- |
| XMP authoring | Python 3.10+, `photo-xmp` | Install the CLI; there is no equivalent editable-XMP path in this skill. |
| Runtime defaults and final rendering | darktable, `darktable-cli` | Install darktable and rerun `photo-xmp doctor`; structural-only XMP checks are not final validation. |
| Prompted subject masks | darktable 5.6+, AI runtime/model, `libdarktable`, GLib, compatible C toolchain | Verify native runtime and actual inference; use reviewed drawn/parametric masks if the helper cannot compile and load. |
| Isolated helper dependencies | `uv` | Install `uv`; avoid polluting the project interpreter with ad hoc global packages. |
| Metadata and source provenance | ExifTool | Install it. Pillow is an acceptable temporary fallback only for fields it demonstrably reads; it is not a full metadata replacement. |
| Contact sheets and auxiliary inspection | ImageMagick | Install it, or use an existing Pillow-based helper when it produces the same artifact. |
| Portable font lookup | Fontconfig plus a Unicode/CJK font | Resolve an explicit font file or install Fontconfig and an open Unicode font. |
| Extra external effects | G'MIC | Optional; omit unless the diagnosed operation actually needs it. |

The Python helpers in this skill use PEP 723 declarations. Run them with
`uv run`; do not manually install Pillow, NumPy, or Matplotlib globally merely
because a helper imports them.

## Diagnose once, repair once, verify

```bash
photo-xmp doctor
photo-xmp doctor --help
photo-xmp capabilities
command -v photo-xmp darktable-cli uv exiftool magick fc-match
magick -list font | head
```

Use the machine-readable doctor output rather than inferring availability from
one failed downstream command. After installing or configuring a dependency,
rerun the relevant check and a minimal real operation. If installation is not
authorized or a trusted package source is unavailable, switch to the documented
fallback or state one concrete blocker; do not keep retrying.
Recent reports separate `core_status`, `render_status`, `native_ai_status` and
`workflow_tools_status`; older installations expose fewer fields. Discover
flags from installed help. For AI masking use `--require-native-ai` when
available, otherwise verify an actual inference. Optional gaps may leave core
editing usable. `--strict`, where present, requires both tested rendering and AI.

## Common installation commands

On macOS with Homebrew:

```bash
brew install exiftool imagemagick fontconfig uv
brew install --cask darktable font-noto-sans-cjk-sc
```

Install G'MIC only when selected by the workflow:

```bash
brew install gmic
```

On Debian or Ubuntu, package names vary slightly by release; a typical baseline
is:

```bash
sudo apt-get update
sudo apt-get install darktable libimage-exiftool-perl imagemagick fontconfig fonts-noto-cjk
```

Distribution repositories on older stable systems can provide a darktable that
still renders but predates the 5.6 prompted-mask API. Check the installed version
and AI build rather than treating package installation as capability proof. For
an AppImage/private runtime, `photo-xmp` derives multiarch library directories
and passes them only to its helper through `LD_LIBRARY_PATH`; do not copy bundled
libraries into `/usr/lib` or install each reported transitive library globally.
If the AppImage itself reports unavailable `GLIBC_*` or `GLIBCXX_*` symbols, use
a supported newer OS, a package built for that host, or a supported source build;
do not replace system glibc in place.

On Windows, the official darktable installer keeps executables and runtime DLLs
under its `bin` directory and may expose `darktable-cli.exe` through App Paths
without adding it to shell `PATH`. The CLI resolves that layout and gives the
private DLL path only to the helper process. Native masking still needs a
compatible MinGW/MSYS2 compiler/link environment; the CLI discovers common
UCRT64/CLANG64/MINGW64 toolchain locations, but require the loader-tested doctor
result rather than assuming `libdarktable.dll` alone is sufficient. Missing
transitive DLLs may appear as a process-start error on Windows rather than a
normal helper exit; the strict doctor treats either form as unavailable.

Install `photo-xmp` globally through `uv`, which keeps it isolated while making
the command available on `PATH`:

```bash
uv tool install git+https://github.com/f1shh/photo-xmp.git
```

## ImageMagick font failures

`fc-match` succeeding while `magick -list font` is empty means the system has
fonts but ImageMagick has no named-font map. Do not keep trying arbitrary family
names. Resolve and pass the font file directly:

```bash
font_file=$(fc-match -f '%{file}' 'Noto Sans CJK SC')
magick -size 800x160 xc:white -font "$font_file" -pointsize 48 \
  -gravity center -annotate +0+0 '中文 Photo XMP' font-smoke.png
identify font-smoke.png
```

For repeated name-based use, create a user-level ImageMagick `type.xml` under
`~/.config/ImageMagick/` that maps a stable alias to the resolved absolute font
file. Do not edit package-manager-owned ImageMagick configuration. Refresh
Fontconfig with `fc-cache -f` after adding fonts, then verify a real annotation.
Prefer an open, broadly available family such as Noto Sans CJK for portable
review boards.

## Small command traps

- G'MIC reports its version with `gmic version`; `gmic --version` can be parsed
  as an input filename and produce a misleading error.
- A successful `photo-xmp validate` is structural evidence. Final acceptance
  still needs a clean `photo-xmp render --fresh-config`.
- ImageMagick from some package builds omits RAW delegates. Use darktable for RAW
  development rather than treating ImageMagick RAW support as a requirement.
