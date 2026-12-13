#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Review sweet-portrait evidence, actual processing states and set consistency.

Consumes analyze_photo.py stats and a compact visual-review JSON. Numeric cues
identify tradeoffs; invalid evidence and unresolved visual defects block delivery.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stats", type=Path)
    p.add_argument("--batch", type=Path, help="Set manifest with images, anchor and set_review; reuses per-image stats.")
    p.add_argument("--review", type=Path, help="Final visual decision; optional with --report-only.")
    p.add_argument("--technical-parent", default="source")
    p.add_argument("--tonal-parent", help="Existing accepted tonal render, when retained.")
    p.add_argument("--skin-parent", help="Existing accepted skin render for grade regression, when retained.")
    p.add_argument("--grade-parent", help="Existing accepted grade render, when retained.")
    p.add_argument("--candidate")
    p.add_argument("--reference", help="Measured approved reference with its own semantic regions.")
    p.add_argument("--alternative-candidate",
                   help="Relevant developed alternative; optional during diagnosis.")
    p.add_argument("--finish-candidate",
                   help="Retained face-lightness alternative establishing an open finish without an approved reference.")
    p.add_argument("--harmony-candidate",
                   help="Complete alternative testing a flagged face/limb color difference; may reuse --alternative-candidate.")
    p.add_argument("--face-finish", choices=("very-open", "open", "natural-shaped"), default="open")
    p.add_argument("--capture-light", default="unspecified")
    p.add_argument("--face-region", default="ordinary_face_skin")
    p.add_argument("--subject-region", default="whole_subject")
    p.add_argument("--environment-region", default="nearby_environment")
    p.add_argument("--limb-region", action="append", default=[])
    p.add_argument("--vitality-region", action="append", default=[])
    p.add_argument("--competitor-region", action="append", default=[])
    p.add_argument("--highlight-region", action="append", default=[])
    p.add_argument("--dark-region", action="append", default=[],
                   help="Affected dark material; defaults to black_anchor and black_anchor_*.")
    p.add_argument("--report-only", action="store_true",
                   help="Diagnostic only; never use to authorize delivery.")
    p.add_argument("--prepare-reviews", action="store_true",
                   help="Create/update pending review drafts, preserving unchanged decisions; diagnostic only.")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if bool(args.batch) == bool(args.stats):
        p.error("Choose --batch or --stats")
    if args.stats and not args.candidate:
        p.error("--stats requires --candidate")
    if args.prepare_reviews and args.stats and not args.review:
        p.error("--prepare-reviews with --stats requires --review")
    if args.prepare_reviews:
        args.report_only = True
    return args


def lab(region, axis):
    return float(region["lab"]["percentiles"][axis]["50"])


def p50(region):
    return float(region["luma_percentiles"]["50"])


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cue_id(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def compared_states(args):
    return list(dict.fromkeys(n for n in [args.technical_parent, args.tonal_parent,
                args.skin_parent, args.grade_parent, args.candidate,
                args.alternative_candidate, getattr(args, "finish_candidate", None),
                getattr(args, "harmony_candidate", None), args.reference] if n))


def evidence_signature(images, context=None):
    data = {name: {key: image.get("provenance", {}).get(key)
                  for key in ("sha256", "regions_sha256")}
            | {"analysis_size": image["size"]} for name, image in images.items()}
    return hashlib.sha256(json.dumps([data, context], sort_keys=True).encode()).hexdigest()


def prepare_review(path, identity, signature, cues, roles, whole=""):
    """Automate bookkeeping only. Changed evidence reopens every visual decision."""
    previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    same = (previous.get("evidence_signature") == signature
            and all(previous.get(k) == v for k, v in identity.items()))
    known = {cue_id(c) for c in cues}
    if same:
        review = previous
        findings = [f for f in review.get("findings", [])
                    if set(f.get("cues", [])).issubset(known)]
    else:
        review = {**identity, "evidence_signature": signature,
                  "artifacts": {r: whole if r == "whole" else "" for r in roles},
                  "decision": {"status": "pending", "note": ""}}
        findings = []
    for role in roles:
        review.setdefault("artifacts", {}).setdefault(role, "")
    covered = {c for f in findings for c in f.get("cues", [])}
    grouped = {}
    for cue in cues:
        if cue_id(cue) not in covered:
            grouped.setdefault(cue.split(":", 1)[0], []).append(cue_id(cue))
    for topic, ids in grouped.items():
        findings.append({"topic": topic, "cues": ids, "status": "pending",
                         "artifacts": [], "note": ""})
    if grouped:
        review["decision"] = {"status": "pending", "note": ""}
    review["findings"] = findings
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return review


def prepare_image_review(args, stats, cues):
    names = compared_states(args)
    roles = ["whole", "comparison", "figure", "detail"]
    if any(c.startswith("samples:") for c in cues):
        roles.append("samples")
    return prepare_review(args.review, {"states": names,
                          "candidate_sha256": stats[args.candidate]["provenance"]["sha256"]},
                          evidence_signature({n: stats[n] for n in names}), cues, roles,
                          stats[args.candidate]["provenance"]["path"])


def check_review(review, base, cues, roles):
    """Check evidence and unresolved findings, never infer aesthetics from a verdict."""
    blockers = []
    if not isinstance(review, dict):
        return ["Missing visual review"]
    artifacts = review.get("artifacts", {})
    if not isinstance(artifacts, dict):
        return ["artifacts must map review roles to inspected image paths"]
    for role in roles:
        if not artifacts.get(role):
            blockers.append(f"Missing {role} visual evidence")
    for role, raw in artifacts.items():
        if not isinstance(raw, str) or not raw.strip():
            blockers.append(f"Invalid {role} artifact path")
            continue
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = base / path
        if not path.is_file():
            blockers.append(f"Missing {role} artifact: {raw}")
    decision = review.get("decision", {})
    if decision.get("status") != "accept" or not decision.get("note", "").strip():
        blockers.append("Final visual decision is absent or still needs revision")
    resolved = set()
    known = {cue_id(c) for c in cues}
    for finding in review.get("findings", []):
        ids = set(finding.get("cues", []))
        if not ids.issubset(known):
            blockers.append("A finding refers to stale or unknown cues; review current output")
        links = finding.get("artifacts", [])
        if (finding.get("status") in {"resolved", "explained"}
                and finding.get("note", "").strip() and links
                and all(role in artifacts for role in links)):
            resolved.update(ids)
        else:
            blockers.append("Unresolved finding or missing observation/artifact")
    for cue in cues:
        if cue_id(cue) not in resolved:
            blockers.append(f"Unreviewed {cue_id(cue)}: {cue}")
    return blockers


def evaluate(args, stats, review):
    stages = list(dict.fromkeys(n for n in [args.technical_parent, args.tonal_parent,
                                args.skin_parent, args.grade_parent, args.candidate] if n))
    all_names = compared_states(args)
    blockers, cues, measures = [], [], []
    for name in all_names:
        if name not in stats:
            raise ValueError(f"Unknown image {name!r}")
        regions = stats[name]["regions"]
        required = (args.face_region,) if name == args.reference else (args.face_region, args.subject_region, args.environment_region)
        for region in required:
            if region not in regions:
                raise ValueError(f"{name}: missing region {region}")
        if "lab" not in regions[args.face_region]:
            raise ValueError("Pass the verified face through analyze_photo.py --skin-region")
    if args.alternative_candidate == args.candidate:
        blockers.append("Selected and alternative candidates must be distinct")
    if args.skin_parent == args.candidate or args.reference == args.candidate:
        blockers.append("Choose an earlier skin state or a separate approved reference, not the candidate itself")
    regions = stats[args.candidate]["regions"]
    limbs = args.limb_region or [n for n in ("visible_limbs", "arms", "hands", "legs") if n in regions]
    vitality = args.vitality_region or [n for n in ("lips", "cheek_vitality") if n in regions]
    competitors = args.competitor_region or [n for n in regions if n.startswith("attention_competitor")]
    highlights = args.highlight_region or [n for n in ("textured_white", "bright_diffuse", "sky", "specular") if n in regions]
    darks = args.dark_region or [n for n in regions if n == "black_anchor" or n.startswith("black_anchor_")]
    for region in limbs + vitality + competitors + highlights + darks:
        if any(region not in stats[n]["regions"] for n in all_names if n != args.reference):
            raise ValueError(f"Region {region!r} must exist in every compared state")
    for name in all_names:
        for region in limbs:
            if region in stats[name]["regions"] and "lab" not in stats[name]["regions"][region]:
                blockers.append(f"{name}: analyze {region} with --skin-region to check face/limb color")

    # Confirm provenance when present. Legacy stats can still be diagnosed, but
    # delivery needs current, aligned analysis with a frozen definition.
    definition_hashes, analysis_sizes = set(), set()
    checked_files = set()
    for name in all_names:
        provenance = stats[name].get("provenance", {})
        if not provenance.get("regions_sha256") or not provenance.get("sha256"):
            blockers.append(f"{name}: regenerate analysis with image/region provenance")
            continue
        if name != args.reference:
            definition_hashes.add(provenance["regions_sha256"])
            analysis_sizes.add(tuple(stats[name]["size"]))
        path = Path(provenance["path"])
        identity = (str(path), provenance["sha256"])
        if identity not in checked_files:
            if not path.is_file() or file_hash(path) != provenance["sha256"]:
                blockers.append(f"{name}: measured image changed or is missing")
            checked_files.add(identity)
    if len(definition_hashes) > 1 or len(analysis_sizes) > 1:
        blockers.append("Compared stages do not share one region definition and analysis geometry")
    final_hash = stats[args.candidate].get("provenance", {}).get("sha256")
    alternative_hash = stats.get(args.alternative_candidate, {}).get("provenance", {}).get("sha256")
    if final_hash and final_hash == alternative_hash:
        blockers.append("Selected and alternative use the identical image file content")

    if not args.skin_parent and not args.reference:
        blockers.append("Identify --skin-parent or --reference for color regression; use source only when no accepted skin state exists")
    if review is not None:
        if not set(all_names).issubset(set(review.get("states", []))):
            blockers.append("Visual review must identify the compared states")
        if review.get("candidate_sha256") != final_hash:
            blockers.append("Visual review must identify the current candidate_sha256 from analysis provenance")
        if review.get("evidence_signature") and review["evidence_signature"] != evidence_signature({n: stats[n] for n in all_names}):
            blockers.append("Review evidence changed; prepare and inspect the current regions and compared states")

    face = regions[args.face_region]
    values = (lab(face, "L"), float(face["lab"]["percentiles"]["L"]["75"]),
              float(face["right_half_pct_gte_128"]))
    measures.append(f"{args.candidate} face L* P50/P75 and right-half share: {values[0]:.2f} / {values[1]:.2f} / {values[2]:.2f}%")
    measures.append("Face placement describes the samples; intended finish and scene openness require visual judgment")
    if face["samples"] < 128:
        cues.append(f"samples: only {face['samples']} analyzed face pixels; increase analysis resolution or judge face context without treating these percentiles as a representative complexion")
    finish = getattr(args, "finish_candidate", None)
    if not args.reference and args.face_finish in {"open", "very-open"}:
        if not finish:
            blockers.append("Identify --finish-candidate from a retained face-lightness comparison before accepting an open finish without a reference")
        else:
            other = stats[finish]
            if other["provenance"]["sha256"] == final_hash:
                blockers.append("Finish comparison must be a distinct rendered alternative")
            movement = max(abs(lab(other["regions"][args.face_region], "L") - lab(face, "L")),
                           abs(float(other["regions"][args.face_region]["lab"]["percentiles"]["L"]["75"])
                           - float(face["lab"]["percentiles"]["L"]["75"])))
            measures.append(f"finish comparison {finish}: face L* P50/P75 maximum difference {movement:.2f}")
            if movement < 1 and face["samples"] >= 128:
                blockers.append("Finish comparison barely changes ordinary face lightness; use the retained face-lightness trial, not a palette/sky-only variant")
            cues.append(f"finish: compare {args.candidate} with {finish} in whole-image and face/figure context; confirm the selected skin is luminous and shaped, extending an improving endpoint only while it visibly serves the brief")
    if not vitality:
        cues.append("vitality: no clean numeric lip/cheek sample; use the face-context comparison, never mix teeth into a sample")
    color_differences = []
    for name in limbs:
        if 'lab' not in regions[name]:
            continue
        differences = {axis: lab(face, axis) - lab(regions[name], axis)
                       for axis in ('L', 'a', 'b')}
        measures.append(f"{args.candidate} face minus {name} L*/a*/b*: " +
                        ' / '.join(f'{v:+.2f}' for v in differences.values()))
        if abs(differences['a']) > 4 or abs(differences['b']) > 6 or abs(differences['L']) > 12:
            cues.append(f"skin relationship: compare face/neck and {name} together in figure context; "
                        "distinguish diffuse cast or underlit limbs from motivated light and localized flush")
        color_differences.extend((name, axis, differences[axis]) for axis, limit in [('a', 4), ('b', 6)]
                                 if abs(differences[axis]) > limit)
    if color_differences and face["samples"] >= 128 and not args.reference:
        harmony = getattr(args, "harmony_candidate", None) or args.alternative_candidate
        if not harmony:
            blockers.append("Flagged face/limb color differences need --harmony-candidate or a relevant --alternative-candidate")
        else:
            other = stats[harmony]["regions"]
            differences = [abs(abs(delta) - abs(lab(other[args.face_region], axis) - lab(other[name], axis)))
                            for name, axis, delta in color_differences]
            if max(differences) < 1:
                blockers.append("Face/limb comparison barely changes their color relationship; retain the actual local color trial, not brightness alone")
    for name in highlights:
        near_white = regions[name]["highlight_pct_gte_245"]
        span = regions[name]["tonal_spans"]["robust_p95_minus_p05"]
        if near_white > 50 and span < 8:
            cues.append(f"highlights: {args.candidate} {name} remains {near_white:.1f}% near-white with span {span:.1f}; compare a visible upper-tone alternative at similar face lightness; source clipping does not choose its final placement")

    reviewed_darks = set()
    for before, after in zip(stages, stages[1:]):
        a, b = stats[before]["regions"], stats[after]["regions"]
        label = f"{before} -> {after}"
        face_delta = {axis: lab(b[args.face_region], axis) - lab(a[args.face_region], axis)
                      for axis in ("L", "a", "b", "chroma")}
        subject_delta = p50(b[args.subject_region]) - p50(a[args.subject_region])
        env_delta = p50(b[args.environment_region]) - p50(a[args.environment_region])
        measures.append(label + " face delta L*/a*/b*/C*: " + " / ".join(f"{v:+.2f}" for v in face_delta.values())
                        + f"; subject/environment delta P50 {subject_delta:+.2f}/{env_delta:+.2f}")
        if env_delta - subject_delta > 5:
            cues.append(f"hierarchy: {label} environment advances {env_delta-subject_delta:.1f} more than subject; inspect whether attention moved away from the face")
        for name in darks:
            low_delta = float(b[name]["luma_percentiles"]["5"]) - float(a[name]["luma_percentiles"]["5"])
            middle_delta = p50(b[name]) - p50(a[name])
            measures.append(f"{label} {name}: delta P05/P50 {low_delta:+.2f}/{middle_delta:+.2f}; current P50 {p50(b[name]):.2f}")
            for direction, cue in dark_material_cues(a[name], b[name], label, name):
                reviewed_darks.add((name, direction))
                cues.append(cue)
        for name in competitors:
            d = p50(b[name]) - p50(a[name])
            if d > 5 or d - subject_delta > 5:
                cues.append(f"hierarchy: {label} {name} P50 moved {d:+.1f}; judge its area, color and prominence in the whole frame")
        for name in vitality:
            saturation_delta = b[name]["saturation_mean_pct"] - a[name]["saturation_mean_pct"]
            if "lab" in a[name] and "lab" in b[name]:
                red_delta = (lab(b[name], "a") - lab(b[args.face_region], "a")) - (lab(a[name], "a") - lab(a[args.face_region], "a"))
                chroma_delta = lab(b[name], "chroma") - lab(a[name], "chroma")
                measures.append(f"{label} {name}: delta red separation {red_delta:+.2f}; delta chroma {chroma_delta:+.2f}; delta saturation {saturation_delta:+.2f} pp")
                if red_delta < -1.5 or chroma_delta < -3 or saturation_delta < -5:
                    cues.append(f"vitality: {label} weakens {name}; confirm cast cleanup has not flattened healthy lip/cheek color")
            elif saturation_delta < -5:
                cues.append(f"vitality: {label} {name} saturation falls {saturation_delta:.1f} pp; inspect context or measure its Lab relationship")
        for name in highlights:
            delta_near_white = b[name]["highlight_pct_gte_245"] - a[name]["highlight_pct_gte_245"]
            span_a = a[name]["tonal_spans"]["robust_p95_minus_p05"]
            span_b = b[name]["tonal_spans"]["robust_p95_minus_p05"]
            if delta_near_white > 3 or (span_a > 8 and span_b < 0.7 * span_a):
                cues.append(f"highlights: {label} {name} near-white share {delta_near_white:+.1f} pp, span {span_a:.1f}->{span_b:.1f}; compare bright-area variation and color in a relevant alternative, including below clipping")
        global_delta = stats[after]["global"]["highlight_pct_gte_245"] - stats[before]["global"]["highlight_pct_gte_245"]
        if global_delta > 3:
            cues.append(f"highlights: {label} whole-frame near-white area grows {global_delta:.1f} pp; verify bright diffuse material/sky coverage")

    # Catch cumulative lifts and crushing without imposing an absolute black level.
    technical = stats[args.technical_parent]["regions"]
    for name in darks:
        label = f"cumulative {args.technical_parent} -> {args.candidate}"
        for direction, cue in dark_material_cues(technical[name], regions[name], label, name):
            if (name, direction) not in reviewed_darks:
                cues.append(cue)

    # Retain a direct regression to the accepted skin parent even if several
    # small later changes would hide accumulated spill in adjacent comparisons.
    baseline = args.skin_parent or args.reference
    anchor = stats[baseline]["regions"] if baseline else None
    for axis in (("a", "b") if anchor is not None else ()):
        delta = lab(face, axis) - lab(anchor[args.face_region], axis)
        corroboration = []
        for name in limbs:
            if "lab" in regions[name] and "lab" in anchor.get(name, {}):
                d = lab(regions[name], axis) - lab(anchor[name], axis)
                if abs(d) >= 0.75 and d * delta > 0:
                    corroboration.append(f"{name} {d:+.2f}")
        if abs(delta) >= 1.5 and corroboration:
            cues.append(f"skin: {args.candidate} versus {baseline} delta {axis}* {delta:+.2f}, " + ", ".join(corroboration) + "; compare face and limbs in context; retain only motivated light/cleanup, not diffuse spill")
    cues = list(dict.fromkeys(cues))
    roles = ["whole", "comparison", "figure", "detail"]
    if any(c.startswith("samples:") for c in cues):
        roles.append("samples")
    if review is not None or not args.report_only:
        blockers.extend(check_review(review, args.review.parent if args.review else args.stats.parent, cues, roles))
    return blockers, cues, measures


def relative_path(base, raw):
    path = Path(raw).expanduser()
    return path if path.is_absolute() else base / path


def dark_material_cues(before, after, label, name):
    low = float(after["luma_percentiles"]["5"]) - float(before["luma_percentiles"]["5"])
    middle = p50(after) - p50(before)
    span_a = before["tonal_spans"]["robust_p95_minus_p05"]
    span_b = after["tonal_spans"]["robust_p95_minus_p05"]
    if low > 5 and middle > 8:
        yield "lift", (f"dark material: {label} lifts {name} P05/P50 {low:+.1f}/{middle:+.1f}; "
                       "compare density and detail at similar face lightness; trace the response if washed gray")
    if middle < -2 and span_a > 4 and span_b < 0.75 * span_a:
        yield "crush", (f"dark material: {label} lowers {name} P50 {middle:+.1f} and narrows span "
                        f"{span_a:.1f}->{span_b:.1f}; compare folds/strands and facial shadow transitions "
                        "with a gentler response at similar face lightness; density alone is not retained shape")


def evaluate_batch(args):
    manifest = json.loads(args.batch.read_text(encoding="utf-8"))
    base = args.batch.parent
    records = manifest.get("images", [])
    if len(records) < 2:
        raise ValueError("A set needs at least two images; use --stats for one image")
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids) or manifest.get("anchor") not in ids:
        raise ValueError("Use unique image ids and an anchor from that set")
    blockers, cues, measures, loaded = [], [], [], {}
    preparing = getattr(args, "prepare_reviews", False)
    options = ("technical_parent", "tonal_parent", "skin_parent", "grade_parent",
               "candidate", "alternative_candidate", "finish_candidate", "harmony_candidate", "reference", "face_finish",
               "capture_light", "face_region", "subject_region", "environment_region",
               "limb_region", "vitality_region", "competitor_region",
               "highlight_region", "dark_region")
    for row in records:
        current = copy.copy(args)
        for key in options:
            if key in row:
                setattr(current, key, row[key])
        current.stats = relative_path(base, row["stats"])
        current.candidate = row.get("candidate", "final")
        if preparing and not row.get("review"):
            row["review"] = str(current.stats.with_name(current.stats.stem + "-review.json").resolve())
        current.review = relative_path(base, row["review"]) if row.get("review") else None
        stats = json.loads(current.stats.read_text(encoding="utf-8"))
        review = (json.loads(current.review.read_text(encoding="utf-8"))
                  if current.review and current.review.is_file() else None)
        errors, image_cues, values = evaluate(current, stats, None if preparing else review)
        if preparing:
            review = prepare_image_review(current, stats, image_cues)
            errors.extend(check_review(review, current.review.parent, image_cues,
                          ["whole", "comparison", "figure", "detail"]
                          + (["samples"] if any(c.startswith("samples:") for c in image_cues) else [])))
        blockers.extend(f"{row['id']}: {e}" for e in errors)
        measures.extend(f"{row['id']}: {m}" for m in values)
        # Preserve per-image ids for resolving them in that image's review.
        measures.extend(f"{row['id']} cue {cue_id(c)}: {c}" for c in image_cues)
        loaded[row["id"]] = (current, stats[current.candidate])
    anchor_id = manifest["anchor"]
    anchor_args, anchor_image = loaded[anchor_id]
    shared = manifest.get("shared_regions", [n for n in anchor_image["regions"] if n.startswith("shared_")])
    anchor_face = anchor_image["regions"][anchor_args.face_region]
    for name in shared:
        if name not in anchor_image["regions"]:
            raise ValueError(f"Anchor lacks shared region {name}")
    for image_id, (current, item) in loaded.items():
        if image_id == anchor_id:
            continue
        face = item["regions"][current.face_region]
        delta = {axis: lab(face, axis) - lab(anchor_face, axis) for axis in ("L", "a", "b")}
        measures.append(f"set {image_id} versus {anchor_id} face L*/a*/b*: " + " / ".join(f"{v:+.2f}" for v in delta.values()))
        if abs(delta["a"]) > 3 or abs(delta["b"]) > 4 or abs(delta["L"]) > 8:
            cues.append(f"set skin: {image_id} differs from {anchor_id}; inspect complexion, light and vitality together, not equal medians")
        for name in shared:
            if name not in item["regions"]:
                continue  # A recurring material need not appear in every photograph.
            a, b = anchor_image["regions"][name], item["regions"][name]
            ah, bh = a["hsv_mean"][0], b["hsv_mean"][0]
            hue = None if ah is None or bh is None else (bh - ah + 180) % 360 - 180
            saturation = b["saturation_mean_pct"] - a["saturation_mean_pct"]
            measures.append(f"set {image_id} {name}: hue delta {hue}; saturation delta {saturation:+.2f} pp; luma P50 delta {p50(b)-p50(a):+.2f}")
            reliable_hue = a.get("hue_confidence") != "low" and b.get("hue_confidence") != "low"
            if (reliable_hue and hue is not None and abs(hue) > 12) or abs(saturation) > 10:
                cues.append(f"set material: {image_id} {name} differs from {anchor_id}; check palette identity versus illumination/reflection")
    if preparing and not manifest.get("set_review"):
        manifest["set_review"] = args.batch.stem + "-review.json"
    set_path = relative_path(base, manifest["set_review"]) if manifest.get("set_review") else None
    review = json.loads(set_path.read_text(encoding="utf-8")) if set_path and set_path.is_file() else None
    expected = {name: item["provenance"]["sha256"] for name, (_, item) in loaded.items()}
    signature = evidence_signature({n: item for n, (_, item) in loaded.items()},
                                   {"anchor": anchor_id, "shared_regions": shared})
    if preparing:
        review = prepare_review(set_path, {"images": expected},
                                signature,
                                cues, ["whole", "figure"] + (["materials"] if shared else []))
        args.batch.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if review is not None or not args.report_only:
        blockers.extend(check_review(review, set_path.parent if set_path else base, cues,
                                     ["whole", "figure"] + (["materials"] if shared else [])))
        if review and review.get("images") != expected:
            blockers.append("Set review must map every image id to its current candidate SHA-256")
        if review and review.get("evidence_signature") and review["evidence_signature"] != signature:
            blockers.append("Set comparison changed; inspect current regions and anchor")
    return blockers, cues, measures, review


def main():
    args = parse_args()
    if args.batch:
        blockers, cues, measures, review = evaluate_batch(args)
    else:
        stats = json.loads(args.stats.read_text(encoding="utf-8"))
        review = (json.loads(args.review.read_text(encoding="utf-8"))
                  if args.review and args.review.is_file() else None)
        if args.prepare_reviews:
            _, cues, _ = evaluate(args, stats, None)
            review = prepare_image_review(args, stats, cues)
        blockers, cues, measures = evaluate(args, stats, review)
    lines = ["# Sweet-portrait review", "",
             (f"Set: {args.batch}" if args.batch else
              f"Candidate: {args.candidate}; alternative: {args.alternative_candidate or 'not selected'}"),
             f"Finish: {args.face_finish}; capture: {args.capture_light}",
             "", "## Stage evidence", "", *[f"- {m}" for m in measures],
             "", "## Review cues", "", *([f"- {cue_id(c)}: {c}" for c in cues] or ["- None."]),
             "", "## Visual decision", ""]
    decision = (review or {}).get("decision", {})
    lines.append(f"{decision.get('status', 'pending')}: {decision.get('note', 'Use the cues to choose the next visual comparison.')}")
    lines += ["", "## Evidence status", ""]
    lines += [f"- BLOCK: {b}" for b in blockers] or ["- No evidence errors detected."]
    lines += ["", ("Diagnostic only; no final visual decision is implied." if args.report_only
                     else "Evidence and declared decision checked; aesthetics depend on the linked visual review."), ""]
    rendered = "\n".join(lines)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if args.report_only or not blockers else 2


if __name__ == "__main__":
    raise SystemExit(main())
