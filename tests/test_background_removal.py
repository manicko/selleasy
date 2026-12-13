"""Tests for image protection/compositing with a mocked segmentation backend.
Real neural inference is exercised separately by doctor.cmd on Windows.
"""
from pathlib import Path
import sys
import json
import tempfile
import types
import unittest
from unittest.mock import patch
from PIL import Image, ImageCms

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'components/scripts'))
import background_removal as bg


class BackgroundTests(unittest.TestCase):
    def test_alpha_and_rgb(self):
        image=Image.new('RGB',(3,1),(32,64,96))
        mask=Image.new('L',(3,1)); mask.putdata([0,128,255])
        result=bg.composite(image,mask)
        self.assertEqual(list(result.getchannel('A').getdata()), [0,128,255])
        self.assertEqual(result.getpixel((1,0)),(32,64,96,128))
        self.assertEqual(bg.composite(image,mask,'#ffffff').getpixel((0,0)),(255,255,255))
        self.assertEqual(bg.composite(image,mask,'#ffffff').getpixel((2,0)),(32,64,96))
        with self.assertRaises(ValueError): bg.composite(image,Image.new('L',(1,1)))

    def test_process_mask_and_original_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source.png'; out=root/'cutout.png'; mask_path=root/'mask.png'
            Image.new('RGB',(3,1),'red').save(source)
            before=bg.digest(source)
            mask=Image.new('L',(3,1)); mask.putdata([0,128,255])
            fake=types.SimpleNamespace(remove=lambda *a, **k: mask)
            with patch.dict(sys.modules, {'rembg':fake}), patch.object(bg,'version',return_value='test'):
                info=bg.process(source,out,mask_path,'birefnet-general',session=object(),model_path=root/'model.onnx')
                self.assertEqual(info['source_sha256'],before)
                self.assertEqual(bg.digest(source),before)
                with Image.open(out) as img:
                    self.assertEqual(img.mode,'RGBA'); self.assertEqual(img.getchannel('A').tobytes(),mask.tobytes())
                    self.assertTrue(img.info['icc_profile'])
                self.assertTrue(out.with_suffix('.background.json').exists())
                with self.assertRaises(FileExistsError): bg.process(source,out,mask_path,'birefnet-general',session=object())
                with self.assertRaises(ValueError): bg.process(source,source,mask_path,'birefnet-general',session=object())
                with patch.object(bg,'ROOT',root):
                    with self.assertRaises(ValueError): bg.process(source,root/'data/input/x.png',root/'new-mask.png','birefnet-general',session=object())
                fake.remove=lambda *a,**k:Image.new('L',(3,1),255)
                with self.assertRaises(ValueError): bg.process(source,root/'bad.png',root/'bad-mask.png','birefnet-general',session=object())
                self.assertFalse((root/'bad.png').exists())

    def test_mask_edits_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source.png'; out=root/'cutout.png'; mask_path=root/'cutout.mask.png'
            Image.new('RGB',(10,10),'red').save(source)
            mask=Image.new('L',(10,10),255); mask.putpixel((9,9),0)
            fake=types.SimpleNamespace(remove=lambda *a, **k: mask)
            edits=root/'edits.json'
            recipe={'schema':1,'source_sha256':bg.digest(source),'size':[10,10], 'exclusions':[{'polygon':[[0,0],[.4,0],[.4,.4],[0,.4]],'reason':'Unrelated fragment'}]}
            edits.write_text(json.dumps(recipe))
            with patch.dict(sys.modules, {'rembg':fake}), patch.object(bg,'version',return_value='test'):
                bg.process(source,out,mask_path,'birefnet-general',session=object(),model_path=root/'model.onnx')
                fake.remove=lambda *a,**k: self.fail('Should not run inference when reusing mask')
                info=bg.process(source,root/'revised.png',root/'revised.mask.png','birefnet-general',mask_input=mask_path,edits_path=edits)
                self.assertEqual(info['mask_edits']['recipe'],recipe)
                with Image.open(root/'revised.mask.png') as result:
                    self.assertEqual(result.getpixel((0,0)),0); self.assertEqual(result.getpixel((8,8)),255)
                recipe['source_sha256']='bad'; edits.write_text(json.dumps(recipe))
                with self.assertRaises(ValueError): bg.apply_edits(mask,edits,bg.digest(source))
                mask_path.write_bytes(b'changed')
                with self.assertRaises(ValueError): bg.process(source,root/'other.png',root/'other.mask.png','birefnet-general',mask_input=mask_path)

    def test_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'oriented.jpg'
            im=Image.new('RGB',(7,3),'white'); exif=im.getexif(); exif[274]=6
            im.save(path,exif=exif)
            actual,profile=bg.load_rgb(path)
            self.assertEqual(actual.size,(3,7)); self.assertTrue(profile)


if __name__ == '__main__':
    unittest.main()
