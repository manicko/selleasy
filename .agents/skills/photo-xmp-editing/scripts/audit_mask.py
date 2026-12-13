#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.26", "scipy>=1.11", "pillow>=10", "tifffile>=2024.1"]
# ///
"""Locate mask holes/notches and check verified inclusion/exclusion regions.

Topology cues are not semantic errors or an aesthetic pass. This tool never
edits masks. Select TIFF pages by their exact module PageName.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw
import tifffile
from photo_review_io import load_regions, sha256
from build_region_review_board import (parse_candidates, load_review_image,
                                      region_bounds, write_native_tiles)


def read_mask(path, page_name):
    if path.suffix.lower() in {'.tif', '.tiff'}:
        with tifffile.TiffFile(path) as tif:
            names = [p.tags['PageName'].value if 'PageName' in p.tags else '' for p in tif.pages]
            matches = [i for i, name in enumerate(names) if page_name and name == page_name]
            if len(matches) != 1:
                raise ValueError(f'Choose an exact unique --page-name from {names}')
            array = tif.pages[matches[0]].asarray()
    else:
        if page_name:
            raise ValueError('--page-name is only used with TIFF')
        array = np.asarray(Image.open(path))
    if array.ndim == 3:
        if array.shape[2] < 3 or not np.array_equal(array[..., 0], array[..., 1]) or not np.array_equal(array[..., 0], array[..., 2]):
            raise ValueError('Expected a grayscale mask, not an image or colored overlay')
        array = array[..., 0]
    if array.ndim != 2:
        raise ValueError('Expected a two-dimensional mask')
    if np.issubdtype(array.dtype, np.integer):
        array = array.astype(np.float32) / np.iinfo(array.dtype).max
    else:
        array = array.astype(np.float32)
    if not np.isfinite(array).all() or array.min() < 0 or array.max() > 1:
        raise ValueError('Mask weights must be finite in [0,1]')
    return array


def region_weights(alpha, spec):
    h, w = alpha.shape
    mask = Image.new('1', (w, h)); draw = ImageDraw.Draw(mask)
    for item in spec['items']:
        if spec['kind'] == 'rects':
            x0, y0, x1, y1 = item
        else:
            cx, cy, rx, ry = item; x0, y0, x1, y1 = cx-rx, cy-ry, cx+rx, cy+ry
        box = (max(0, round(x0*w)), max(0, round(y0*h)), min(w-1, round(x1*w)-1), min(h-1, round(y1*h)-1))
        if box[2] < box[0] or box[3] < box[1]:
            raise ValueError('A required region has no pixels')
        (draw.rectangle if spec['kind'] == 'rects' else draw.ellipse)(box, fill=1)
    return alpha[np.asarray(mask, dtype=bool)]


def topology_cues(alpha, max_edge, radius, min_area):
    h, w = alpha.shape; scale = min(1., max_edge/max(h, w))
    size = (max(1, round(w*scale)), max(1, round(h*scale)))
    small = np.asarray(Image.fromarray(alpha).resize(size, Image.Resampling.BILINEAR))
    selected = small >= .5
    holes = ndi.binary_fill_holes(selected) & ~selected
    padded = np.pad(selected, radius, mode='edge')
    yy, xx = np.mgrid[-radius:radius+1, -radius:radius+1]
    closed = ndi.binary_closing(padded, structure=xx*xx+yy*yy <= radius*radius)
    notches = closed[radius:-radius, radius:-radius] & ~selected & ~holes
    cues = []
    for kind, pixels in [('interior-hole', holes), ('contour-notch', notches)]:
        labels, _ = ndi.label(pixels)
        areas = np.bincount(labels.ravel())
        for index, slices in enumerate(ndi.find_objects(labels), 1):
            if slices is None or areas[index] < min_area:
                continue
            ys, xs = slices
            box = [int(xs.start*w/size[0]), int(ys.start*h/size[1]), min(w, int(np.ceil(xs.stop*w/size[0]))), min(h, int(np.ceil(ys.stop*h/size[1])))]
            cues.append({'kind': kind, 'box': box, 'analysis_pixels': int(areas[index])})
    return sorted(cues, key=lambda c:c['analysis_pixels'], reverse=True), size


def cues_on_surfaces(cues, regions, names, size):
    """Scope cue routing by whole-surface bounds, without claiming semantic coverage."""
    w, h = size
    boxes = [(name, [v * (w if i % 2 == 0 else h) for i, v in
                    enumerate(region_bounds(regions[name], 0))]) for name in names]
    selected = []
    for cue in cues:
        x0, y0, x1, y1 = cue['box']
        hits = [name for name, (a, b, c, d) in boxes
                if x0 < c and x1 > a and y0 < d and y1 > b]
        if hits:
            selected.append({**cue, 'surfaces': hits})
    return selected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mask', type=Path, required=True)
    p.add_argument('--page-name')
    p.add_argument('--regions', type=Path)
    p.add_argument('--surface', action='append', default=[],
                   help='Whole edited surface to route cues and review at native scale; not a coverage assertion')
    p.add_argument('--image', action='append', default=[], metavar='NAME=PATH',
                   help='Aligned full-size parent/final to show beside mask; repeat as needed')
    p.add_argument('--review-dir', type=Path,
                   help='New directory of native surface tiles, including the actual mask')
    p.add_argument('--include', action='append', default=[], help='Verified opaque interior expected to receive the adjustment')
    p.add_argument('--exclude', action='append', default=[], help='Verified background/gap expected to remain unselected')
    p.add_argument('--weight', type=float, default=.9, help='Included pixels require this weight; excluded pixels use 1-weight')
    p.add_argument('--required-fraction', type=float, default=.98)
    p.add_argument('--max-edge', type=int, default=2000)
    p.add_argument('--notch-radius', type=int, default=10, help='Closing radius in analysis pixels; cue only')
    p.add_argument('--min-area', type=int, default=4, help='Minimum cue area in analysis pixels')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(); started = time.monotonic()
    if not .5 < args.weight <= 1 or not 0 < args.required_fraction <= 1 or min(args.max_edge, args.notch_radius, args.min_area) < 1:
        p.error('Invalid thresholds or analysis size')
    alpha = read_mask(args.mask, args.page_name); h, w = alpha.shape
    regions = load_regions(args.regions)
    for name in args.surface:
        if name not in regions:
            p.error(f'Unknown surface region {name}')
    if args.review_dir and (not args.image or not args.surface):
        p.error('--review-dir needs --image and --surface regions')
    checks = []
    for expected, names in [('include', args.include), ('exclude', args.exclude)]:
        for name in names:
            if name not in regions:
                p.error(f'Unknown required region {name}')
            values = region_weights(alpha, regions[name])
            fraction = float(np.mean(values >= args.weight if expected == 'include' else values <= 1-args.weight))
            checks.append({'region':name, 'expected':expected, 'fraction':fraction, 'mean_weight':float(values.mean()), 'passed':fraction >= args.required_fraction})
    cues, size = topology_cues(alpha, args.max_edge, args.notch_radius, args.min_area)
    total_cues = len(cues)
    if args.surface:
        cues = cues_on_surfaces(cues, regions, args.surface, (w, h))
    if args.review_dir:
        images, key = [], {}
        for name, path in parse_candidates(args.image):
            im, metadata = load_review_image(path)
            if im.size != (w, h):
                p.error('Review images must match the full-resolution mask geometry')
            images.append((name, im)); key[name] = metadata
        mask_image = Image.fromarray(np.rint(alpha * 255).astype(np.uint8)).convert('RGB')
        images.append(('mask weight', mask_image))
        key['mask weight'] = {'path': str(args.mask.resolve()), 'page_name': args.page_name}
        write_native_tiles(images, regions, args.surface, args.review_dir, 512, 48, .03, key)
    report = {'mask':str(args.mask.resolve()), 'sha256':sha256(args.mask), 'page_name':args.page_name, 'size':[w,h],
              'analysis_size':list(size), 'settings':{'weight':args.weight,'required_fraction':args.required_fraction,'notch_radius':args.notch_radius,'min_area':args.min_area},
              'checks':checks, 'assertions_passed':all(c['passed'] for c in checks) if checks else None,
              'cues':cues, 'total_cues':total_cues, 'surfaces':args.surface,
              'native_review':str(args.review_dir.resolve()) if args.review_dir else None,
              'interpretation':'Cues need semantic review; absence of cues does not certify coverage or natural rendering.',
              'elapsed_seconds':round(time.monotonic()-started,3)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10))
    cue_regions = {}
    for i,cue in enumerate(cues):
        x0,y0,x1,y1 = cue['box']; margin = max(24,int(max(x1-x0,y1-y0)*.3))
        cue_regions[f'cue-{i+1:02d}-{cue["kind"]}'] = {'kind':'rects','items':[[max(0,x0-margin)/w,max(0,y0-margin)/h,min(w,x1+margin)/w,min(h,y1+margin)/h]]}
    args.output.with_suffix('.regions.json').write_text(json.dumps(cue_regions,indent=2)+chr(10))
    print(json.dumps({'checks':checks,'cue_count':len(cues),'output':str(args.output),'elapsed_seconds':report['elapsed_seconds']}))
    return 2 if any(not c['passed'] for c in checks) else 0


if __name__ == '__main__':
    raise SystemExit(main())
