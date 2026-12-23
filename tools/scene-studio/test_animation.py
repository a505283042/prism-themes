import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw
import animation as a
import studio as s

def frame(x):
    im=Image.new("RGBA",(96,96),(255,0,255,255))
    ImageDraw.Draw(im).rectangle((x,30,x+19,59),fill=(230,160,20,255))
    return im

class AnimationTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
    def clip(self,**kw):
        return a.prepare([frame(10),frame(20),frame(30)],box=(100,200,40,30),**kw)
    def test_soft_key_and_preserve_alpha(self):
        im=Image.new("RGBA",(3,1))
        im.putdata([(255,0,255,255),(255,50,205,255),(10,20,30,123)])
        keyed=a.chroma_key(im,tolerance=25,softness=50)
        self.assertEqual(keyed.getpixel((0,0)),(0,0,0,0))
        self.assertTrue(0<keyed.getpixel((1,0))[3]<255)
        self.assertEqual(keyed.getpixel((2,0)),(10,20,30,123))
        self.assertEqual(a.chroma_key(im,key=None).getpixel((2,0)),(10,20,30,123))
    def test_union_crop_and_motion(self):
        c=self.clip()
        self.assertEqual(c.bbox,(100,200,140,230))
        self.assertEqual([im.getchannel("A").getbbox() for im in c.images],[(0,0,20,30),(10,0,30,30),(20,0,40,30)])
        self.assertEqual(c.full_canvas(2).getchannel("A").getbbox(),(120,200,140,230))
    def test_export_and_load(self):
        c=self.clip()
        path=a.export_clip(c,self.root/"clip")
        d=json.loads(path.read_text())
        packed=(path.parent/"sprite.rgb565a8").read_bytes()
        self.assertEqual(len(packed),40*30*3*3)
        self.assertEqual(hashlib.sha256(packed).hexdigest(),d["packed_sha256"])
        self.assertEqual(packed,b"".join(s.rgb565(im,True) for im in c.images))
        self.assertEqual(a.load_clip(path).images[2].tobytes(),c.images[2].tobytes())
        with self.assertRaises(FileExistsError):a.export_clip(c,path.parent)
        d["frame_paths"][0]="../x.png";path.write_text(json.dumps(d))
        with self.assertRaises(ValueError):a.load_clip(path)
    def test_duplicate_behavior_and_endpoints(self):
        frames=[frame(10),frame(10),frame(25),frame(10)]
        self.assertEqual(len(a.prepare(frames).images),4)
        clip=a.prepare(frames,dedupe=True,trim_last=True)
        self.assertEqual(len(clip.images),2)
        self.assertEqual(clip.diagnostics["removed_adjacent"],1)
        self.assertTrue(clip.diagnostics["removed_endpoint"])
    def test_invalid_boxes_and_empty(self):
        with self.assertRaises(ValueError):a.prepare([frame(0)]*2,box=(450,450,20,20))
        with self.assertRaises(ValueError):a.prepare([Image.new("RGBA",(10,10),(255,0,255,255))]*2)
        with self.assertRaises(ValueError):a.prepare([frame(0)]*2,fps=11)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg unavailable")
    def test_real_mp4_extract(self):
        for i in range(48):frame(8+i%24).convert("RGB").save(self.root/f"src-{i:03}.png")
        video=self.root/"source.mp4"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-framerate","24","-i",str(self.root/"src-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(video)],check=True,timeout=60)
        before=hashlib.sha256(video.read_bytes()).hexdigest()
        raw=a.run_ffmpeg(video,start=0.25,fps=8,count=12)
        self.assertEqual(len(raw),12)
        c=a.prepare(raw,fps=8,box=(100,200,60,60))
        self.assertTrue(all(im.getchannel("A").getextrema()[0]==0 for im in c.images))
        self.assertGreater(len({im.getchannel("A").getbbox() for im in c.images}),1)
        self.assertEqual(a.report(c)["duration_seconds"],1.5)
        a.export_clip(c,self.root/"mp4-clip")
        self.assertEqual(hashlib.sha256(video.read_bytes()).hexdigest(),before)
    def test_sixty_frames_disk_vs_resident(self):
        frames=[frame(10+i%20) for i in range(60)]
        clip=a.prepare(frames,fps=10,box=(100,200,160,180))
        report=a.report(clip)
        self.assertEqual(report["frames"],60)
        self.assertEqual(report["resident_frames"],2)
        self.assertEqual(report["packed_bytes"],clip.width*clip.height*60*3)
        self.assertEqual(report["resident_expanded_bytes"],clip.width*clip.height*2*4)
        self.assertEqual(report["minimum_2d_scene_conservative_bytes"],
                         a.BG_BYTES*2+a.RESERVE+clip.width*clip.height*2*4)
        path=a.export_clip(clip,self.root/"long")
        self.assertEqual((path.parent/"sprite.rgb565a8").stat().st_size,report["packed_bytes"])
        self.assertEqual(len(a.load_clip(path).images),60)

    def test_scene_render_budget_variants_and_runtime(self):
        def source():
            layers=[]
            for p in s.PERIODS:
                im=Image.new("RGBA",(460,460),(10,40,80,255))
                n="sky."+p;layers.append(s.Layer(n,"",im,(0,0,460,460),s.default_options(n)))
            for n in ("character.cat@slot=2@variant=1","character.dog@slot=2@variant=2"):
                im=Image.new("RGBA",(460,460))
                ImageDraw.Draw(im).rectangle((100,200,139,229),fill=(200,20,20,255))
                layers.append(s.Layer(n,"",im,(100,200,140,230),s.default_options(n)))
            return layers
        layers=source()
        path=a.export_clip(self.clip(),self.root/"clip")
        original=layers[-2].name
        new=s.add_animation(layers,path,target=original)
        self.assertIs(layers[-2],new)
        self.assertEqual(new.options["slot"],2)
        doc,_,_,worst,states=s.describe(layers,renderer="2d")
        self.assertEqual(doc["layers"][0]["frames"],3)
        self.assertEqual(doc["layers"][0]["fps"],8)
        self.assertEqual(worst["bytes"],2*s.BG_BYTES+s.RESERVE+40*30*2*4)
        self.assertEqual(len(states),70)
        self.assertNotEqual(s.preview(layers,1,1,False,elapsed_ms=0,choices=(1,1)).tobytes(),
                            s.preview(layers,1,1,False,elapsed_ms=125,choices=(1,1)).tobytes())
        settings=self.root/"scene-settings.json"
        s.write_settings(settings,layers,"prism.storybook",1,2,renderer="2d")
        restored=source();s.apply_settings(settings,restored)
        self.assertEqual(len(restored[-2].frames),3)
        out=self.root/"prism.storybook"
        s.pack(restored,out,renderer="2d")
        self.assertEqual((out/doc["layers"][0]["path"]).read_bytes(),(path.parent/"sprite.rgb565a8").read_bytes())
        fw=os.environ.get("PRISM_FIRMWARE_TEST")
        if fw:
            import sys
            sys.path.insert(0,str(Path(fw)/"tests"))
            from test_theme_scene import SceneTest, Manifest, Plan, Check
            SceneTest.setUpClass()
            try:
                raw=(out/"manifest.json").read_bytes()
                m=Manifest();self.assertTrue(SceneTest.parse(C.create_string_buffer(raw),len(raw),C.byref(m)))
                @Check
                def check(_,p,size):
                    f=out/p.decode();return f.is_file() and f.stat().st_size==size
                self.assertTrue(SceneTest.check_assets(C.byref(m),check,None))
                peak=C.c_uint32()
                self.assertTrue(SceneTest.desktop_cache_for(C.byref(m),2*1024*1024-s.BG_BYTES,C.byref(peak)))
                self.assertEqual(peak.value,worst["bytes"]-s.BG_BYTES)
                for variant in (1,2):
                    for minute in (360,600,900,1110,1320):
                        for weather in range(7):
                            for playing in (False,True):
                                plan=Plan()
                                self.assertTrue(SceneTest.plan_selected(C.byref(m),minute,weather,playing,(C.c_uint32*2)(0,variant),C.byref(plan)))
                                self.assertEqual(plan.sprite_mask,1<<(variant-1))
            finally:SceneTest.doClassCleanups()

if __name__=="__main__":unittest.main(verbosity=2)
