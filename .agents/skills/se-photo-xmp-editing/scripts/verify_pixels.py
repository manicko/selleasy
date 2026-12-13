#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.26", "pillow>=10"]
# ///
"""Verify decoded image pixels or byte-identical source copies."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageOps
except ImportError as exc:  # pragma: no cover - depends on local environment
    raise SystemExit("Missing script dependencies; run this script with `uv run`.") from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    pixels = parser.add_argument_group("decoded pixel comparison")
    pixels.add_argument("--expected", type=Path)
    pixels.add_argument("--actual", type=Path)
    pixels.add_argument("--max-rmse", type=float, default=0.0)
    sources = parser.add_argument_group("raw file integrity comparison")
    sources.add_argument("--source-a", type=Path)
    sources.add_argument("--source-b", type=Path)
    parser.add_argument("--json", type=Path, dest="json_path")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def decoded(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        return np.asarray(image, dtype=np.int16)


def main() -> int:
    args = parse_args()
    pixel_mode = args.expected is not None or args.actual is not None
    source_mode = args.source_a is not None or args.source_b is not None
    if pixel_mode == source_mode:
        raise SystemExit(
            "Provide exactly one complete pair: --expected/--actual or --source-a/--source-b"
        )
    result: dict = {}
    passed = False
    if pixel_mode:
        if args.expected is None or args.actual is None:
            raise SystemExit("Both --expected and --actual are required")
        expected, actual = decoded(args.expected), decoded(args.actual)
        if expected.shape != actual.shape:
            result = {
                "mode": "pixels", "passed": False,
                "expected_shape": list(expected.shape), "actual_shape": list(actual.shape),
                "reason": "shape mismatch",
            }
        else:
            difference = expected.astype(np.float64) - actual.astype(np.float64)
            rmse = float(np.sqrt(np.mean(difference ** 2)))
            result = {
                "mode": "pixels", "passed": rmse <= args.max_rmse,
                "size": [int(expected.shape[1]), int(expected.shape[0])],
                "rmse": round(rmse, 8),
                "mae": round(float(np.mean(np.abs(difference))), 8),
                "max_abs_error": int(np.max(np.abs(difference))),
                "changed_channel_values": int(np.count_nonzero(difference)),
                "max_rmse": args.max_rmse,
            }
        passed = bool(result["passed"])
    else:
        if args.source_a is None or args.source_b is None:
            raise SystemExit("Both --source-a and --source-b are required")
        digest_a, digest_b = sha256(args.source_a), sha256(args.source_b)
        passed = digest_a == digest_b
        result = {
            "mode": "bytes", "passed": passed,
            "source_a_sha256": digest_a, "source_b_sha256": digest_b,
        }

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(rendered + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
