import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from PIL import Image,ImageDraw
import animation as a
import reference as r
import studio as s

class ReferenceTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def subject(self):
        im=Image.new("RGBA",(920,920))
        ImageDraw.Draw(im).rectangle((100,400,379,779),fill=(200,30,10,255))
        ImageDraw.Draw(im).rectangle((99,420,99,700),fill=(200,30,10,128))
        return im
    def test_reference_crop_padding_geometry(self):
        im=self.subject(); before=im.tobytes()
        ref,subject,m=r.make_reference(im,width=512,height=768,padding=12,target_box=(50,200,140,190),layer="character.girl")
        self.assertEqual(ref.mode,"RGB")
        self.assertEqual(ref.getpixel((0,0)),(0,255,0))
        self.assertEqual(subject.size,(281,380))
        self.assertEqual(subject.getpixel((0,20))[3],128)
        self.assertEqual(m["source_alpha_bbox"],[99,400,380,780])
        self.assertEqual(m["target_anchor_bottom_center"],[120,390])
        x,y,w,h=m["reference_bbox"]
        self.assertGreaterEqual(x,round(512*.12));self.assertGreaterEqual(y,round(768*.12))
        self.assertLessEqual(x+w,512-round(512*.12))
        self.assertEqual(im.tobytes(),before)
        p=r.export_reference(im,self.root/"ref",target_box=(50,200,140,190))
        self.assertEqual(r.load_reference(p)["target_box"],[50,200,140,190])
        self.assertTrue((p.parent/"prompt.zh-CN.txt").is_file())
        with self.assertRaises(FileExistsError):r.export_reference(im,p.parent)
    def test_key_conflict_and_invalid_inputs(self):
        im=self.subject();ImageDraw.Draw(im).rectangle((101,401,300,650),fill=(0,255,0,255))
        self.assertGreater(r.make_reference(im)[2]["foreground_near_key_fraction"],.1)
        self.assertLess(r.make_reference(im,key="#ff00ff")[2]["foreground_near_key_fraction"],.01)
        with self.assertRaises(ValueError):r.make_reference(Image.new("RGB",(100,100)))
        with self.assertRaises(ValueError):r.make_reference(Image.new("RGBA",(100,100)))
    def test_refit_and_settings_roundtrip(self):
        name="character.girl@slot=1@variant=1"
        def original():
            im=Image.new("RGBA",(460,460));ImageDraw.Draw(im).rectangle((41,210,195,404),fill=(250,10,10,255))
            return [s.Layer(name,"original.png",im,(41,210,196,405),s.default_options(name))]
        frames=[]
        for x in (5,12,20):
            im=Image.new("RGBA",(110,140));ImageDraw.Draw(im).ellipse((x,10,x+55,129),fill=(210,100,20,255));frames.append(im)
        clip=a.prepare(frames,box=(0,0,460,460),key=None)
        path=a.export_clip(clip,self.root/"clip")
        layers=original();old=layers[0]
        new=s.add_animation(layers,path,target=name)
        self.assertGreaterEqual(new.bbox[0],41);self.assertGreaterEqual(new.bbox[1],210)
        self.assertLessEqual(new.bbox[2],196);self.assertEqual(new.bbox[3],405)
        self.assertEqual(new.source_bbox,old.bbox);self.assertEqual(new.options,old.options)
        self.assertGreater(len({im.getchannel("A").getbbox() for im in new.frames}),1)
        settings=self.root/"settings.json"
        s.write_settings(settings,layers,"prism.storybook",2,2,renderer="2d")
        loaded=original();s.apply_settings(settings,loaded)
        self.assertEqual(loaded[0].bbox,new.bbox)
        self.assertEqual(loaded[0].frames[1].tobytes(),new.frames[1].tobytes())
        self.assertEqual(s.add_animation(layers,path,target=name).bbox,new.bbox)
        manual=s.add_animation(original(),path,target=name,fit=False)
        self.assertEqual(manual.bbox,clip.bbox)
        v0=json.loads(settings.read_text());v0["animations"][0].pop("fit");settings.write_text(json.dumps(v0))
        restored=original();s.apply_settings(settings,restored)
        self.assertEqual(restored[0].bbox,clip.bbox)
    def test_refit_reject_opaque(self):
        im=Image.new("RGBA",(460,460));ImageDraw.Draw(im).rectangle((20,30,60,90),fill=(233,100,10,255))
        layer=s.Layer("character.girl","",im,(20,30,61,91),s.default_options("character.girl"))
        clip=a.prepare([Image.new("RGBA",(40,60),(0,0,0,255))]*2,key=None)
        p=a.export_clip(clip,self.root/"opaque")
        with self.assertRaisesRegex(ValueError,"完全不透明"):s.add_animation([layer],p,target=layer.name)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg/ffprobe unavailable")
    def test_vp9_alpha(self):
        for i in range(4):
            im=Image.new("RGBA",(64,64));ImageDraw.Draw(im).rectangle((10+i,12,48,48),fill=(200,30,10,255))
            im.save(self.root/f"{i:02d}.png")
        path=self.root/"alpha.webm"
        subprocess.run(["ffmpeg","-v","error","-framerate","8","-i",str(self.root/"%02d.png"),"-c:v","libvpx-vp9","-pix_fmt","yuva420p","-auto-alt-ref","0",str(path)],check=True,timeout=30)
        frames=a.run_ffmpeg(path,fps=8,count=4)
        self.assertEqual(len(frames),4)
        self.assertEqual(frames[0].getpixel((0,0))[3],0)
        self.assertGreater(frames[0].getpixel((25,25))[3],240)
        clip=a.prepare(frames,box=(20,30,80,80),key=None)
        self.assertTrue(a.has_transparency(clip) or clip.diagnostics["source_all_opaque_after_key"]==False)

if __name__=="__main__":unittest.main(verbosity=2)
