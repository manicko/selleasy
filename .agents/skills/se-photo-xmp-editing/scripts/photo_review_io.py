"""Shared color-managed input and semantic-region validation for review tools."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageCms, ImageOps


SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_review_image(path: Path, max_edge: int = 0) -> tuple[Image.Image, dict]:
    """Normalize EXIF orientation and convert embedded ICC color to sRGB."""
    with Image.open(path) as source:
        icc = source.info.get("icc_profile")
        metadata = {
            "path": str(path.resolve()),
            "sha256": sha256(path),
            "input_size": list(source.size),
            "exif_orientation": source.getexif().get(274, 1),
            "icc_sha256": hashlib.sha256(icc).hexdigest() if icc else None,
        }
        oriented = ImageOps.exif_transpose(source)
        if icc:
            profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            metadata["input_profile"] = ImageCms.getProfileDescription(profile).strip()
            image = ImageCms.profileToProfile(oriented, profile, SRGB, outputMode="RGB")
        else:
            metadata["input_profile"] = "untagged; assumed sRGB"
            image = oriented.convert("RGB")
    metadata["oriented_size"] = list(image.size)
    if max_edge:
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    metadata["analysis_size"] = list(image.size)
    metadata["analysis_space"] = "sRGB"
    return image, metadata


def load_regions(path: Path | None) -> dict:
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Regions JSON must be an object")
    for name, spec in data.items():
        if not isinstance(spec, dict) or spec.get("kind") not in {"rects", "ellipses"}:
            raise ValueError(f"Region {name!r} must contain kind=rects|ellipses")
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError(f"Region {name!r} has no items")
        for item in items:
            if len(item) != 4 or any(not 0 <= float(v) <= 1 for v in item):
                raise ValueError(f"Region {name!r} has invalid normalized coordinates")
            if spec["kind"] == "rects" and not (item[0] < item[2] and item[1] < item[3]):
                raise ValueError(f"Region {name!r} rectangle must satisfy x0<x1 and y0<y1")
            if spec["kind"] == "ellipses" and not (item[2] > 0 and item[3] > 0):
                raise ValueError(f"Region {name!r} ellipse radii must be positive")
    return data


def regions_sha256(regions: dict) -> str:
    return hashlib.sha256(
        json.dumps(regions, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
