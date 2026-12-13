"""Local duplicate candidates, contact sheet, and confirmed photo selection."""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


FORMATS = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.bmp', '.avif'}
OTHER_PHOTO_FORMATS = {'.heic', '.heif', '.raw', '.dng', '.cr2', '.cr3', '.nef', '.arw', '.raf', '.orf', '.rw2', '.gif'}
WEIGHTS = {'sharpness': 30, 'composition': 25, 'exposure': 20,
           'information': 10, 'color': 10, 'artifacts': 5}
DEFAULTS = {'phash': 16, 'dhash': 13, 'ssim': 0.58, 'margin': 3}
RESAMPLE = Image.Resampling.LANCZOS
DCT = np.cos(np.pi / 32 * np.arange(8)[:, None] * (np.arange(32) + 0.5))


def write_json(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def digest(path):
    with path.open('rb') as image:
        return hashlib.file_digest(image, 'sha256').hexdigest()


def normalized(image):
    gray = image.convert('L')
    samples = np.asarray(gray.resize((32, 32), RESAMPLE), dtype=float)
    dct = (DCT @ samples @ DCT.T).ravel()[1:]
    rows = np.asarray(gray.resize((9, 8), RESAMPLE))
    structural = np.asarray(gray.resize((40, 40), RESAMPLE), dtype=float) / 255
    return dct > np.median(dct), rows[:, 1:] > rows[:, :-1], structural


def block_ssim(x, y):
    x = x.reshape(8, 4, 8, 4).transpose(0, 2, 1, 3).reshape(-1, 16)
    y = y.reshape(8, 4, 8, 4).transpose(0, 2, 1, 3).reshape(-1, 16)
    mx, my = x.mean(axis=1), y.mean(axis=1)
    dx, dy = x - mx[:, None], y - my[:, None]
    ssim = ((2 * mx * my + 0.01**2) * (2 * (dx * dy).mean(axis=1) + 0.03**2) /
            ((mx**2 + my**2 + 0.01**2) * ((dx**2 + dy**2).mean(axis=1) + 0.03**2)))
    return float(ssim.mean())


def contact_sheet(tiles, destination):
    columns, width, height = 4, 296, 224
    try:
        font = ImageFont.truetype('arial.ttf', 13)
    except OSError:
        font = ImageFont.load_default(size=13)
    for offset in range(0, len(tiles), 48):
        page = tiles[offset:offset + 48]
        sheet = Image.new('RGB', (columns * width, ((len(page) + columns - 1) // columns) * height), '#ededed')
        draw = ImageDraw.Draw(sheet)
        for i, (thumb, label) in enumerate(page):
            x, y = (i % columns) * width, (i // columns) * height
            sheet.paste(thumb, (x + (width - thumb.width) // 2, y + (195 - thumb.height) // 2))
            draw.text((x + 7, y + 197), label, font=font, fill='black')
        sheet.save(destination / f'contact-{offset // 48 + 1:02}.jpg', quality=88)


def scan(source, output, thresholds, flat_only=False):
    files = [p for p in (source.iterdir() if flat_only else source.rglob('*')) if p.is_file()]
    unsupported = [p.relative_to(source).as_posix() for p in files if p.suffix.lower() in OTHER_PHOTO_FORMATS]
    if unsupported:
        raise ValueError(f'Unsupported originals require a separate local review: {", ".join(unsupported)}')
    paths = sorted((p for p in files if p.suffix.lower() in FORMATS),
                   key=lambda p: p.relative_to(source).as_posix().casefold())
    if not paths:
        raise ValueError(f'No supported originals under {source}')
    rows = [{'id': i, 'file': p.relative_to(source).as_posix(), 'sha256': digest(p)}
            for i, p in enumerate(paths, 1)]
    key = hashlib.sha256(json.dumps([2, rows, thresholds], sort_keys=True).encode()).hexdigest()
    folder = output / key[:16]
    cache = folder / 'duplicates.json'
    if cache.exists():
        saved = json.loads(cache.read_text(encoding='utf-8'))
        if all((folder / p).is_file() for p in saved['contact_sheets']):
            return folder, saved

    folder.mkdir(parents=True, exist_ok=True)
    images, tiles = [], []
    for row, path in zip(rows, paths):
        with Image.open(path) as original:
            oriented = ImageOps.exif_transpose(original).convert('RGB')
            images.append(normalized(oriented))
            oriented.thumbnail((280, 190), RESAMPLE)
            name = path.name if len(path.name) <= 32 else path.name[:29] + '...'
            tiles.append((oriented, f"{row['id']:03}   {name}"))

    accepted, ambiguous = {}, []
    for i, j in combinations(range(len(rows)), 2):
        pair = (i + 1, j + 1)
        if rows[i]['sha256'] == rows[j]['sha256']:
            accepted[pair] = {'ids': pair, 'type': 'exact'}
            continue
        pa, da, x = images[i]
        pb, db, y = images[j]
        phash, dhash = int(np.count_nonzero(pa != pb)), int(np.count_nonzero(da != db))
        if phash > thresholds['phash'] + thresholds['margin'] or dhash > thresholds['dhash'] + thresholds['margin']:
            continue
        # Compare central windows with bounded translations for modest reframing.
        ssim = max(block_ssim(x[4:36, 4:36], y[dy:dy + 32, dx:dx + 32])
                   for dy in range(0, 9, 2) for dx in range(0, 9, 2))
        metrics = {'ids': pair, 'type': 'near', 'phash': phash, 'dhash': dhash, 'ssim': round(ssim, 5)}
        if phash <= thresholds['phash'] and dhash <= thresholds['dhash'] and ssim >= thresholds['ssim']:
            accepted[pair] = metrics
        elif ssim >= thresholds['ssim'] - 0.05:
            ambiguous.append(metrics)

    # Require every pair within a group to satisfy the thresholds.
    groups = []
    for row in rows:
        i = row['id']
        for group in groups:
            if all((j, i) in accepted for j in group):
                group.append(i)
                break
        else:
            groups.append([i])
    groups = [g for g in groups if len(g) > 1]
    group_pairs = {pair for group in groups for pair in combinations(group, 2)}
    ambiguous.extend(measures for pair, measures in accepted.items() if pair not in group_pairs)
    contact_sheet(tiles, folder)
    result = {'scan_key': key, 'thresholds': thresholds, 'originals': rows,
              'contact_sheets': [f'contact-{i + 1:02}.jpg' for i in range((len(tiles) + 47) // 48)],
              'candidate_groups': groups, 'group_pairs': [accepted[p] for p in sorted(group_pairs)],
              'ambiguous_pairs': ambiguous,
              'tentative_count': len(rows) - sum(len(group) - 1 for group in groups)}
    write_json(cache, result)
    return folder, result


def product_metrics(path, box):
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError('Product box must be [left, top, right, bottom] in normalized oriented coordinates.')
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert('L')
        region = image.crop(tuple(round(v * d) for v, d in zip(box, (*image.size, *image.size))))
        region.thumbnail((512, 512), RESAMPLE)
        values = np.asarray(region, dtype=float)
    if min(values.shape) < 8:
        raise ValueError('Product region is too small to measure.')
    center = values[1:-1, 1:-1]
    laplace = values[:-2, 1:-1] + values[2:, 1:-1] + values[1:-1, :-2] + values[1:-1, 2:] - 4 * center
    flat = (np.abs(values[2:, 1:-1] - values[:-2, 1:-1]) < 5) & (np.abs(values[1:-1, 2:] - values[1:-1, :-2]) < 5)
    return {'laplacian_variance': round(float(laplace.var()), 3),
            'shadow_clip_fraction': round(float((values <= 3).mean()), 4),
            'highlight_clip_fraction': round(float((values >= 252).mean()), 4),
            'luma_5_95': np.percentile(values, [5, 95]).round(2).tolist(),
            'flat_area_noise_proxy': round(float(np.median(np.abs(laplace[flat]))), 3) if flat.any() else None}


def select(review, report, source):
    if review['scan_key'] != report['scan_key']:
        raise ValueError('Review belongs to a different source set or threshold configuration.')
    originals = {row['id']: row['file'] for row in report['originals']}
    ids = set(originals)
    groups = review['confirmed_groups']
    grouped = [i for g in groups for i in g]
    if not set(grouped) <= ids or len(grouped) != len(set(grouped)) or any(len(g) < 2 for g in groups):
        raise ValueError('Confirmed groups must be disjoint groups of known photo IDs.')
    option = review['option']
    ratings = review.get('ratings', {})
    scores = {}
    chosen = ids.copy()
    reasons = {i: 'Unique or ungrouped' for i in ids}
    if option == 1:
        for group in groups:
            for i in group:
                rating = ratings[str(i)]
                if set(rating) != set(WEIGHTS) or any(not 0 <= x <= 10 for x in rating.values()):
                    raise ValueError(f'Photo {i}: six scores from 0 to 10 required.')
                scores[i] = round(sum(rating[k] * w for k, w in WEIGHTS.items()) / 10, 2)
            best_score = max(scores[i] for i in group)
            tied = [i for i in group if best_score - scores[i] <= 2]
            best = max(tied, key=lambda i: (ratings[str(i)]['sharpness'], ratings[str(i)]['composition'],
                                           ratings[str(i)]['information'], scores[i], -i))
            for i in group:
                reasons[i] = ('Selected from confirmed group by PQS or detail tie-break'
                              if i == best else f'Functional duplicate of selected photo {best:03}')
                if i != best:
                    chosen.remove(i)
    elif option == 2:
        chosen = set(review['selected_ids'])
        if not chosen <= ids or not chosen or not (ids - set(grouped)) <= chosen:
            raise ValueError('Manual selection must preserve ungrouped originals and use known IDs.')
        if any(not (set(group) & chosen) for group in groups):
            raise ValueError('Manual selection must include at least one frame from each confirmed group.')
        reasons.update({i: ('Selected by user' if i in chosen else 'Excluded by user') for i in grouped})
    elif option == 3:
        reasons = dict.fromkeys(ids, 'Process all as requested by user')
    else:
        raise ValueError('Select option 1, 2, or 3 after user confirmation.')
    boxes = review.get('product_boxes', {})
    return {'scan_key': report['scan_key'], 'option': option, 'confirmed_groups': groups,
            'results': [{'id': i, 'file': originals[i], 'selected': i in chosen, 'reason': reasons[i],
                         'pqs': scores.get(i), 'ratings': ratings.get(str(i)),
                         'product_metrics': product_metrics(source / originals[i], boxes[str(i)]) if str(i) in boxes else None}
                        for i in sorted(ids)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--thresholds', type=Path, help='JSON overrides for phash, dhash, ssim, margin')
    parser.add_argument('--review', type=Path, help='Confirmed groups, selection option, and optional ratings after user approval')
    parser.add_argument('--regions', type=Path, help='JSON mapping photo IDs to normalized product boxes for local metrics before scoring')
    parser.add_argument('--flat-only', action='store_true', help='Only direct files; use for an explicitly selected flat listing')
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    input_root = (Path(__file__).resolve().parents[2] / 'data/input').resolve()
    if output.is_relative_to(source) or output.is_relative_to(input_root):
        parser.error('Write the work files outside the originals directory.')
    if source == input_root and not args.flat_only:
        parser.error('Select a listing subfolder, or explicitly use --flat-only for loose input photos.')
    overrides = json.loads(args.thresholds.read_text(encoding='utf-8-sig')) if args.thresholds else {}
    thresholds = DEFAULTS | overrides
    if (set(thresholds) != set(DEFAULTS) or not 0 <= thresholds['phash'] <= 63 or
            not 0 <= thresholds['dhash'] <= 64 or not 0 <= thresholds['ssim'] <= 1 or
            not 0 <= thresholds['margin'] <= 64):
        parser.error('Invalid threshold configuration.')
    folder, report = scan(source, output, thresholds, flat_only=args.flat_only)
    print(folder / 'duplicates.json')
    if args.regions:
        boxes = json.loads(args.regions.read_text(encoding='utf-8-sig'))
        names = {str(r['id']): r['file'] for r in report['originals']}
        metrics = {i: product_metrics(source / names[i], box) for i, box in boxes.items()}
        write_json(folder / 'metrics.json', metrics)
        print(folder / 'metrics.json')
    if args.review:
        review_text = args.review.read_text(encoding='utf-8-sig')
        review_key = hashlib.sha256(review_text.encode('utf-8')).hexdigest()
        selection_path = folder / 'selection.json'
        saved = json.loads(selection_path.read_text(encoding='utf-8')) if selection_path.exists() else {}
        if saved.get('review_key') != review_key:
            selection = select(json.loads(review_text), report, source)
            write_json(selection_path, selection | {'review_key': review_key})
        print(selection_path)


if __name__ == '__main__':
    main()
