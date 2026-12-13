#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Build a full-frame and semantic-region candidate review board with Pillow.

The board is a visual acceptance aid. It uses normalized regions shared with
``analyze_photo.py`` and never modifies its input images.
"""

from __future__ import annotations

import argparse
import json
import re
import random
import shutil
import subprocess
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError as exc:  # pragma: no cover - local dependency
    raise SystemExit("Missing script dependencies; run this script with `uv run`.") from exc


from photo_review_io import load_review_image, load_regions, SRGB


BACKGROUND = (24, 26, 31)
PANEL = (38, 41, 48)
TEXT = (242, 244, 248)
MUTED = (170, 176, 188)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--candidate", action="append", required=True, metavar="NAME=PATH",
        help="candidate image; repeat in the desired column order",
    )
    parser.add_argument("--anonymous-seed", type=int,
                        help="Shuffle columns reproducibly, label A/B/..., and save a separate key.")
    parser.add_argument("--regions", type=Path, required=True)
    parser.add_argument("--candidate-regions", action="append", default=[], metavar="NAME=PATH",
                        help="Separately placed regions for a reference or set member; repeat for different framings.")
    parser.add_argument(
        "--region", action="append", default=[], metavar="NAME",
        help="include only this semantic region; repeat as needed",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-tiles", action="store_true",
                        help="Use output as a directory of overlapping, unscaled region tiles and an index.")
    parser.add_argument("--tile-size", type=int, default=640)
    parser.add_argument("--tile-overlap", type=int, default=64)
    parser.add_argument("--cell-width", type=int, default=480)
    parser.add_argument("--full-height", type=int, default=360)
    parser.add_argument("--crop-height", type=int, default=300)
    parser.add_argument(
        "--padding", type=float, default=0.30,
        help="fractional padding around each normalized region bounding box",
    )
    parser.add_argument(
        "--sample-detail", action="store_true",
        help=(
            "add one magnified row per rect/ellipse, with labels outside the image; "
            "pixels inside each sample remain untinted while the surrounding crop is shaded"
        ),
    )
    parser.add_argument(
        "--item-padding", type=float, default=2.0,
        help="fractional padding around each magnified sample item",
    )
    return parser.parse_args()


def parse_candidates(values: list[str]) -> list[tuple[str, Path]]:
    result = []
    names = set()
    for value in values:
        if "=" not in value:
            raise ValueError(f"Candidate must be NAME=PATH: {value}")
        name, raw_path = value.split("=", 1)
        name = name.strip()
        path = Path(raw_path).expanduser().resolve()
        if not name or name in names:
            raise ValueError(f"Candidate name is empty or duplicated: {name!r}")
        if not path.is_file():
            raise FileNotFoundError(path)
        result.append((name, path))
        names.add(name)
    return result


def choose_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        str(Path.home() / "Library/Fonts/NotoSansCJKsc-Regular.otf"),
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    fc_match = shutil.which("fc-match")
    if fc_match is not None:
        try:
            resolved = subprocess.run(
                [fc_match, "-f", "%{file}", "Noto Sans CJK SC:lang=zh-cn"],
                text=True, capture_output=True, timeout=5, check=False,
            ).stdout.strip()
            if resolved:
                candidates.insert(0, resolved)
        except (OSError, subprocess.SubprocessError):
            pass
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def region_bounds(spec: dict, padding: float) -> tuple[float, float, float, float]:
    boxes = []
    if spec["kind"] == "rects":
        boxes.extend(tuple(float(value) for value in item) for item in spec["items"])
    else:
        for cx, cy, rx, ry in spec["items"]:
            boxes.append((cx - rx, cy - ry, cx + rx, cy + ry))
    x0 = min(box[0] for box in boxes)
    y0 = min(box[1] for box in boxes)
    x1 = max(box[2] for box in boxes)
    y1 = max(box[3] for box in boxes)
    width = max(x1 - x0, 1e-6)
    height = max(y1 - y0, 1e-6)
    return (
        max(0.0, x0 - width * padding),
        max(0.0, y0 - height * padding),
        min(1.0, x1 + width * padding),
        min(1.0, y1 + height * padding),
    )


def item_bounds(kind: str, item: list[float], padding: float) -> tuple[float, float, float, float]:
    if kind == "rects":
        x0, y0, x1, y1 = (float(value) for value in item)
    else:
        cx, cy, rx, ry = (float(value) for value in item)
        x0, y0, x1, y1 = cx - rx, cy - ry, cx + rx, cy + ry
    width = max(x1 - x0, 1e-6)
    height = max(y1 - y0, 1e-6)
    return (
        max(0.0, x0 - width * padding),
        max(0.0, y0 - height * padding),
        min(1.0, x1 + width * padding),
        min(1.0, y1 + height * padding),
    )


def isolate_sample_pixels(image: Image.Image, kind: str, item: list[float]) -> Image.Image:
    """Leave sampled pixels untouched and darken everything outside them."""
    width, height = image.size
    mask = Image.new("L", image.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    if kind == "rects":
        x0, y0, x1, y1 = item
    else:
        cx, cy, rx, ry = item
        x0, y0, x1, y1 = cx - rx, cy - ry, cx + rx, cy + ry
    box = (x0 * width, y0 * height, x1 * width, y1 * height)
    if kind == "rects":
        mask_draw.rectangle(box, fill=255)
    else:
        mask_draw.ellipse(box, fill=255)
    dimmed = Image.blend(image, Image.new("RGB", image.size, (12, 14, 18)), 0.62)
    isolated = Image.composite(image, dimmed, mask)
    return isolated


def crop_for_panel(
    image: Image.Image, bounds: tuple[float, float, float, float],
    target_width: int, target_height: int,
) -> Image.Image:
    width, height = image.size
    x0, y0, x1, y1 = bounds
    # Keep the selected context. Expanding a tall figure to a landscape cell
    # can silently turn its review back into another tiny full-frame view.
    left, top = max(0, int(x0 * width)), max(0, int(y0 * height))
    right = min(width, max(left + 1, int(x1 * width + .999)))
    bottom = min(height, max(top + 1, int(y1 * height + .999)))
    crop = image.crop((left, top, right, bottom))
    rendered = ImageOps.contain(crop, (target_width, target_height), Image.Resampling.LANCZOS)
    panel = Image.new("RGB", (target_width, target_height), PANEL)
    panel.paste(rendered, ((target_width-rendered.width)//2, (target_height-rendered.height)//2))
    return panel


def fit_full_frame(image: Image.Image, width: int, height: int) -> Image.Image:
    return ImageOps.contain(image, (width, height), Image.Resampling.LANCZOS)


def context_height(images, image_regions, name, width, minimum, padding):
    """Give tall semantic contexts usable height without expanding their bounds."""
    aspects = []
    for label, im in images:
        spec = image_regions[label].get(name)
        if spec is not None:
            x0, y0, x1, y1 = region_bounds(spec, padding)
            aspects.append((y1-y0) * im.height / max((x1-x0) * im.width, 1))
    return max(minimum, min(720, round(width * max(aspects, default=1))))


def tile_starts(low: int, high: int, size: int, overlap: int) -> list[int]:
    last = max(low, high - size)
    starts = list(range(low, last + 1, size - overlap))
    if starts[-1] != last:
        starts.append(last)
    return starts


def write_native_tiles(images, regions, selected, output, size, overlap, padding, key):
    """Cover every pixel of each requested region's bounding box, without resize."""
    if size < 128 or not 0 <= overlap < size:
        raise ValueError("native tiles need size >=128 and 0 <= overlap < size")
    width, height = images[0][1].size
    if any(im.size != (width, height) for _, im in images):
        raise ValueError("native tile candidates must have identical full-resolution dimensions")
    output.mkdir(parents=True, exist_ok=False)
    records = []
    font = choose_font(17)
    for region_index, name in enumerate(selected):
        bounds = region_bounds(regions[name], padding)
        x0, y0 = int(bounds[0] * width), int(bounds[1] * height)
        x1, y1 = min(width, int(bounds[2] * width + .999)), min(height, int(bounds[3] * height + .999))
        for y in tile_starts(y0, y1, size, overlap):
            for x in tile_starts(x0, x1, size, overlap):
                box = (x, y, min(x + size, x1), min(y + size, y1))
                tw, th = box[2] - x, box[3] - y
                board = Image.new("RGB", (12 + len(images) * (tw + 12), th + 62), BACKGROUND)
                draw = ImageDraw.Draw(board)
                for column, (label, im) in enumerate(images):
                    left = 12 + column * (tw + 12)
                    draw.text((left, 8), f"{label} | {name}", font=font, fill=TEXT)
                    draw.text((left, 29), f"x={x}, y={y} | 1 image pixel = 1 tile pixel", font=font, fill=MUTED)
                    board.paste(im.crop(box), (left, 50))
                filename = f"region-{region_index + 1:02d}-x{x}-y{y}.png"
                board.save(output / filename, icc_profile=SRGB.tobytes())
                records.append({"region": name, "box": list(box), "file": filename})
    (output / "index.json").write_text(json.dumps({
        "size": [width, height], "scale": 1, "candidates": key,
        "padding": padding, "overlap": overlap, "tiles": records,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output.resolve())


def main() -> int:
    args = parse_args()
    if args.cell_width < 160 or args.full_height < 100 or args.crop_height < 100:
        raise ValueError("board cells are too small for useful visual review")
    if not 0.0 <= args.padding <= 2.0:
        raise ValueError("--padding must be between 0 and 2")
    if not 0.0 <= args.item_padding <= 8.0:
        raise ValueError("--item-padding must be between 0 and 8")

    candidates = parse_candidates(args.candidate)
    regions = load_regions(args.regions.expanduser().resolve())
    overrides = dict(parse_candidates(args.candidate_regions)) if args.candidate_regions else {}
    if set(overrides) - {name for name, _ in candidates}:
        raise ValueError("Candidate-region names must identify supplied images")
    if overrides and args.sample_detail:
        raise ValueError("Inspect sample purity per photograph; use region context for a set")
    selected_regions = args.region or list(regions)
    missing = [name for name in selected_regions if name not in regions]
    if missing:
        raise ValueError("Unknown regions: " + ", ".join(missing))

    if args.anonymous_seed is not None:
        random.Random(args.anonymous_seed).shuffle(candidates)
    images, key, image_regions, shared_map_images = [], {}, {}, []
    for index, (name, path) in enumerate(candidates):
        loaded, metadata = load_review_image(path)
        label = f"{chr(65 + index)}" if args.anonymous_seed is not None and index < 26 else name
        images.append((label, loaded))
        map_path = overrides.get(name, args.regions.expanduser().resolve())
        key[label] = {"name": name, **metadata, "regions_path": str(map_path)}
        image_regions[label] = load_regions(overrides[name]) if name in overrides else regions
        if name not in overrides:
            shared_map_images.append((label, loaded))
    first = shared_map_images[0][1] if shared_map_images else None
    for name, loaded in shared_map_images[1:]:
        if abs(loaded.width / loaded.height - first.width / first.height) > 2 / min(loaded.height, first.height):
            raise ValueError(f"{name}: align candidate geometry before sharing review regions")

    if args.native_tiles:
        if overrides:
            raise ValueError("Native comparison needs aligned images with one region map")
        if args.sample_detail:
            raise ValueError("sample-detail magnification and native tiles are separate review modes")
        write_native_tiles(images, regions, selected_regions, args.output,
                           args.tile_size, args.tile_overlap, args.padding, key)
        return 0

    label_width = 190
    gap = 8
    margin = 16
    header_height = 50
    row_label_height = 30
    full_row_height = row_label_height + args.full_height
    context_heights = {name: context_height(images, image_regions, name, args.cell_width,
                                           args.crop_height, args.padding)
                       for name in selected_regions}
    board_width = (
        margin * 2 + label_width + gap
        + len(images) * args.cell_width + max(0, len(images) - 1) * gap
    )
    detail_rows = (
        sum(len(regions[name]["items"]) for name in selected_regions)
        if args.sample_detail else 0
    )
    board_height = (
        margin * 2 + header_height + full_row_height
        + sum(row_label_height + height for height in context_heights.values())
        + detail_rows * (row_label_height + args.crop_height)
        + (1 + len(selected_regions) + detail_rows) * gap
    )
    board = Image.new("RGB", (board_width, board_height), BACKGROUND)
    draw = ImageDraw.Draw(board)
    font = choose_font(22)
    small_font = choose_font(17)

    x_start = margin + label_width + gap
    draw.text((margin, margin + 12), "review region", fill=MUTED, font=small_font)
    for column, (name, _image) in enumerate(images):
        x = x_start + column * (args.cell_width + gap)
        draw.text((x + 8, margin + 10), name, fill=TEXT, font=font)

    y = margin + header_height
    rows: list[tuple[str, dict | None, int | None]] = [("full frame", None, None)]
    for name in selected_regions:
        rows.append((name, regions[name], None))
        if args.sample_detail:
            for item_index in range(len(regions[name]["items"])):
                rows.append((f"{name} #{item_index + 1}", regions[name], item_index))

    for row_name, spec, item_index in rows:
        panel_height = (args.full_height if spec is None else
                        context_heights[row_name] if item_index is None else args.crop_height)
        draw.rectangle(
            (margin, y, board_width - margin, y + row_label_height + panel_height),
            fill=PANEL,
        )
        readable_name = re.sub(r"[_-]+", " ", row_name)
        draw.text((margin + 10, y + 6), readable_name, fill=TEXT, font=small_font)
        for column, (_name, image) in enumerate(images):
            x = x_start + column * (args.cell_width + gap)
            if spec is None:
                rendered = fit_full_frame(image, args.cell_width, panel_height)
                paste_x = x + (args.cell_width - rendered.width) // 2
                paste_y = y + row_label_height + (panel_height - rendered.height) // 2
            elif item_index is None:
                local_spec = image_regions[_name].get(row_name)
                if local_spec is None:
                    draw.text((x + 8, y + row_label_height + 8), "not present", fill=MUTED, font=small_font)
                    continue
                rendered = crop_for_panel(
                    image, region_bounds(local_spec, args.padding), args.cell_width, panel_height,
                )
                paste_x, paste_y = x, y + row_label_height
            else:
                item = spec["items"][item_index]
                isolated = isolate_sample_pixels(image, spec["kind"], item)
                rendered = crop_for_panel(
                    isolated, item_bounds(spec["kind"], item, args.item_padding),
                    args.cell_width, panel_height,
                )
                paste_x, paste_y = x, y + row_label_height
            board.paste(rendered, (paste_x, paste_y))
        y += row_label_height + panel_height + gap

    args.output.parent.mkdir(parents=True, exist_ok=True)
    suffix = args.output.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        board.save(args.output, quality=95, subsampling=0, icc_profile=SRGB.tobytes())
    else:
        board.save(args.output, icc_profile=SRGB.tobytes())
    args.output.with_suffix(".key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
