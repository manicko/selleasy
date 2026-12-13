#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Compare XMP structure and decoded parameters for an attributable experiment."""

from __future__ import annotations

import argparse
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DT = "http://darktable.sf.net/"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accepted", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--vary-operation", required=True)
    parser.add_argument(
        "--vary-name",
        help="optional darktable multi_name selector when the operation has several instances",
    )
    parser.add_argument(
        "--vary-field", action="append", required=True,
        choices=("params", "blendop_params"),
        help="Selected history container; params also requires --vary-parameter.",
    )
    parser.add_argument("--vary-parameter", action="append", default=[],
                        help="Decoded parameter path allowed to vary, e.g. brightness or saturation.2.")
    parser.add_argument("--output", type=Path, help="optional JSON report")
    return parser.parse_args()


def local_name(value: str) -> str:
    return value.rsplit("}", 1)[-1]


def attrs(element: ET.Element) -> dict[str, str]:
    return {local_name(key): value for key, value in element.attrib.items()}


def read_xmp(path: Path) -> dict:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    root = ET.parse(resolved).getroot()
    description = root.find(f".//{{{RDF}}}Description")
    if description is None:
        raise ValueError(f"No rdf:Description in {resolved}")

    history_seq = description.find(f"{{{DT}}}history/{{{RDF}}}Seq")
    if history_seq is None:
        raise ValueError(f"No darktable history in {resolved}")
    masks_seq = description.find(f"{{{DT}}}masks_history/{{{RDF}}}Seq")
    return {
        "path": str(resolved),
        "description": attrs(description),
        "history": [attrs(item) for item in history_seq.findall(f"{{{RDF}}}li")],
        "masks": (
            [attrs(item) for item in masks_seq.findall(f"{{{RDF}}}li")]
            if masks_seq is not None else []
        ),
    }


def decoded_history(path: Path) -> list[dict]:
    result = subprocess.run(["photo-xmp", "inspect", str(path)],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)["history"]


def changed_paths(left, right, prefix="") -> list[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        paths = []
        for key in sorted(set(left) | set(right)):
            name = f"{prefix}.{key}" if prefix else key
            if key not in left or key not in right:
                paths.append(name)
            else:
                paths.extend(changed_paths(left[key], right[key], name))
        return paths
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return [path for i, (a, b) in enumerate(zip(left, right))
                for path in changed_paths(a, b, f"{prefix}.{i}")]
    return [] if left == right else [prefix]


def compare(args: argparse.Namespace) -> dict:
    accepted = read_xmp(args.accepted)
    boundary = read_xmp(args.boundary)
    problems: list[str] = []
    allowed_fields = set(args.vary_field)
    allowed_parameters = set(args.vary_parameter)
    parameter_changes = []
    if "params" in allowed_fields and not allowed_parameters:
        problems.append("params is a container, not an axis; declare --vary-parameter")
    if allowed_parameters and "params" not in allowed_fields:
        problems.append("--vary-parameter requires --vary-field params")
    changed_fields: list[dict[str, str | int]] = []

    if accepted["description"] != boundary["description"]:
        problems.append("rdf:Description metadata differs")
    if accepted["masks"] != boundary["masks"]:
        problems.append("masks_history differs; the boundary is not using the same masks")
    if len(accepted["history"]) != len(boundary["history"]):
        problems.append(
            f"history length differs: {len(accepted['history'])} vs {len(boundary['history'])}"
        )

    matched_indices = []
    for index, (left, right) in enumerate(zip(accepted["history"], boundary["history"])):
        if left.get("operation") != right.get("operation"):
            problems.append(
                f"history[{index}] operation differs: {left.get('operation')} vs {right.get('operation')}"
            )
            continue
        operation = left.get("operation", "")
        name = left.get("multi_name", "")
        selected = operation == args.vary_operation and (
            args.vary_name is None or name == args.vary_name
        )
        if selected:
            matched_indices.append(index)
        keys = sorted(set(left) | set(right))
        for field in keys:
            if left.get(field) == right.get(field):
                continue
            if selected and field in allowed_fields:
                changed_fields.append(
                    {"history_index": index, "operation": operation, "name": name, "field": field}
                )
            else:
                problems.append(
                    f"undeclared difference at history[{index}] {operation!r}/{name!r}.{field}"
                )

    if len(matched_indices) != 1:
        problems.append(
            "declared operation/name must select exactly one history item; "
            f"selected indices: {matched_indices}"
        )
    if not changed_fields:
        problems.append("the declared axis contains no actual difference")
    if len(matched_indices) == 1 and allowed_parameters:
        index = matched_indices[0]
        left = decoded_history(args.accepted)[index].get("decoded")
        right = decoded_history(args.boundary)[index].get("decoded")
        if not left or not right:
            problems.append("photo-xmp inspect cannot decode the selected operation")
        else:
            parameter_changes = changed_paths(left, right)
            for path in parameter_changes:
                if not any(path == allowed or path.startswith(allowed + ".")
                           for allowed in allowed_parameters):
                    problems.append(f"undeclared decoded parameter difference: {path}")
            for allowed in allowed_parameters:
                if not any(path == allowed or path.startswith(allowed + ".")
                           for path in parameter_changes):
                    problems.append(f"declared parameter has no actual difference: {allowed}")

    report = {
        "status": "ok" if not problems else "blocked",
        "accepted": accepted["path"],
        "boundary": boundary["path"],
        "declared_axis": {
            "operation": args.vary_operation,
            "name": args.vary_name,
            "fields": sorted(allowed_fields),
            "parameters": sorted(allowed_parameters),
        },
        "history_items": [len(accepted["history"]), len(boundary["history"])],
        "mask_items": [len(accepted["masks"]), len(boundary["masks"])],
        "changed_fields": changed_fields,
        "changed_parameters": parameter_changes,
        "verification_scope": ("blend-container only; retain authored blend settings to isolate refinement"
                               if "blendop_params" in allowed_fields else "decoded parameters and XMP structure"),
        "problems": problems,
    }
    return report


def main() -> int:
    args = parse_args()
    report = compare(args)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
