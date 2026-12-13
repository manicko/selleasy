"""SellEasy local BiRefNet inference. No cloud API and no changes to originals."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / '.selleasy' / 'rembg-models'
MODELS = {'birefnet-general': '7a35a0141cbbc80de11d9c9a28f52697',
          'birefnet-cod': 'f6d0d21ca89d287f17e7afe9f5fd3b45'}


def digest(path, algorithm='sha256'):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, algorithm).hexdigest()


def configure():
    # rembg 2.0.91 gives U2NET_HOME precedence; keep both local to this project.
    os.environ['REMBG_HOME'] = os.environ['U2NET_HOME'] = str(CACHE)
    os.environ.pop('MODEL_CHECKSUM_DISABLED', None)
    os.environ.setdefault('OMP_NUM_THREADS', '4')
    CACHE.mkdir(parents=True, exist_ok=True)


def check_runtime():
    configure()
    import onnxruntime as ort
    from rembg.sessions import sessions
    from PIL import ImageCms  # verify color management backend
    expected = {}
    for line in (ROOT / 'dependencies/background.txt').read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.startswith('#'):
            package, wanted = line.split('==', 1)
            expected[package.split('[')[0]] = wanted
    for package, wanted in expected.items():
        if version(package) != wanted:
            raise RuntimeError(f'{package}: expected {wanted}, got {version(package)}')
    if 'CPUExecutionProvider' not in ort.get_available_providers():
        raise RuntimeError('ONNX CPU provider unavailable')
    for model in MODELS:
        if model not in sessions:
            raise RuntimeError(f'Missing rembg model: {model}')
    print(json.dumps({'runtime': expected, 'provider': 'CPUExecutionProvider'}), flush=True)


def model_file(model, download=False):
    from rembg.sessions import sessions
    cls = sessions[model]
    path = cls.resolve_existing(model + '.onnx')
    if path is None and download:
        print(f'Preparing {model} (model download may be large)...', flush=True)
        path = cls.download_models()
    if path is None:
        raise RuntimeError(f'Model {model} not cached; run install.cmd')
    path = Path(path).resolve()
    if not path.is_relative_to(CACHE.resolve()):
        raise RuntimeError(f'Unexpected model location: {path}')
    if digest(path, 'md5') != MODELS[model]:
        raise RuntimeError(f'Model checksum mismatch: {path}. Move this file aside and rerun install.cmd.')
    return path


def open_session(model):
    from rembg import new_session
    path = model_file(model)
    session = new_session(model, providers=['CPUExecutionProvider'])
    return session, path


def load_rgb(path):
    from PIL import Image, ImageCms, ImageOps
    with Image.open(path) as original:
        if getattr(original, 'n_frames', 1) != 1:
            raise ValueError('Use a single-frame developed image')
        image = ImageOps.exif_transpose(original)
        if 'A' in image.getbands() or 'transparency' in image.info:
            if image.convert('RGBA').getchannel('A').getextrema() != (255, 255):
                raise ValueError('Use the opaque developed image before background removal')
        profile = image.info.get('icc_profile')
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
        if profile:
            # Keep CMYK mode for ICC conversion; RGBA needs conversion to RGB.
            if image.mode not in ('RGB', 'CMYK', 'L', 'LAB'):
                image = image.convert('RGB')
            image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), srgb, outputMode='RGB')
        elif image.mode == 'CMYK':
            raise ValueError('Unprofiled CMYK is ambiguous; render an sRGB working image first')
        else:
            image = image.convert('RGB')
        image.info.clear()  # do not propagate stale EXIF orientation or private metadata
        return image, srgb.tobytes()


def composite(image, mask, background=None):
    from PIL import Image
    if mask.mode != 'L' or mask.size != image.size:
        raise ValueError('Invalid or misaligned alpha mask')
    cutout = image.convert('RGBA')
    cutout.putalpha(mask)
    if background is not None:
        return Image.alpha_composite(Image.new('RGBA', image.size, background), cutout).convert('RGB')
    return cutout


def apply_edits(mask, edits_path, source_hash):
    """Exclusions on the oriented, developed image; no automatic object deletion."""
    from PIL import Image, ImageDraw, ImageChops
    raw = Path(edits_path).read_bytes()
    spec = json.loads(raw.decode('utf-8-sig'))
    if spec.get('schema') != 1 or spec.get('source_sha256', '').lower() != source_hash or spec.get('size') != list(mask.size):
        raise ValueError('Mask edits must match source SHA-256 and oriented dimensions')
    result = mask.copy()
    for item in spec['exclusions']:
        points = item['polygon']
        if not isinstance(item.get('reason'), str) or not item['reason'].strip() or len(points) < 3:
            raise ValueError('Each exclusion needs a reason and at least three points')
        if any(len(p) != 2 or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in p) for p in points):
            raise ValueError('Polygon coordinates must be normalized x,y in [0,1]')
        region = Image.new('L', mask.size)
        ImageDraw.Draw(region).polygon([(round(x*(mask.width-1)), round(y*(mask.height-1))) for x,y in points], fill=255)
        if 'max_luma' in item:
            raise ValueError('Brightness-based deletion is not supported; use reviewed polygons')
        result = ImageChops.subtract(result, region)
    return result, {'file': str(Path(edits_path).resolve()), 'sha256': hashlib.sha256(raw).hexdigest(), 'recipe': spec}


def process(source, output, mask_path, model, background=None, alpha_matting=False,
            session=None, model_path=None, allow_degenerate=False, post_process=False,
            decontaminate=False, edits_path=None, mask_input=None):
    from PIL import Image
    source = Path(source).resolve(strict=True)
    output, mask_path = Path(output).resolve(), Path(mask_path).resolve()
    record = output.with_suffix('.background.json')
    targets = (output, mask_path, record)
    if len(set(targets + (source,))) != 4:
        raise ValueError('Input, output, mask and record must have different paths')
    for target in targets:
        if target.is_relative_to((ROOT / 'data/input').resolve()):
            raise ValueError('Never write derivatives into data/input')
        if target.exists():
            raise FileExistsError(f'Choose a new output path: {target}')
    if output.suffix.lower() != '.png' or mask_path.suffix.lower() != '.png':
        raise ValueError('Output and mask must be PNG')
    source_hash = digest(source)
    image, profile = load_rgb(source)
    if alpha_matting and (decontaminate or mask_input):
        raise ValueError('Alpha matting is an alternative to decontamination and requires fresh inference')
    input_mask_info = None
    edits_info = None
    rgba = None
    if mask_input:
        mask_input = Path(mask_input).resolve(strict=True)
        if mask_input in targets or mask_input == source:
            raise ValueError('Input mask must be separate from input and output files')
        if post_process:
            raise ValueError('Post-processing applies only to newly predicted masks')
        prior_hash = digest(mask_input)
        prior_record = mask_input.with_suffix('.background.json')
        # Default mask name is <output>.mask.png; provenance is <output>.background.json.
        if mask_input.name.endswith('.mask.png'):
            prior_record = mask_input.with_name(mask_input.name[:-9] + '.background.json')
        if not prior_record.is_file():
            raise ValueError('Saved mask requires its matching .background.json record')
        previous = json.loads(prior_record.read_text(encoding='utf-8-sig'))
        if (previous.get('source_sha256') != source_hash or previous.get('mask_sha256') != prior_hash
                or previous.get('size') != list(image.size)):
            raise ValueError('Saved mask provenance does not match the source, dimensions or mask hash')
        model = previous['model']
        if model not in MODELS or previous.get('model_md5') != MODELS[model]:
            raise ValueError('Unknown model/checksum in saved mask provenance')
        model_path = previous.get('model_path')
        with Image.open(mask_input) as saved:
            if saved.mode != 'L' or saved.size != image.size:
                raise ValueError('Saved mask must be aligned grayscale PNG')
            mask = saved.copy()
        input_mask_info = {'file': str(mask_input), 'sha256': prior_hash, 'record_sha256': digest(prior_record),
                           'rembg': previous.get('rembg'), 'onnxruntime': previous.get('onnxruntime')}
    else:
        from rembg import remove
        if session is None:
            session, model_path = open_session(model)
        if alpha_matting:
            rgba = remove(image, session=session, alpha_matting=True, post_process_mask=post_process).convert('RGBA')
            mask = rgba.getchannel('A')
        else:
            mask = remove(image, session=session, only_mask=True, post_process_mask=post_process).convert('L')
    if mask.size != image.size:
        raise ValueError('Unexpected mask dimensions')
    if edits_path:
        mask, edits_info = apply_edits(mask, edits_path, source_hash)
    if mask.getextrema()[0] == mask.getextrema()[1] and not allow_degenerate:
        raise ValueError('Constant mask: inspect the source or try the other model; no output written')
    if decontaminate:
        from rembg.bg import decontaminate_cutout
        rgba = decontaminate_cutout(image, mask).convert('RGBA')
    if rgba is not None:
        # Only estimate edge colors: keep fully opaque product pixels identical.
        rgba.paste(image.convert('RGBA'), mask=mask.point(lambda p: 255 if p == 255 else 0))
        rgba.putalpha(mask)
        result = rgba if background is None else Image.alpha_composite(Image.new('RGBA', image.size, background), rgba).convert('RGB')
    else:
        result = composite(image, mask, background)
    lo, hi = mask.getextrema()
    if lo == hi and not allow_degenerate:
        raise ValueError('Constant mask: inspect the source or try the other model; no output written')
    if digest(source) != source_hash:
        raise RuntimeError('Source changed during processing')
    info = {'source': str(source), 'source_sha256': source_hash, 'model': model,
            'model_md5': MODELS[model], 'model_path': str(model_path), 'rembg': version('rembg'),
            'onnxruntime': version('onnxruntime'), 'alpha_matting_requested': alpha_matting,
            'background': background, 'size': list(image.size), 'mask_range': [lo, hi],
            'post_process_mask': post_process, 'decontaminate': decontaminate, 'mask_edits': edits_info,
            'input_mask': input_mask_info, 'mask_bbox': mask.getbbox(),
            'mask_coverage': sum(i*n for i,n in enumerate(mask.histogram()))/(255*mask.width*mask.height),
            'mask': str(mask_path), 'output': str(output), 'provider': 'CPUExecutionProvider'}
    created = []
    try:
        for path, obj, kwargs in ((output, result, {'icc_profile': profile}), (mask_path, mask, {})):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                created.append(path)
                obj.save(f, format='PNG', **kwargs)
        info['mask_sha256'], info['output_sha256'] = digest(mask_path), digest(output)
        with record.open('x', encoding='utf-8') as f:
            created.append(record)
            json.dump(info, f, ensure_ascii=False, indent=2)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    print(json.dumps(info, ensure_ascii=False), flush=True)
    return info


def smoke():
    from PIL import Image, ImageDraw
    check_runtime()
    folder = Path(tempfile.mkdtemp(prefix='selleasy-background-'))
    print(f'Background smoke files: {folder}', flush=True)
    source = folder / 'source.png'
    im = Image.new('RGB', (384, 288), '#b7b3ae')
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((115, 49, 269, 225), radius=19, fill='#264e71', outline='#17364f', width=3)
    draw.rectangle((132, 83, 252, 125), fill='#d4cfc5')
    truth = Image.new('L', im.size)
    ImageDraw.Draw(truth).rounded_rectangle((115, 49, 269, 225), radius=19, fill=255)
    im.save(source)
    original_hash = digest(source)
    for model in MODELS:
        print(f'Running real CPU inference: {model}', flush=True)
        out, mask = folder / f'{model}.png', folder / f'{model}.mask.png'
        info = process(source, out, mask, model, allow_degenerate=True)
        with Image.open(out) as rendered, Image.open(mask) as alpha:
            rendered.load(); alpha.load()
            if rendered.mode != 'RGBA' or rendered.size != im.size or alpha.mode != 'L' or alpha.size != im.size:
                raise RuntimeError('Invalid smoke output')
            if rendered.getchannel('A').tobytes() != alpha.tobytes() or not rendered.info.get('icc_profile'):
                raise RuntimeError('Mask/alpha mismatch or missing color profile')
        import numpy as np
        with Image.open(mask) as alpha:
            predicted = np.asarray(alpha) >= 128
        expected = np.asarray(truth) >= 128
        iou = float((predicted & expected).sum() / (predicted | expected).sum())
        print(f'{model}: synthetic mask IoU={iou:.3f} (diagnostic only)', flush=True)
        if info['mask_range'][0] == info['mask_range'][1]:
            print(f'WARNING: {model} returned constant alpha on synthetic fixture; validate with a representative product photo.', flush=True)
        elif iou < 0.5:
            print(f'WARNING: {model} low synthetic IoU; not a product-quality benchmark.', flush=True)
    if digest(source) != original_hash:
        raise RuntimeError('Synthetic original changed')
    print('Passed BiRefNet CPU inference, PNG/mask geometry, alpha and original integrity checks (not a quality benchmark).')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('check', 'prepare', 'smoke'):
        sub.add_parser(command)
    run = sub.add_parser('remove')
    run.add_argument('source', type=Path)
    run.add_argument('output', type=Path)
    run.add_argument('--mask', type=Path)
    run.add_argument('--model', choices=tuple(MODELS), default='birefnet-general')
    run.add_argument('--background', help='Solid sRGB color #RRGGBB; default transparent')
    run.add_argument('--edits', type=Path, help='JSON exclusions tied to source hash and dimensions')
    run.add_argument('--reuse-mask', type=Path, help='Previously saved default .mask.png and matching record; no inference')
    run.add_argument('--post-process-mask', action='store_true', help='Binary cleanup; may lose fine details')
    run.add_argument('--decontaminate', action='store_true', help='Estimate edge colors to remove spill')
    run.add_argument('--alpha-matting', action='store_true', help='Optional edge estimation; review before acceptance')
    args = parser.parse_args()
    try:
        configure()
        if args.command == 'check':
            check_runtime()
        elif args.command == 'prepare':
            check_runtime()
            for model in MODELS:
                print(f'Verified model {model}: {model_file(model, download=True)}', flush=True)
        elif args.command == 'smoke':
            smoke()
        else:
            if args.background and not re.fullmatch(r'#[0-9a-fA-F]{6}', args.background):
                raise ValueError('Background must be #RRGGBB')
            process(args.source, args.output, args.mask or args.output.with_suffix('.mask.png'), args.model, args.background, args.alpha_matting,
                    post_process=args.post_process_mask, decontaminate=args.decontaminate,
                    edits_path=args.edits, mask_input=args.reuse_mask)
    except Exception as exc:
        print(f'Background removal failed: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
