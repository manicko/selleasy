"""Create a labeled 2x2 comparison board from two to four existing previews."""
import argparse
import io
from pathlib import Path
from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps

ROOT=Path(__file__).resolve().parents[2]


def make_grid(output, inputs, labels=None):
    if not 2 <= len(inputs) <= 4 or (labels and len(labels)!=len(inputs)):
        raise ValueError('Supply two to four images and optionally one label per image')
    output=output.resolve()
    if output.is_relative_to((ROOT/'data/input').resolve()) or output.exists():
        raise ValueError('Choose a new preview path outside data/input')
    if output.suffix.lower() not in ('.png','.jpg','.jpeg'):
        raise ValueError('Use a PNG or JPEG output')
    board=Image.new('RGB',(1280,1320),'#e6e6e6')
    draw=ImageDraw.Draw(board)
    srgb=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
    try: font=ImageFont.truetype('arial.ttf',22)
    except OSError: font=ImageFont.load_default(size=20)
    for i,path in enumerate(inputs):
        with Image.open(path) as raw:
            im=ImageOps.exif_transpose(raw)
            alpha=im.convert('RGBA').getchannel('A') if 'A' in im.getbands() or 'transparency' in im.info else None
            icc=im.info.get('icc_profile'); im=im.convert('RGB')
            if icc: im=ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(icc)),srgb,outputMode='RGB')
            if alpha is not None:
                im.putalpha(alpha); im=Image.alpha_composite(Image.new('RGBA',im.size,'#b0b0b0'),im).convert('RGB')
            im.thumbnail((620,610),Image.Resampling.LANCZOS)
            x=(i%2)*640; y=(i//2)*660
            board.paste(im,(x+(640-im.width)//2,y+(610-im.height)//2))
            label=(labels[i] if labels else path.name)
            draw.text((x+12,y+620),f'{chr(65+i)} | {label[:45]}',fill='#202020',font=font)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as f:
        board.save(f,format='PNG' if output.suffix.lower()=='.png' else 'JPEG',icc_profile=srgb.tobytes())
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('output',type=Path); p.add_argument('inputs',type=Path,nargs='+'); p.add_argument('--labels',nargs='+')
    a=p.parse_args(); print(make_grid(a.output,a.inputs,a.labels))
