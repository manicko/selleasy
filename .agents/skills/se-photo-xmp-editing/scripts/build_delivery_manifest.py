#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Build a one-source, one-final-look manifest and reject ambiguous delivery."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

try:
    from PIL import Image, ImageCms, ImageOps
except ImportError as exc:  # pragma: no cover - local dependency
    raise SystemExit("Missing script dependencies; run this script with `uv run`.") from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--asset", action="append", required=True, metavar="FIELDS",
        help=(
            "comma-separated key=value fields; role and path are required; "
            "name, xmp, description, and alias_of are optional"
        ),
    )
    parser.add_argument(
        "--baseline-mode", required=True,
        choices=("implicit-defaults", "inherited-current-image"),
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--note", action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_asset(value: str) -> dict[str, str]:
    item: dict[str, str] = {}
    for field in value.split(","):
        if "=" not in field:
            raise ValueError(f"Asset field must be key=value: {field!r}")
        key, raw = field.split("=", 1)
        key, raw = key.strip(), raw.strip()
        if key not in {"name", "role", "path", "xmp", "description", "alias_of"}:
            raise ValueError(f"Unknown asset field: {key}")
        if key in item:
            raise ValueError(f"Duplicate asset field: {key}")
        item[key] = raw
    for required in ("role", "path"):
        if not item.get(required):
            raise ValueError(f"Asset is missing {required}: {value}")
    return item


def color_profile(image: Image.Image) -> str:
    profile_bytes = image.info.get("icc_profile")
    if not profile_bytes:
        return f"untagged {image.mode}"
    try:
        profile = ImageCms.ImageCmsProfile(io.BytesIO(profile_bytes))
        return ImageCms.getProfileName(profile).strip() or "embedded ICC"
    except Exception:  # malformed metadata should still be reported, not trusted
        return f"embedded ICC ({len(profile_bytes)} bytes)"


def inspect_image(path: Path) -> dict:
    with Image.open(path) as opened:
        fmt = opened.format or path.suffix.lstrip(".").upper()
        profile = color_profile(opened)
        rendered = ImageOps.exif_transpose(opened).convert("RGB")
        pixel_digest = hashlib.sha256()
        pixel_digest.update(f"{rendered.width}x{rendered.height}:RGB\0".encode())
        pixel_digest.update(rendered.tobytes())
        return {
            "format": fmt,
            "width": rendered.width,
            "height": rendered.height,
            "color_profile": profile,
            "decoded_pixel_sha256": pixel_digest.hexdigest(),
        }


def path_record(path: Path) -> dict:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    return {"path": str(resolved), "sha256": sha256(resolved)}


def write_markdown(manifest: dict, path: Path) -> None:
    lines = [
        "# Photo delivery manifest", "",
        f"- Baseline mode: `{manifest['baseline_mode']}`",
    ]
    if manifest.get("source"):
        lines.append(f"- Source: `{manifest['source']['path']}`")
    for note in manifest["notes"]:
        lines.append(f"- Note: {note}")
    lines += [
        "",
        "| Name | Role | Dimensions | Color profile | JPEG/image SHA-256 | Pixel duplicate | XMP |",
        "|---|---|---:|---|---|---|---|",
    ]
    for asset in manifest["assets"]:
        duplicate = asset.get("duplicate_of") or ""
        xmp = asset.get("xmp", {}).get("path", "")
        lines.append(
            f"| {asset['name']} | {asset['role']} | "
            f"{asset['width']}×{asset['height']} | {asset['color_profile']} | "
            f"`{asset['sha256']}` | {duplicate} | `{xmp}` |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    assets = []
    names = set()
    for raw in args.asset:
        parsed = parse_asset(raw)
        path = Path(parsed.pop("path")).expanduser().resolve()
        name = parsed.pop("name", path.stem)
        if not name or name in names:
            raise ValueError(f"Asset name is empty or duplicated: {name!r}")
        names.add(name)
        record = {
            "name": name,
            **parsed,
            **path_record(path),
            **inspect_image(path),
        }
        if record.get("xmp"):
            record["xmp"] = path_record(Path(record["xmp"]))
        assets.append(record)

    finals = [asset for asset in assets if asset["role"] == "final"]
    if len(finals) != 1:
        raise ValueError(
            f"delivery must contain exactly one role=final asset; found {len(finals)}"
        )

    by_name = {asset["name"]: asset for asset in assets}
    pixel_groups: dict[str, list[dict]] = {}
    for asset in assets:
        pixel_groups.setdefault(asset["decoded_pixel_sha256"], []).append(asset)

    for group in pixel_groups.values():
        if len(group) == 1:
            asset = group[0]
            if asset.get("alias_of"):
                raise ValueError(
                    f"{asset['name']} declares alias_of={asset['alias_of']}, "
                    "but no delivered asset has identical decoded pixels"
                )
            continue
        canonical = [asset for asset in group if not asset.get("alias_of")]
        if len(canonical) != 1:
            names_text = ", ".join(asset["name"] for asset in group)
            raise ValueError(
                "identical decoded pixels require one canonical asset and explicit "
                f"alias_of declarations for the rest: {names_text}"
            )
        canonical_name = canonical[0]["name"]
        for asset in group:
            declared_alias = asset.get("alias_of")
            if not declared_alias:
                continue
            if declared_alias not in by_name:
                raise ValueError(
                    f"{asset['name']} declares unknown alias_of={declared_alias}"
                )
            target = by_name[declared_alias]
            if target["decoded_pixel_sha256"] != asset["decoded_pixel_sha256"]:
                raise ValueError(
                    f"{asset['name']} declares alias_of={declared_alias}, but decoded pixels differ"
                )
            if declared_alias != canonical_name:
                raise ValueError(
                    f"{asset['name']} must declare alias_of={canonical_name} for its "
                    "identical-pixel delivery group"
                )
            asset["duplicate_of"] = canonical_name

    manifest = {
        "schema_version": 1,
        "baseline_mode": args.baseline_mode,
        "source": path_record(args.source),
        "notes": args.note,
        "assets": assets,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    markdown = args.output.with_suffix(".md")
    write_markdown(manifest, markdown)
    print(args.output.resolve())
    print(markdown.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
