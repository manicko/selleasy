"""Validate numbered marketplace JPEGs and, optionally, their original mapping."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from PIL import Image, ImageCms


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify(folder, manifest=None, source_root=None, max_bytes=1_000_000):
    folder = folder.resolve(strict=True)
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ('.jpg','.jpeg')), key=lambda p:p.name)
    expected_names = [f'{i:03}.jpg' for i in range(1, len(files)+1)]
    # Compare as sets to handle 1000+ frames; then use numeric publication order.
    if not files or set(p.name for p in files) != set(expected_names):
        raise ValueError(f'Expected a gap-free numbered JPEG set; found {[p.name for p in files]}')
    rows = {}
    if manifest:
        entries = json.loads(manifest.read_text(encoding='utf-8-sig'))['exports']
        rows = {r['file']:r for r in entries}
        if len(rows) != len(entries) or set(rows) != set(expected_names):
            raise ValueError('Manifest must map every export exactly once')
        if source_root is None:
            raise ValueError('--source-root required with --manifest')
        source_root = source_root.resolve(strict=True)
    results = []
    for name in expected_names:
        p = folder/name
        size_bytes = p.stat().st_size
        if not 0 < size_bytes <= max_bytes:
            raise ValueError(f'{name}: byte limit exceeded ({size_bytes})')
        row = rows.get(name, {})
        dims = row.get('size', [1200,1200])
        if dims != [1200,1200] and not str(row.get('reason','')).strip():
            raise ValueError(f'{name}: nonstandard dimensions require a recorded reason')
        if len(dims)!=2 or any(type(x) is not int or x<=0 for x in dims):
            raise ValueError(f'{name}: invalid target dimensions')
        with Image.open(p) as im:
            im.load()
            if im.format != 'JPEG' or im.mode != 'RGB' or list(im.size) != dims:
                raise ValueError(f'{name}: expected RGB JPEG {dims}, got {im.format} {im.mode} {im.size}')
            if im.getexif().get(274,1) != 1:
                raise ValueError(f'{name}: nontrivial EXIF orientation')
            if not im.info.get('icc_profile'):
                raise ValueError(f'{name}: missing embedded ICC profile')
            profile = ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile']))
            description = ImageCms.getProfileDescription(profile).strip()
            if 'srgb' not in description.casefold().replace(' ','') or profile.profile.xcolor_space.strip() != 'RGB':
                raise ValueError(f'{name}: expected embedded sRGB ICC, found {description}')
        if manifest:
            src = (source_root / row['source']).resolve(strict=True)
            if not src.is_relative_to(source_root) or not src.is_file():
                raise ValueError(f'{name}: original outside selected listing')
            if digest(src) != row['source_sha256'].lower():
                raise ValueError(f'{name}: original hash changed')
        results.append({'file':name,'size':dims,'bytes':size_bytes,'icc':description,'sha256':digest(p)})
    return {'status':'ok','original_hashes_verified':bool(manifest),'exports':results}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path); p.add_argument('--manifest',type=Path); p.add_argument('--source-root',type=Path)
    p.add_argument('--max-bytes',type=int,default=1_000_000)
    a=p.parse_args()
    try:
        if not 0 < a.max_bytes <= 1_000_000: raise ValueError('Maximum may only be tightened from 1,000,000 bytes')
        print(json.dumps(verify(a.folder,a.manifest,a.source_root,a.max_bytes),ensure_ascii=False,indent=2))
    except (OSError, ValueError, KeyError, TypeError, ImageCms.PyCMSError) as exc:
        print(f'Export verification failed: {exc}',file=sys.stderr); return 1
    return 0
if __name__=='__main__':
    raise SystemExit(main())
