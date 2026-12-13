#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26", "pillow>=10"]
# ///
"""Analyze source, optional reference, and candidate photo renders.

Dependencies: Pillow, NumPy, Matplotlib. Inputs are never modified.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

try:
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.patches import Ellipse, Rectangle
    from PIL import Image
except ImportError as exc:  # pragma: no cover - depends on local environment
    raise SystemExit(
        "Missing script dependencies; run this script with `uv run`."
    ) from exc

from photo_review_io import load_review_image, load_regions, regions_sha256, sha256


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export histograms and semantic-region statistics without modifying inputs."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--reference-regions", type=Path,
                        help="Separately placed semantic regions for the reference.")
    parser.add_argument("--max-edge", type=int, default=1600,
                        help="Analysis long edge (default 1600); 0 keeps source dimensions.")
    parser.add_argument("--no-plots", action="store_true",
                        help="Write statistics and report only; reuse a reviewed region map.")
    parser.add_argument(
        "--candidate", action="append", default=[], metavar="NAME=PATH",
        help="Add a rendered candidate; repeat as needed.",
    )
    parser.add_argument(
        "--parent", action="append", default=[], metavar="CHILD=PARENT",
        help=(
            "Compare a candidate or stage with its accepted parent; repeat as "
            "needed. Names must match --candidate, source, or reference."
        ),
    )
    parser.add_argument(
        "--regions", type=Path,
        help="JSON mapping names to normalized rects or ellipses.",
    )
    parser.add_argument(
        "--histogram-region", action="append", default=[], metavar="NAME",
        help=(
            "Export a luma-histogram overlay for this semantic region across "
            "source/reference/candidates; repeat as needed, or pass 'all'."
        ),
    )
    parser.add_argument(
        "--skin-region", action="append", default=[], metavar="NAME",
        help=(
            "Export CIELAB L*/a*/b*/C* distribution overlays and "
            "lightness-banded color statistics for a visually verified skin "
            "region. Use ordinary-skin regions for fairness and keep "
            "cheeks/lips separate as vitality diagnostics."
        ),
    )
    parser.add_argument(
        "--region-pair", action="append", default=[],
        metavar="LABEL=LEFT,RIGHT",
        help=(
            "Compare the luma placement of two visually verified semantic "
            "regions, for example subject_vs_environment=subject,environment; "
            "repeat as needed."
        ),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def safe_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-.")
    if not name:
        raise ValueError(f"Invalid empty image name derived from {value!r}")
    return name


def parse_candidates(values: list[str]) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"Candidate must be NAME=PATH: {value}")
        name, raw_path = value.split("=", 1)
        name = safe_name(name)
        if name in {"source", "reference"} or name in result:
            raise ValueError(f"Duplicate or reserved candidate name: {name}")
        result[name] = Path(raw_path).expanduser().resolve()
    return result


def parse_parents(values: list[str], names: set[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"Parent relationship must be CHILD=PARENT: {value}")
        child, parent = (safe_name(part) for part in value.split("=", 1))
        if child not in names or parent not in names:
            raise ValueError(
                f"Unknown parent relationship {child}={parent}; available images: "
                + ", ".join(sorted(names))
            )
        if child == parent:
            raise ValueError(f"Image {child!r} cannot be its own parent")
        if child in result:
            raise ValueError(f"Duplicate parent assignment for {child!r}")
        result[child] = parent
    return result


def parse_region_pairs(values: list[str], regions: dict) -> dict[str, tuple[str, str]]:
    result = {}
    for value in values:
        if "=" not in value or "," not in value:
            raise ValueError(f"Region pair must be LABEL=LEFT,RIGHT: {value}")
        label, raw_pair = value.split("=", 1)
        left, right = (part.strip() for part in raw_pair.split(",", 1))
        label = safe_name(label)
        if label in result:
            raise ValueError(f"Duplicate region-pair label: {label}")
        if left not in regions or right not in regions:
            raise ValueError(
                f"Unknown region in pair {value!r}; available regions: "
                + ", ".join(regions)
            )
        if left == right:
            raise ValueError(f"Region pair {label!r} must use two different regions")
        result[label] = (left, right)
    return result


def luminance(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    maximum = rgb.max(axis=-1)
    minimum = rgb.min(axis=-1)
    delta = maximum - minimum
    hue = np.zeros_like(maximum)
    chromatic = delta > 1e-8
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]

    selected = chromatic & (maximum == red)
    hue[selected] = ((green[selected] - blue[selected]) / delta[selected]) % 6
    selected = chromatic & (maximum == green)
    hue[selected] = (blue[selected] - red[selected]) / delta[selected] + 2
    selected = chromatic & (maximum == blue)
    hue[selected] = (red[selected] - green[selected]) / delta[selected] + 4

    saturation = np.divide(
        delta, maximum, out=np.zeros_like(delta), where=maximum > 1e-8
    )
    return np.stack([hue * 60, saturation, maximum], axis=-1)


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert decoded sRGB values in [0, 1] to CIELAB using D65."""
    rgb = np.asarray(rgb, dtype=np.float32)
    linear = np.where(
        rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4
    )
    matrix = np.asarray(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float32,
    )
    xyz = linear @ matrix.T
    xyz /= np.asarray([0.95047, 1.0, 1.08883], dtype=np.float32)
    delta = 6 / 29
    transformed = np.where(
        xyz > delta**3, np.cbrt(xyz), xyz / (3 * delta**2) + 4 / 29
    )
    return np.stack(
        [
            116 * transformed[..., 1] - 16,
            500 * (transformed[..., 0] - transformed[..., 1]),
            200 * (transformed[..., 1] - transformed[..., 2]),
        ],
        axis=-1,
    )


def lab_stats(pixels: np.ndarray) -> dict:
    lab = srgb_to_lab(pixels)
    lightness, red_green, yellow_blue = lab.T
    chroma = np.hypot(red_green, yellow_blue)
    percentile_keys = [10, 25, 50, 75, 90]

    def percentiles(values: np.ndarray) -> dict:
        return {
            str(key): round(float(value), 2)
            for key, value in zip(
                percentile_keys, np.percentile(values, percentile_keys)
            )
        }

    bands = {}
    for name, selected in (
        ("shadow_L_lt_50", lightness < 50),
        ("midtone_L_50_75", (lightness >= 50) & (lightness < 75)),
        ("highlight_L_gte_75", lightness >= 75),
    ):
        if not selected.any():
            continue
        bands[name] = {
            "samples": int(selected.sum()),
            "sample_pct": round(float(selected.mean() * 100), 2),
            "median_L": round(float(np.median(lightness[selected])), 2),
            "median_a": round(float(np.median(red_green[selected])), 2),
            "median_b": round(float(np.median(yellow_blue[selected])), 2),
            "median_chroma": round(float(np.median(chroma[selected])), 2),
        }

    return {
        "space": "CIELAB D65 from decoded sRGB",
        "percentiles": {
            "L": percentiles(lightness),
            "a": percentiles(red_green),
            "b": percentiles(yellow_blue),
            "chroma": percentiles(chroma),
        },
        "lightness_bands": bands,
    }


def circular_hue_mean(hue: np.ndarray, saturation: np.ndarray) -> float | None:
    valid = saturation > 0.08
    if not valid.any():
        return None
    angles = np.deg2rad(hue[valid])
    weights = saturation[valid]
    result = math.degrees(
        math.atan2(
            float(np.sum(np.sin(angles) * weights)),
            float(np.sum(np.cos(angles) * weights)),
        )
    ) % 360
    return round(result, 2)


def image_stats(
    rgb: np.ndarray, mask: np.ndarray | None = None, *, include_lab: bool = False
) -> dict:
    pixels = rgb.reshape(-1, 3) if mask is None else rgb[mask]
    if not len(pixels):
        raise ValueError("A semantic region contains no pixels")
    lum = luminance(pixels)
    hsv = rgb_to_hsv(pixels)
    saturation = hsv[:, 1]
    percentile_keys = [1, 5, 10, 25, 50, 75, 90, 95, 99]
    percentiles = np.percentile(lum, percentile_keys) * 255
    result = {
        "samples": int(len(pixels)),
        "coverage_pct": round(
            float(len(pixels) / (rgb.shape[0] * rgb.shape[1]) * 100), 5
        ),
        "mean_rgb": [round(float(v * 255), 2) for v in pixels.mean(axis=0)],
        "mean_luma": round(float(lum.mean() * 255), 2),
        "std_luma": round(float(lum.std() * 255), 2),
        "luma_percentiles": {
            str(key): round(float(value), 2)
            for key, value in zip(percentile_keys, percentiles)
        },
        "tonal_spans": {
            "robust_p95_minus_p05": round(float(percentiles[7] - percentiles[1]), 2),
            "interquartile_p75_minus_p25": round(
                float(percentiles[5] - percentiles[3]), 2
            ),
            "lower_p50_minus_p05": round(float(percentiles[4] - percentiles[1]), 2),
            "upper_p95_minus_p50": round(float(percentiles[7] - percentiles[4]), 2),
        },
        "shadow_pct_lte_16": round(float(np.mean(lum <= 16 / 255) * 100), 4),
        "right_half_pct_gte_128": round(
            float(np.mean(lum >= 128 / 255) * 100), 2
        ),
        "upper_quarter_pct_gte_192": round(
            float(np.mean(lum >= 192 / 255) * 100), 2
        ),
        "highlight_pct_gte_245": round(float(np.mean(lum >= 245 / 255) * 100), 4),
        "black_clip_pct": round(float(np.mean(lum <= 1 / 255) * 100), 4),
        "white_clip_pct": round(float(np.mean(lum >= 254 / 255) * 100), 4),
        "saturation_mean_pct": round(float(saturation.mean() * 100), 2),
        "saturation_p75_pct": round(float(np.percentile(saturation, 75) * 100), 2),
        "saturation_p95_pct": round(float(np.percentile(saturation, 95) * 100), 2),
        "chromatic_pct_gte_20": round(float(np.mean(saturation >= 0.20) * 100), 2),
        "channel_highlight_pct_gte_254": {
            label: round(float(np.mean(pixels[:, channel] >= 254 / 255) * 100), 4)
            for channel, label in enumerate(("R", "G", "B"))
        },
        "hsv_mean": [
            circular_hue_mean(hsv[:, 0], hsv[:, 1]),
            round(float(hsv[:, 1].mean() * 100), 2),
            round(float(hsv[:, 2].mean() * 100), 2),
        ],
        "hue_confidence": "low" if float(saturation.mean()) < 0.08 else "normal",
    }
    if include_lab:
        result["lab"] = lab_stats(pixels)
    return result


def signed_hue_delta(child: float | None, parent: float | None) -> float | None:
    if child is None or parent is None:
        return None
    return round((child - parent + 180.0) % 360.0 - 180.0, 2)


def build_comparisons(
    results: dict, parents: dict[str, str], region_pairs: dict[str, tuple[str, str]]
) -> dict:
    stage_deltas = {}
    global_deltas = {}
    for child, parent in parents.items():
        child_global = results[child]["global"]
        parent_global = results[parent]["global"]
        global_deltas[child] = {
            "parent": parent,
            "delta_mean_luma": round(
                child_global["mean_luma"] - parent_global["mean_luma"], 2
            ),
            "delta_std_luma": round(
                child_global["std_luma"] - parent_global["std_luma"], 2
            ),
            "delta_p05_luma": round(
                child_global["luma_percentiles"]["5"]
                - parent_global["luma_percentiles"]["5"], 2
            ),
            "delta_p50_luma": round(
                child_global["luma_percentiles"]["50"]
                - parent_global["luma_percentiles"]["50"], 2
            ),
            "delta_p95_luma": round(
                child_global["luma_percentiles"]["95"]
                - parent_global["luma_percentiles"]["95"], 2
            ),
            "delta_robust_span": round(
                child_global["tonal_spans"]["robust_p95_minus_p05"]
                - parent_global["tonal_spans"]["robust_p95_minus_p05"], 2
            ),
            "delta_interquartile_span": round(
                child_global["tonal_spans"]["interquartile_p75_minus_p25"]
                - parent_global["tonal_spans"]["interquartile_p75_minus_p25"], 2
            ),
        }
        region_deltas = {}
        for region_name, child_stats in results[child]["regions"].items():
            parent_stats = results[parent]["regions"][region_name]
            child_hue = child_stats["hsv_mean"][0]
            parent_hue = parent_stats["hsv_mean"][0]
            region_deltas[region_name] = {
                "delta_mean_luma": round(
                    child_stats["mean_luma"] - parent_stats["mean_luma"], 2
                ),
                "delta_p50_luma": round(
                    child_stats["luma_percentiles"]["50"]
                    - parent_stats["luma_percentiles"]["50"],
                    2,
                ),
                "delta_right_half_pct": round(
                    child_stats["right_half_pct_gte_128"]
                    - parent_stats["right_half_pct_gte_128"],
                    2,
                ),
                "delta_saturation_pct": round(
                    child_stats["saturation_mean_pct"]
                    - parent_stats["saturation_mean_pct"],
                    2,
                ),
                "delta_std_luma": round(
                    child_stats["std_luma"] - parent_stats["std_luma"], 2
                ),
                "delta_robust_span": round(
                    child_stats["tonal_spans"]["robust_p95_minus_p05"]
                    - parent_stats["tonal_spans"]["robust_p95_minus_p05"], 2
                ),
                "delta_interquartile_span": round(
                    child_stats["tonal_spans"]["interquartile_p75_minus_p25"]
                    - parent_stats["tonal_spans"]["interquartile_p75_minus_p25"], 2
                ),
                "delta_hue_degrees": signed_hue_delta(child_hue, parent_hue),
                "hue_confidence": (
                    "low"
                    if "low"
                    in {child_stats["hue_confidence"], parent_stats["hue_confidence"]}
                    else "normal"
                ),
            }
            if "lab" in child_stats and "lab" in parent_stats:
                child_lab = child_stats["lab"]["percentiles"]
                parent_lab = parent_stats["lab"]["percentiles"]
                region_deltas[region_name]["delta_lab_median"] = {
                    axis: round(
                        child_lab[axis]["50"] - parent_lab[axis]["50"], 2
                    )
                    for axis in ("L", "a", "b", "chroma")
                }
        stage_deltas[child] = {"parent": parent, "regions": region_deltas}

    skin_terms = (
        "face", "hand", "arm", "leg", "limb", "skin",
        "脸", "面部", "手", "臂", "腿", "肢", "皮肤",
    )
    region_relationships = {}
    for image_name, item in results.items():
        selected = [
            name for name in item["regions"]
            if any(term in name.lower() for term in skin_terms)
        ]
        relationships = []
        for index, left in enumerate(selected):
            for right in selected[index + 1:]:
                relationships.append({
                    "left": left,
                    "right": right,
                    "delta_mean_luma_left_minus_right": round(
                        item["regions"][left]["mean_luma"]
                        - item["regions"][right]["mean_luma"],
                        2,
                    ),
                })
        if relationships:
            region_relationships[image_name] = relationships

    pair_relationships = {}
    if region_pairs:
        for image_name, item in results.items():
            pair_relationships[image_name] = {}
            for label, (left, right) in region_pairs.items():
                left_stats = item["regions"][left]
                right_stats = item["regions"][right]
                pair_relationships[image_name][label] = {
                    "left": left,
                    "right": right,
                    "left_mean_luma": left_stats["mean_luma"],
                    "right_mean_luma": right_stats["mean_luma"],
                    "delta_mean_luma_left_minus_right": round(
                        left_stats["mean_luma"] - right_stats["mean_luma"], 2
                    ),
                    "left_p50_luma": left_stats["luma_percentiles"]["50"],
                    "right_p50_luma": right_stats["luma_percentiles"]["50"],
                    "delta_p50_luma_left_minus_right": round(
                        left_stats["luma_percentiles"]["50"]
                        - right_stats["luma_percentiles"]["50"], 2
                    ),
                }

    pair_changes = {}
    for child, parent in parents.items():
        if not region_pairs:
            break
        pair_changes[child] = {"parent": parent, "pairs": {}}
        for label in region_pairs:
            child_pair = pair_relationships[child][label]
            parent_pair = pair_relationships[parent][label]
            pair_changes[child]["pairs"][label] = {
                "delta_mean_separation": round(
                    child_pair["delta_mean_luma_left_minus_right"]
                    - parent_pair["delta_mean_luma_left_minus_right"], 2
                ),
                "delta_p50_separation": round(
                    child_pair["delta_p50_luma_left_minus_right"]
                    - parent_pair["delta_p50_luma_left_minus_right"], 2
                ),
            }
    return {
        "parents": parents,
        "global_deltas": global_deltas,
        "stage_region_deltas": stage_deltas,
        "skin_region_relationships": region_relationships,
        "region_pair_relationships": pair_relationships,
        "region_pair_changes": pair_changes,
    }


def region_mask(shape: tuple[int, int], spec: dict) -> np.ndarray:
    height, width = shape
    yy, xx = np.mgrid[0:height, 0:width]
    xn, yn = (xx + 0.5) / width, (yy + 0.5) / height
    mask = np.zeros((height, width), dtype=bool)
    if spec["kind"] == "rects":
        for x0, y0, x1, y1 in spec["items"]:
            mask |= (xn >= x0) & (xn <= x1) & (yn >= y0) & (yn <= y1)
    else:
        for cx, cy, rx, ry in spec["items"]:
            mask |= ((xn - cx) / rx) ** 2 + ((yn - cy) / ry) ** 2 <= 1
    return mask


def save_histogram(name: str, rgb: np.ndarray, output: Path) -> None:
    figure, axes = plt.subplots(2, 1, figsize=(10, 7), constrained_layout=True)
    for channel, (label, color) in enumerate(
        (("R", "#ef4444"), ("G", "#22c55e"), ("B", "#3b82f6"))
    ):
        axes[0].hist(
            rgb[..., channel].ravel() * 255, bins=256, range=(0, 255),
            density=True, histtype="step", linewidth=1.4, color=color, label=label,
        )
    axes[0].set(title=f"{name}: RGB histogram", xlim=(0, 255), ylabel="density")
    axes[0].legend()
    axes[1].hist(
        luminance(rgb).ravel() * 255, bins=256, range=(0, 255),
        density=True, color="#64748b", alpha=0.9,
    )
    axes[1].set(
        title=f"{name}: Rec.709 luma histogram", xlim=(0, 255),
        xlabel="8-bit display value", ylabel="density",
    )
    figure.savefig(output, dpi=150)
    plt.close(figure)


def save_overlay(arrays: dict[str, np.ndarray], output: Path) -> None:
    colors = ("#334155", "#e11d48", "#0284c7", "#16a34a", "#9333ea")
    figure, axis = plt.subplots(figsize=(10, 4.5), constrained_layout=True)
    for index, (name, rgb) in enumerate(arrays.items()):
        color = colors[index % len(colors)]
        hist, edges = np.histogram(
            luminance(rgb).ravel() * 255, bins=256, range=(0, 255), density=True
        )
        axis.plot((edges[:-1] + edges[1:]) / 2, hist, label=name, color=color, linewidth=1.4)
    axis.set(
        title="Luma distribution comparison", xlim=(0, 255),
        xlabel="8-bit display value", ylabel="density",
    )
    axis.legend()
    figure.savefig(output, dpi=160)
    plt.close(figure)


def file_slug(value: str) -> str:
    """Return a readable filename component, including Unicode region names."""
    return re.sub(r"[^\w.-]+", "-", value, flags=re.UNICODE).strip("-.") or "region"


def save_region_overlay(
    arrays: dict[str, np.ndarray], regions_by_image: dict, region_name: str, output: Path
) -> None:
    colors = ("#334155", "#e11d48", "#0284c7", "#16a34a", "#9333ea")
    figure, axis = plt.subplots(figsize=(10, 4.5), constrained_layout=True)
    for index, (name, rgb) in enumerate(arrays.items()):
        spec = regions_by_image[name][region_name]
        mask = region_mask(rgb.shape[:2], spec)
        values = luminance(rgb)[mask] * 255
        hist, edges = np.histogram(values, bins=256, range=(0, 255), density=True)
        axis.plot(
            (edges[:-1] + edges[1:]) / 2, hist, label=name,
            color=colors[index % len(colors)], linewidth=1.5,
        )
    axis.axvline(128, color="#94a3b8", linewidth=1, linestyle="--", alpha=0.8)
    axis.axvline(245, color="#f59e0b", linewidth=1, linestyle=":", alpha=0.8)
    axis.set(
        title=f"Semantic-region luma distribution: {region_name}",
        xlim=(0, 255), xlabel="8-bit display value", ylabel="density",
    )
    axis.text(130, axis.get_ylim()[1] * 0.95, "display midpoint", color="#64748b")
    axis.text(243, axis.get_ylim()[1] * 0.95, "highlight guard",
              color="#b45309", ha="right")
    axis.legend()
    figure.savefig(output, dpi=160)
    plt.close(figure)


def save_skin_lab_overlay(
    arrays: dict[str, np.ndarray], regions_by_image: dict, region_name: str, output: Path
) -> None:
    colors = ("#334155", "#e11d48", "#0284c7", "#16a34a", "#9333ea")
    axes_spec = (
        ("L", 0, "L* lightness"),
        ("a", 1, "a*  green ← → red"),
        ("b", 2, "b*  blue ← → yellow"),
        ("chroma", 3, "C* chroma"),
    )
    distributions = {}
    for name, rgb in arrays.items():
        spec = regions_by_image[name][region_name]
        pixels = rgb[region_mask(rgb.shape[:2], spec)]
        values = srgb_to_lab(pixels)
        distributions[name] = {
            "L": values[:, 0],
            "a": values[:, 1],
            "b": values[:, 2],
            "chroma": np.hypot(values[:, 1], values[:, 2]),
        }

    figure, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    for axis, (key, _, label) in zip(axes.flat, axes_spec):
        combined = np.concatenate([item[key] for item in distributions.values()])
        low, high = np.percentile(combined, [0.5, 99.5])
        if key == "L":
            low, high = max(0.0, low - 3), min(100.0, high + 3)
        elif key == "chroma":
            low, high = max(0.0, low - 3), high + 3
        else:
            low, high = low - 3, high + 3
        if high - low < 4:
            middle = (low + high) / 2
            low, high = middle - 2, middle + 2
        for index, (name, item) in enumerate(distributions.items()):
            values = item[key]
            hist, edges = np.histogram(
                values, bins=128, range=(low, high), density=True
            )
            median = float(np.median(values))
            color = colors[index % len(colors)]
            axis.plot(
                (edges[:-1] + edges[1:]) / 2, hist,
                label=f"{name} (P50 {median:.1f})", color=color, linewidth=1.5,
            )
        if key in {"a", "b"} and low < 0 < high:
            axis.axvline(0, color="#94a3b8", linewidth=1, linestyle="--", alpha=0.7)
        axis.set(title=label, xlim=(low, high), ylabel="density")
        axis.legend(fontsize=8)
    figure.suptitle(
        f"Verified skin-region Lab distributions: {region_name}\n"
        "Read L* together with a*/b*/C*; these are comparisons, not universal skin targets."
    )
    figure.savefig(output, dpi=160)
    plt.close(figure)


def save_region_map(name: str, rgb: np.ndarray, regions: dict, output: Path) -> None:
    figure, axis = plt.subplots(figsize=(7, 9), constrained_layout=True)
    axis.imshow(rgb)
    axis.set_title(f"{name}: semantic samples")
    axis.axis("off")
    palette = plt.cm.tab10.colors
    height, width = rgb.shape[:2]
    for index, (region_name, spec) in enumerate(regions.items()):
        color = palette[index % len(palette)]
        for item in spec["items"]:
            if spec["kind"] == "rects":
                x0, y0, x1, y1 = item
                patch = Rectangle(
                    (x0 * width, y0 * height), (x1 - x0) * width, (y1 - y0) * height,
                    fill=False, edgecolor=color, linewidth=1,
                )
            else:
                cx, cy, rx, ry = item
                patch = Ellipse(
                    (cx * width, cy * height), 2 * rx * width, 2 * ry * height,
                    fill=False, edgecolor=color, linewidth=1,
                )
            axis.add_patch(patch)
        anchor = spec["items"][0]
        axis.text(
            anchor[0] * width, anchor[1] * height, region_name, color=color, fontsize=8,
            bbox={"facecolor": "black", "alpha": 0.45, "pad": 1},
        )
    figure.savefig(output, dpi=150)
    plt.close(figure)


def write_report(results: dict, comparisons: dict, output: Path) -> None:
    lines = [
        "# Photo analysis", "",
        "Measurements use orientation-normalized, color-managed sRGB pixels. They are diagnostic cues, not an automatic aesthetic score.",
        "", "## Global histogram summary", "",
        "| Image | Size | Mean Y | P01 | P05 | P50 | P95 | P99 | <=16 | >=245 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, item in results.items():
        stats = item["global"]
        p = stats["luma_percentiles"]
        size = f"{item['size'][0]}×{item['size'][1]}"
        lines.append(
            f"| {name} | {size} | {stats['mean_luma']:.1f} | {p['1']:.1f} | "
            f"{p['5']:.1f} | {p['50']:.1f} | {p['95']:.1f} | {p['99']:.1f} | "
            f"{stats['shadow_pct_lte_16']:.2f}% | {stats['highlight_pct_gte_245']:.2f}% |"
        )
    lines += [
        "", "## Tonal-span diagnostics", "",
        "P95−P05 is a robust end-to-end display-luma span; P75−P25 describes the middle half. Read them with P05/P50/P95, black and white anchors, clipping, and the image. A narrower span is not automatically wrong, but a rising dark end plus a falling bright end is strong evidence of compression when the result also looks gray.",
        "",
        "| Image | Std Y | P95−P05 | P75−P25 | P50−P05 | P95−P50 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, item in results.items():
        stats = item["global"]
        spans = stats["tonal_spans"]
        lines.append(
            f"| {name} | {stats['std_luma']:.1f} | "
            f"{spans['robust_p95_minus_p05']:.1f} | "
            f"{spans['interquartile_p75_minus_p25']:.1f} | "
            f"{spans['lower_p50_minus_p05']:.1f} | "
            f"{spans['upper_p95_minus_p50']:.1f} |"
        )
    lines += [
        "", "## Color and channel guardrails", "",
        "Saturation is measured in HSV display space. Channel clipping reports pixels at or above 254/255.",
        "",
        "| Image | Mean saturation | P75 saturation | P95 saturation | Saturation >=20% | R clip | G clip | B clip |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, item in results.items():
        stats = item["global"]
        clips = stats["channel_highlight_pct_gte_254"]
        lines.append(
            f"| {name} | {stats['saturation_mean_pct']:.1f}% | "
            f"{stats['saturation_p75_pct']:.1f}% | {stats['saturation_p95_pct']:.1f}% | "
            f"{stats['chromatic_pct_gte_20']:.1f}% | {clips['R']:.2f}% | "
            f"{clips['G']:.2f}% | {clips['B']:.2f}% |"
        )
    region_names = next(iter(results.values()))["regions"].keys()
    if region_names:
        lines += [
            "", "## Semantic regions", "",
            "Mean hue is a saturation-weighted circular angle in display-space HSV.", "",
            "Hue is marked low-confidence when the sampled color is too weak for its angle to be stable.",
            "",
            "| Image | Region | Mean Y | P10 | P25 | P50 | P75 | P90 | >=128 | >=192 | Mean saturation | Mean hue | Hue confidence |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for image_name, item in results.items():
            for region_name, stats in item["regions"].items():
                percentiles = stats["luma_percentiles"]
                hue = stats["hsv_mean"][0]
                hue_text = "n/a" if hue is None else f"{hue:.1f}°"
                lines.append(
                    f"| {image_name} | {region_name} | {stats['mean_luma']:.1f} | "
                    f"{percentiles['10']:.1f} | {percentiles['25']:.1f} | "
                    f"{percentiles['50']:.1f} | {percentiles['75']:.1f} | "
                    f"{percentiles['90']:.1f} | {stats['right_half_pct_gte_128']:.1f}% | "
                    f"{stats['upper_quarter_pct_gte_192']:.1f}% | "
                    f"{stats['saturation_mean_pct']:.1f}% | "
                    f"{hue_text} | {stats['hue_confidence']} |"
                )

    if comparisons["stage_region_deltas"]:
        lines += [
            "", "## Global tone changes from parent", "",
            "Use these deltas to distinguish a useful brightness move from tonal compression. A simultaneous positive ΔP05, negative ΔP95, and negative Δ span means the ends moved inward; verify that this softness is intentional rather than haze.",
            "",
            "| Child ← parent | Δ mean Y | Δ std Y | Δ P05 | Δ P50 | Δ P95 | Δ P95−P05 | Δ P75−P25 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for child, delta in comparisons["global_deltas"].items():
            lines.append(
                f"| {child} ← {delta['parent']} | "
                f"{delta['delta_mean_luma']:+.1f} | {delta['delta_std_luma']:+.1f} | "
                f"{delta['delta_p05_luma']:+.1f} | {delta['delta_p50_luma']:+.1f} | "
                f"{delta['delta_p95_luma']:+.1f} | "
                f"{delta['delta_robust_span']:+.1f} | "
                f"{delta['delta_interquartile_span']:+.1f} |"
            )
        lines += [
            "", "## Candidate changes from parent", "",
            "These deltas identify where an edit moved. They request visual review; they are not pass/fail skin targets.",
            "",
            "| Child ← parent | Region | Δ mean Y | Δ P50 Y | Δ std Y | Δ P95−P05 | Δ P75−P25 | Δ >=128 | Δ saturation | Δ hue | Hue confidence |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for child, comparison in comparisons["stage_region_deltas"].items():
            for region_name, delta in comparison["regions"].items():
                hue = delta["delta_hue_degrees"]
                hue_text = "n/a" if hue is None else f"{hue:+.1f}°"
                lines.append(
                    f"| {child} ← {comparison['parent']} | {region_name} | "
                    f"{delta['delta_mean_luma']:+.1f} | "
                    f"{delta['delta_p50_luma']:+.1f} | "
                    f"{delta['delta_std_luma']:+.1f} | "
                    f"{delta['delta_robust_span']:+.1f} | "
                    f"{delta['delta_interquartile_span']:+.1f} | "
                    f"{delta['delta_right_half_pct']:+.1f} pp | "
                    f"{delta['delta_saturation_pct']:+.1f} pp | {hue_text} | "
                    f"{delta['hue_confidence']} |"
                )

        lab_rows = []
        for child, comparison in comparisons["stage_region_deltas"].items():
            for region_name, delta in comparison["regions"].items():
                if "delta_lab_median" not in delta:
                    continue
                values = delta["delta_lab_median"]
                lab_rows.append(
                    f"| {child} ← {comparison['parent']} | {region_name} | "
                    f"{values['L']:+.2f} | {values['a']:+.2f} | "
                    f"{values['b']:+.2f} | {values['chroma']:+.2f} |"
                )
        if lab_rows:
            lines += [
                "", "## Verified skin Lab changes from parent", "",
                "Positive Δb* is a move toward yellow; positive Δa* is a move toward red. Read both with ΔL* and ΔC*, then inspect the crop.",
                "",
                "| Child ← parent | Verified skin region | Δ median L* | Δ median a* | Δ median b* | Δ median C* |",
                "|---|---|---:|---:|---:|---:|",
                *lab_rows,
            ]

    skin_rows = []
    band_rows = []
    for image_name, item in results.items():
        for region_name, stats in item["regions"].items():
            if "lab" not in stats:
                continue
            values = stats["lab"]["percentiles"]
            skin_rows.append(
                f"| {image_name} | {region_name} | "
                f"{values['L']['25']:.2f} | {values['L']['50']:.2f} | {values['L']['75']:.2f} | "
                f"{values['a']['50']:.2f} | {values['b']['50']:.2f} | "
                f"{values['chroma']['50']:.2f} |"
            )
            for band_name, band in stats["lab"]["lightness_bands"].items():
                band_rows.append(
                    f"| {image_name} | {region_name} | {band_name} | "
                    f"{band['sample_pct']:.2f}% | {band['median_L']:.2f} | "
                    f"{band['median_a']:.2f} | {band['median_b']:.2f} | "
                    f"{band['median_chroma']:.2f} |"
                )
    if skin_rows:
        lines += [
            "", "## Verified skin-region CIELAB distributions", "",
            "Only visually checked regions passed through `--skin-region` should appear here. L* is lightness; +a* is red, +b* is yellow, and C* is chroma. Use ordinary-skin regions for fairness and cheeks/lips only as separate vitality diagnostics. These values compare candidates or accepted anchors sampled at the same pixels; they are not universal complexion targets.",
            "",
            "| Image | Verified skin region | L* P25 | L* P50 | L* P75 | a* P50 | b* P50 | C* P50 |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
            *skin_rows,
            "", "### Skin color by lightness band", "",
            "Use these rows to catch bright highlights with yellow/orange or muddy shadows hidden by a single average.",
            "",
            "| Image | Verified skin region | Band | Pixels | L* P50 | a* P50 | b* P50 | C* P50 |",
            "|---|---|---|---:|---:|---:|---:|---:|",
            *band_rows,
        ]

    if comparisons["region_pair_relationships"]:
        lines += [
            "", "## Declared semantic-region separation", "",
            "Positive left−right values mean the left region is brighter. For subject-versus-environment pairs, use the change from the accepted parent to verify hierarchy; do not optimize the number without inspecting the paired regions and mask transition.",
            "",
            "| Image | Pair | Left | Right | Δ mean Y | Δ P50 Y |",
            "|---|---|---|---|---:|---:|",
        ]
        for image_name, pairs in comparisons["region_pair_relationships"].items():
            for label, pair in pairs.items():
                lines.append(
                    f"| {image_name} | {label} | {pair['left']} | {pair['right']} | "
                    f"{pair['delta_mean_luma_left_minus_right']:+.1f} | "
                    f"{pair['delta_p50_luma_left_minus_right']:+.1f} |"
                )
        if comparisons["region_pair_changes"]:
            lines += [
                "", "### Separation changes from parent", "",
                "| Child ← parent | Pair | Δ mean separation | Δ P50 separation |",
                "|---|---|---:|---:|",
            ]
            for child, change in comparisons["region_pair_changes"].items():
                for label, pair in change["pairs"].items():
                    lines.append(
                        f"| {child} ← {change['parent']} | {label} | "
                        f"{pair['delta_mean_separation']:+.1f} | "
                        f"{pair['delta_p50_separation']:+.1f} |"
                    )

    if comparisons["skin_region_relationships"]:
        lines += [
            "", "## Visible-skin region relationships", "",
            "Differences are left-region mean Y minus right-region mean Y. Review whether the relationship fits the actual pose and light; do not force every body area to match.",
            "",
            "| Image | Region relationship | Δ mean Y |",
            "|---|---|---:|",
        ]
        for image_name, relationships in comparisons["skin_region_relationships"].items():
            for item in relationships:
                lines.append(
                    f"| {image_name} | {item['left']} − {item['right']} | "
                    f"{item['delta_mean_luma_left_minus_right']:+.1f} |"
                )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    images: dict[str, Path] = {"source": args.source.expanduser().resolve()}
    if args.reference:
        images["reference"] = args.reference.expanduser().resolve()
    images.update(parse_candidates(args.candidate))
    parents = parse_parents(args.parent, set(images))
    regions = load_regions(args.regions.expanduser().resolve() if args.regions else None)
    reference_regions = load_regions(args.reference_regions)
    if args.reference and regions and set(reference_regions) != set(regions):
        raise ValueError("Provide --reference-regions with separately placed matching semantic names")
    if args.max_edge < 0:
        raise ValueError("--max-edge must be nonnegative")
    regions_by_image = {
        name: reference_regions if name == "reference" else regions for name in images
    }
    region_pairs = parse_region_pairs(args.region_pair, regions)
    requested_histogram_regions = []
    for name in args.histogram_region:
        if name == "all":
            requested_histogram_regions.extend(regions)
        elif name not in regions:
            raise ValueError(
                f"Unknown histogram region {name!r}; available regions: "
                + ", ".join(regions)
            )
        else:
            requested_histogram_regions.append(name)
    requested_histogram_regions = list(dict.fromkeys(requested_histogram_regions))
    requested_skin_regions = []
    for name in args.skin_region:
        if name not in regions:
            raise ValueError(
                f"Unknown skin region {name!r}; available regions: "
                + ", ".join(regions)
            )
        requested_skin_regions.append(name)
    requested_skin_regions = list(dict.fromkeys(requested_skin_regions))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    arrays, provenance = {}, {}
    source_size = None
    source_aspect = None
    for name, path in images.items():
        image, metadata = load_review_image(path, args.max_edge)
        if name == "source":
            source_size = image.size
            source_aspect = image.width / image.height
        elif name != "reference":
            # Detect changed orientation/aspect; same-aspect crops still require
            # visual registration. A one-pixel preview rounding is harmless.
            tolerance = 2 / min(image.height, source_size[1])
            if abs(image.width / image.height - source_aspect) > tolerance:
                raise ValueError(f"{name}: geometry differs; align renders before sharing regions")
            if image.size != source_size:
                image = image.resize(source_size, Image.Resampling.LANCZOS)
                metadata["analysis_size"] = list(source_size)
        metadata["regions_sha256"] = regions_sha256(regions_by_image[name])
        provenance[name] = metadata
        arrays[name] = np.asarray(image, dtype=np.float32) / 255.0
    results = {}
    for name, rgb in arrays.items():
        results[name] = {
            "path": str(images[name]),
            "size": [int(rgb.shape[1]), int(rgb.shape[0])],
            "provenance": provenance[name],
            "global": image_stats(rgb),
            "regions": {
                region_name: image_stats(
                    rgb, region_mask(rgb.shape[:2], spec),
                    include_lab=region_name in requested_skin_regions,
                )
                for region_name, spec in regions_by_image[name].items()
            },
        }
        if not args.no_plots:
            save_histogram(name, rgb, args.output_dir / f"histogram-{safe_name(name)}.png")
        if regions and not args.no_plots:
            save_region_map(
                name, rgb, regions_by_image[name], args.output_dir / f"regions-{safe_name(name)}.png"
            )

    if not args.no_plots:
        save_overlay(arrays, args.output_dir / "histogram-luma-overlay.png")
    for region_name in requested_histogram_regions if not args.no_plots else []:
        save_region_overlay(
            arrays, regions_by_image, region_name,
            args.output_dir / f"histogram-region-{file_slug(region_name)}-overlay.png",
        )
    for region_name in requested_skin_regions if not args.no_plots else []:
        save_skin_lab_overlay(
            arrays, regions_by_image, region_name,
            args.output_dir / f"skin-lab-{file_slug(region_name)}-overlay.png",
        )
    comparisons = build_comparisons(results, parents, region_pairs)
    (args.output_dir / "provenance.json").write_text(json.dumps({
        "analyzer_sha256": sha256(Path(__file__)),
        "review_io_sha256": sha256(Path(__file__).with_name("photo_review_io.py")),
        "images": provenance,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output_dir / "stats.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.output_dir / "comparisons.json").write_text(
        json.dumps(comparisons, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_report(results, comparisons, args.output_dir / "report.md")
    print(args.output_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
