# Translate style requests into editing briefs

Convert the user's words and the visible source into observable targets before
choosing XMP values. Style labels are directions, not presets.

## Compact brief

Record only the fields that matter:

```text
Intent / use:
Capture light and technical limits:
Brightness hierarchy and black/white anchors:
White balance and palette relationship:
Style intensity and viewing size:
Portrait profile / skin rendering:
Texture and local emphasis:
Must preserve / avoid:
```

Describe the color story as a relationship: dominant environment hue,
counterpoint, subject/background relationship, and neutral policy. For portraits,
name the profile rather than writing a vague adjective:

- **general portrait:** healthy, dimensional skin appropriate to the chosen
  light/style; no assumed whitening or histogram direction;
- **sweet portrait / 糖水人像:** clean naturally fair ordinary skin, localized
  healthy flush, and luminous facial planes with retained headroom;
  select this when the image and overall requested direction
  form a bright, clean, soft, refined portrait, even if the user does not name
  the category;
- another explicit treatment such as low-key, cinematic, muted, warm sunset, or
  cool blue-hour.

Infer the profile from the full request and photograph. Fresh, airy,
Japanese-inspired, romantic, clean, or commercial cues can support a
sweet-portrait reading when they accompany a person-led, luminous, polished-skin
direction; no one adjective is either mandatory or sufficient.

When capture context will help review a set, record `direct`, `soft`, `shade`,
`backlit`, or `mixed`; keep scene qualifiers such as ambient night, direct flash,
overcast, or green foliage separate. High-key is a developed finish (`very-open`
when explicitly requested), not a capture-light class. Note
clipping, deeply underexposed regions, noise, or poor spectrum, then choose
controls from the source histogram and semantic regions. For example, “bright
but not hazy” means opening intended midtones while preserving a dark anchor and
textured highlights, not applying a fixed exposure value.

## Common directions

These are starting interpretations; adapt them to the actual brief.

### Fresh / airy / Japanese-inspired

- Open, clean midtones; soft highlight roll-off; textured whites.
- Light surroundings can carry the airy feeling. Keep pale setting colors
  luminous where they support the composition; emphasize the person through
  the appropriate combination of light, color, focus and dark anchors.
- Gentle but real black anchors so softness does not become a gray veil.
- Clean palette with a few leading hues and restrained color noise. Retain
  enough material color for freshness; lower saturation is not a default goal.
- Skin follows the selected portrait profile. If the image and overall brief read
  as sweet portrait, use that profile; otherwise preserve believable skin without
  assumed whitening or brightness increase.

### Sweet portrait / 糖水人像

- Bright, readable person; clean open ordinary skin; localized lip/cheek
  vitality; retained face, hair, dark-clothing, and textured-white structure.
- Judge skin placement on verified ordinary-skin pixels, not the whole frame.
- Organize the setting into one or two motivated hue families while preserving
  the actual light direction, black placement, and falloff. Read
  [scene-adaptive-sweet-portrait.md](scene-adaptive-sweet-portrait.md) for the
  scene routes and [skin-tone-optimization.md](skin-tone-optimization.md) for
  skin/material decisions.

### Clean / commercial

- Neutralize unwanted casts, preserve accurate material color and edge clarity.
- Use local subject emphasis instead of flattening the entire scene.
- Commercial does not automatically mean white/fair skin; select the skin
  rendering from the brief.

### Cinematic or moody / low-key

- Establish motivated light and subject/background separation while preserving
  intentional darkness.
- Treat deliberate darkness according to the brief; open skin only as much as
  its intended rendering requires.
- Preserve skin plausibility under stronger environment grading.

### Vintage / film-like

- Decide whether the intended subtype is faded print, slide-like saturation,
  warm negative, cool stock, or general nostalgia.
- Shape color and contrast before adding grain or lifted blacks; retain enough
  local anchors to avoid accidental haze.

### Low saturation / muted

- Reduce selected chroma relationships rather than every color equally.
- Preserve skin, lips, and useful accents unless near-monochrome is requested.
- Retain luminance separation and credible black/white structure.

### Warm sunset / golden

- Preserve motivated warm light while preventing neutral shadows from turning
  uniformly orange.
- Keep skin distinct from the environment and protect red highlight channels.

### Cool / blue-hour

- Cool the environment while keeping skin intentionally plausible unless the
  user requests a fully cold portrait.
- Separate blue/cyan families so foliage, whites, and skin do not become one
  blanket cyan cast.

After establishing the brief, use
[creative-color-grading.md](creative-color-grading.md) for color-story and
intensity exploration.
