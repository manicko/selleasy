"""Local deterministic tests; no Windows binaries or neural model downloads."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageCms
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'components/scripts'))
import photo_selection as selection
import preview_grid
import verify_exports
import run_tool
import check_skills

class WorkflowTests(unittest.TestCase):
    def test_flat_input(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); source=root/'input'; source.mkdir(); (source/'other').mkdir()
            Image.new('RGB',(100,80),'red').save(source/'a.jpg')
            Image.new('RGB',(100,80),'blue').save(source/'other/b.jpg')
            _, report=selection.scan(source,root/'previews',selection.DEFAULTS,flat_only=True)
            self.assertEqual([x['file'] for x in report['originals']],['a.jpg'])
            _, report=selection.scan(source,root/'previews',selection.DEFAULTS)
            self.assertEqual(len(report['originals']),2)
    def test_preview_grid(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t); paths=[r/'a.png',r/'b.png']
            Image.new('RGB',(40,50),'red').save(paths[0]); Image.new('RGBA',(80,40),(0,128,255,128)).save(paths[1]);
            out=r/'grid.png'; preview_grid.make_grid(out,paths,['Light','Dark'])
            with Image.open(out) as im: self.assertEqual(im.size,(1280,1320)); self.assertTrue(im.info['icc_profile'])
            with self.assertRaises(ValueError): preview_grid.make_grid(out,paths)
    def test_verify_exports(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t); out=r/'output'; out.mkdir(); src=r/'source'; src.mkdir(); original=src/'orig.jpg'
            Image.new('RGB',(20,20),'red').save(original)
            profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
            p=out/'001.jpg'; Image.new('RGB',(1200,1200),'red').save(p,icc_profile=profile)
            self.assertEqual(verify_exports.verify(out)['status'],'ok')
            manifest=r/'map.json'; manifest.write_text(json.dumps({'exports':[{'file':p.name,'source':original.name,'source_sha256':verify_exports.digest(original)}]}))
            self.assertTrue(verify_exports.verify(out,manifest,src)['original_hashes_verified'])
            original.write_bytes(b'changed')
            with self.assertRaises(ValueError): verify_exports.verify(out,manifest,src)
            with self.assertRaises(ValueError): verify_exports.verify(out,max_bytes=100)
            p.rename(out/'002.jpg')
            with self.assertRaises(ValueError): verify_exports.verify(out)
            (out/'002.jpg').rename(p); Image.new('RGB',(1200,1200),'red').save(p)
            with self.assertRaises((ValueError,ImageCms.PyCMSError)): verify_exports.verify(out)
    def test_dispatcher(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t); (r/'.selleasy').mkdir(); tools=r/'custom path'; tools.mkdir()
            config={key:str(tools/(key+'.exe')) for key in run_tool.NATIVE.values()}
            for path in config.values(): Path(path).touch()
            (r/'.selleasy/tools.json').write_text(json.dumps(config))
            argv,env=run_tool.command(r,'magick',['-size','1200x1200','file with spaces.jpg'],{'PATH':''})
            self.assertEqual(argv,[config['imagemagick'],'-size','1200x1200','file with spaces.jpg'])
            self.assertIn(str(tools),env['PATH']); self.assertTrue(env['PHOTO_XMP_SKILL_DIR'].endswith('se-photo-xmp-editing'))
            with self.assertRaises(ValueError): run_tool.command(r,'anything',[])
    def test_skill_reference_validation(self):
        check_skills.validate_refs('$se-photo-edit','fixture',{'se-photo-edit'})
        with self.assertRaises(RuntimeError): check_skills.validate_refs('$se-missing','fixture',{'se-photo-edit'})

if __name__=='__main__': unittest.main()
