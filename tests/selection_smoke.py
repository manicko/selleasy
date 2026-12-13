"""Exercise the local photo-selection workflow without listing data."""

import runpy
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw


selection = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'components/scripts/photo_selection.py'))
with TemporaryDirectory(prefix='selleasy-selection-') as temporary:
    root = Path(temporary)
    source = root / 'originals'
    source.mkdir()
    image = Image.new('RGB', (480, 360), '#cccccc')
    draw = ImageDraw.Draw(image)
    draw.rectangle((75, 43, 307, 271), fill='#312b26', outline='#461515', width=9)
    draw.ellipse((111, 73, 230, 263), outline='#ffdddd', width=9)
    original = source / '01.jpg'
    image.save(original, quality=95)
    shutil.copyfile(original, source / '02.jpg')
    image.resize((320, 240)).save(source / '03.jpg', quality=85)
    Image.new('RGB', (480, 360), '#163357').save(source / '04.jpg')
    before = selection['digest'](original)

    scan, report = selection['scan'](source, root / 'previews', selection['DEFAULTS'])
    assert report['candidate_groups'] == [[1, 2, 3]], report['candidate_groups']
    assert report['group_pairs'][0]['type'] == 'exact'
    assert (scan / report['contact_sheets'][0]).is_file()
    review = {'scan_key': report['scan_key'], 'confirmed_groups': [[1, 2, 3]],
              'ratings': {str(i): dict.fromkeys(selection['WEIGHTS'], score)
                          for i, score in [(1, 7), (2, 9), (3, 6)]},
              'selected_ids': [3, 4]}
    for option, expected in [(1, [2, 4]), (2, [3, 4]), (3, [1, 2, 3, 4])]:
        result = selection['select'](review | {'option': option}, report, source)
        assert [row['id'] for row in result['results'] if row['selected']] == expected
        if option == 1:
            assert result['results'][1]['pqs'] == 90
    assert selection['digest'](original) == before
    assert selection['scan'](source, root / 'previews', selection['DEFAULTS'])[0] == scan
    print('Passed local duplicate, selection, cache, and input preservation checks.')
