# Sweet-portrait comparison and acceptance

Use when a sweet-portrait endpoint is uncertain or detailed acceptance evidence
is needed. Routine visual acceptance is covered by the main skill; neither this
reference nor the sweet-portrait profile requires an audit by default. Controls
belong in
[skin-tone-optimization.md](skin-tone-optimization.md) and
[tonal-hierarchy.md](tonal-hierarchy.md); set matching belongs in
[creative-color-grading.md](creative-color-grading.md#develop-a-coherent-set).

## Keep evidence at the decision point

Retain the current render before changing accepted skin or materials. Technical,
tonal, skin and grade are roles; unchanged roles may share one render. Do not
export every role or invent missing parents afterward. Compare a later grade
with retained accepted skin or an approved reference when available. If
source is the only earlier state, identify it honestly; its defects are not
targets. A set anchor complements each photograph's before/after evidence.

Start with the full photograph and a useful face/figure view. If measurement
will resolve a specific doubt, place only its relevant regions through
[region-design.md](region-design.md). Measure ordinary face and important visible
limbs separately when comparing them; inspect lips/cheeks for red/orange changes.
Tiny faces need contextual judgment or larger analysis resolution, not a
complexion inferred from a few cheek pixels.

## Choose a complete photograph

The completed composition must convey the requested atmosphere without a
before/after explanation. Assess the person, light and palette first, then
face/figure relationships, changed materials and native detail. These conditions
must hold together: good scenery cannot excuse red skin, a pale face cannot
excuse gray limbs, and reproducibility cannot excuse a dull photograph.

Establish the intended skin finish visually before accepting it. An `open` or
`very-open` brief does not by itself require a brighter alternative. If ordinary
skin still looks dim, or the endpoint remains uncertain, compare the current
complete look with a visibly more open skin version, including important underlit
limbs where needed while preserving scene and material shape. Select for facial
planes, natural color, detail and the brief. If another material degrades first,
change control reach or response. Extend only while a visible deficiency and
useful headroom remain. A later regression pass cannot rescue an underlit parent.

For another disputed endpoint, compare a credible alternative on that limiting
relationship while retaining successful ones. A sky-only alternative cannot
settle face luminosity; brighter gray limbs do not test skin-color harmony.
Compare complete looks rather than a polished final against an unfinished test.
Use anonymous labels or reverse order for close choices. Brighter, less saturated
and more strongly graded are not inherently better. Keep the set anchor visible.

## Optional strict audit

Use this workflow when the user requests documented portrait acceptance, or
tracing several processing states is necessary to resolve a persistent regression.
A routine portrait, batch, or isolated numerical cue does not activate it. For a
single diagnostic question, analyze the relevant regions and return to visual
review; `--report-only` can also expose cues without requiring the strict workflow.

The existing `audit_sweet_portrait.py` is an evidence-completeness checker. A
strict pass requires verified samples, retained baselines, applicable alternatives
and review JSON. In particular, `open`/`very-open` without a measured approved
reference requires a face-lightness pair; some face/limb cues require a color
comparison. Choose this cost deliberately. Do not invent states or recolor an
already successful result just to populate records. Diagnostic output is not a
strict pass and missing audit artifacts alone are not photographic defects.
If a strict audit is part of the requested delivery, complete it and resolve its
blockers; do not silently downgrade it to visual-only acceptance.

### Diagnose once and resolve findings

Analyze existing renders and verified regions. Use `--no-plots` after the map
has been inspected; additional plots are unnecessary for unchanged geometry.

```bash
uv run "$PHOTO_XMP_SKILL_DIR/scripts/analyze_photo.py" \
  --source previews/technical.jpg \
  --candidate skin=previews/skin.jpg --candidate final=previews/final.jpg \
  --candidate finish=previews/skin-light-alternative.jpg \
  --parent final=skin --regions analysis/regions.json \
  --skin-region ordinary_face_skin --skin-region arms --skin-region legs \
  --no-plots --output-dir analysis/final
uv run "$PHOTO_XMP_SKILL_DIR/scripts/audit_sweet_portrait.py" \
  --stats analysis/final/stats.json --candidate final --skin-parent skin \
  --finish-candidate finish --face-finish open \
  --report-only --output analysis/final/audit.md
```

Use actual state/region names and omit absent materials. `--reference reference`
uses an analyzed approved reference with separately placed regions. Retained
tonal/grade parents and relevant alternatives can also be supplied.
For `open`/`very-open` without that reference, `--finish-candidate` identifies the
retained complete face-lightness alternative. It may share the existing
`--alternative-candidate`; no extra export is needed when that comparison
already establishes the endpoint. The audit flags a negligible measured face
difference, but a numeric difference alone does not prove a useful alternative.
For flagged face/limb color differences without an approved reference, provide
`--harmony-candidate` (or reuse `--alternative-candidate`) from the actual
local-color comparison described in the skin guide. The chosen final may be
the corrected member and the comparison its earlier state. The batch key is
`harmony_candidate`. The audit checks a meaningful relationship change, not a
universal skin-color target. Judge the whole figure, keeping a successful
region stable while correcting a visibly deficient one.
Do not use mixed or tiny samples to justify either a cast or its correction.

Numeric cues are questions, not aesthetic scores. A strict audit remains
incomplete until its cues are resolved. Inspect the affected material in context;
repair its cause or explain the visible light/material reason for retaining it.
Do not suppress a cue by
dropping a region, omitting an existing baseline or relabeling a flawed state as
accepted. Confirmed artifacts, diffuse casts, lost vitality and incoherent set
members stay in revision. One observation can resolve several related cues.
An explanation resolves a statistical false alarm, not a visible defect. A
face/limb or set discrepancy needs its own affected-image comparison before
being retained as an illumination difference. Reuse an existing alternative if
it visibly tests that relationship; otherwise render the correction. For color
or tonal-shape comparisons keep intended face lightness similar; for an underlit
face, change that lightness while protecting the scene. If the frame still looks
harsh, lifeless or inconsistent, it stays in revision. Retain a tradeoff only
after seeing why its correction harms a more important requested quality; source
lighting, improvement from a worse state, or a passing script is not that evidence.

Reuse unchanged images, statistics and decisions. Update affected evidence after
a render changes. Inspect consequential masks during development through the
masking guide, before final export; avoid repeated full-resolution render rounds.

### Record decisions as they happen

Prepare the compact review records when the first complete candidates have
been measured, then fill them while viewing the relevant comparisons. Do not
defer all observations to packaging. `--prepare-reviews` creates pending drafts
with current hashes, states and cue groups; it never approves them. It retains
unchanged decisions and reopens them when the candidate changes. It also fills
missing review paths in a batch manifest.

```bash
uv run "$PHOTO_XMP_SKILL_DIR/scripts/audit_sweet_portrait.py" \
  --batch analysis/set.json --prepare-reviews --output analysis/set-audit.md
```

For one image use `--stats`, `--candidate`, `--skin-parent` and `--review` instead
of `--batch`. Fill artifact paths and one concrete sentence per related finding
group; no narrative per cue ID is needed. Run the final check after native-detail
and any requested reproduction checks. Reuse the reviewed maps and boards;
update changed images, not the whole set. New plots, new folders and another report do not
strengthen an unchanged observation.

Each image links the inspected whole frame, relevant comparison, face/figure
context and native detail. One board can serve several roles when it actually
shows them. Add sample-placement evidence when sampling is flagged. For example:

```json
{
  "states": ["source", "skin", "final"],
  "candidate_sha256": "copy the final image hash from stats provenance",
  "artifacts": {
    "whole": "final-preview.jpg",
    "comparison": "skin-final-comparison.jpg",
    "figure": "face-and-figure.jpg",
    "detail": "native-details.png",
    "samples": "reviewed-sample-map.jpg"
  },
  "findings": [
    {
      "cues": ["ID printed by audit"],
      "status": "explained",
      "artifacts": ["figure", "comparison"],
      "note": "Describe what the affected material shows and why the retained difference serves the light and brief."
    }
  ],
  "decision": {
    "status": "accept",
    "note": "Describe the chosen complete look, retained qualities and meaningful tradeoff."
  }
}
```

Use `resolved` for a verified repair, `explained` for a justified retained
difference and `revise` for unfinished work. Record visible defects even without
numeric cues; their `cues` list can be empty. Generic assurances about values do
not resolve a finding. Paths are relative to the review JSON. Use cue IDs from
the current report, not an earlier candidate.

For one photograph, rerun the audit with `--review analysis/final/review.json`
and without `--report-only`. For a set, reuse the per-image stats/reviews in one
manifest:

```json
{
  "anchor": "portrait-a",
  "shared_regions": ["shared_painted_structure"],
  "images": [
    {"id": "portrait-a", "stats": "a/stats.json", "review": "a/review.json", "candidate": "final", "skin_parent": "skin", "finish_candidate": "finish"},
    {"id": "portrait-b", "stats": "b/stats.json", "review": "b/review.json", "candidate": "final", "skin_parent": "skin", "finish_candidate": "finish"}
  ],
  "set_review": "set-review.json"
}
```

Place shared regions separately and omit materials absent from a frame. Set
review uses the same findings/decision format, maps every image id to its current
candidate hash in `images` (for example, `{"portrait-a": "sha256…", "portrait-b": "sha256…"}`),
and links `whole` (set overview), `figure` (face/figure strip) and `materials`
when recurring materials define the set. The anchor is a chosen look, not a
universal complexion target; explain legitimate illumination differences.

```bash
uv run "$PHOTO_XMP_SKILL_DIR/scripts/audit_sweet_portrait.py" \
  --batch analysis/set.json --report-only --output analysis/set-audit.md
# Inspect and resolve new set cues in set-review.json, then:
uv run "$PHOTO_XMP_SKILL_DIR/scripts/audit_sweet_portrait.py" \
  --batch analysis/set.json --output analysis/set-audit.md
```

Run the final check before packaging and resolve its nonzero result. It checks
current evidence, declared findings and regression; it cannot see whether an
observation is honest or aesthetically sound. The agent must look at the images
and reject an unattractive result. Complete the main workflow's XMP validation
and native export checks, reusing accepted output. A strict portrait audit does
not itself require a duplicate render for pixel equality. After the last accepted
image change, finish from the retained evidence rather than restarting the review.
