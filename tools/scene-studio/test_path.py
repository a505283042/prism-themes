"""Regression tests for path editing, preview, settings, package and d.7 C parity."""
import ctypes as C
from copy import deepcopy
import json
import os
from pathlib import Path
import random
import tempfile
import unittest

from PIL import Image, ImageDraw
import studio
from path_motion import (validate_track,pose_at,sample_key,insert_key,default_track,
                         crossing_track)
from path_editor import percent_to_permille


def layer(name,box,color):
    im=Image.new("RGBA",(460,460))
    if box is None:im.paste(color,(0,0,460,460))
    else:im.paste(color,box)
    return studio.Layer(name,name+".png",im,im.getchannel("A").getbbox(),studio.default_options(name))


def scene():
    layers=[layer("sky."+p,None,(0,0,80,255)) for p in studio.PERIODS]
    bird=layer("effect.bird",(100,160,132,184),(248,0,0,255))
    bird.options.update(motion="path",anchor=[500,500],track=[
        [0,-40,220,500,255],[500,80,220,1000,255],
        [1000,210,220,2000,255],[1500,330,220,1000,128],[2000,500,220,500,0]])
    layers.append(bird)
    layers.append(layer("tree",(205,200,215,240),(0,248,0,255)))
    return layers


class PathTest(unittest.TestCase):
    def test_default_track_retains_original_anchor_and_dimensions(self):
        box=(13,5,44,36)
        for a in ([500,500],[500,1000],[0,0]):
            keys=default_track(box,a)
            self.assertEqual(pose_at(keys,a,31,31,0),(13,5,31,31,255))
            self.assertEqual(pose_at(keys,a,31,31,2000),(13,5,31,31,255))
        self.assertEqual(percent_to_permille("123.4"),1234)
        for v in ("100.05","NaN","Infinity","bad"):
            with self.assertRaises(ValueError):percent_to_permille(v)

    def test_exact_signed_pose_and_wrap(self):
        keys=[[0,-20,200,500,0],[1000,100,240,1500,255],[2000,500,200,500,0]]
        validate_track(keys,[500,500],32,24)
        self.assertEqual(pose_at(keys,[500,500],32,24,500),(24,208,32,24,127))
        self.assertEqual(pose_at(keys,[500,500],32,24,2000),(-28,194,16,12,0))
        self.assertEqual(pose_at(keys,[500,500],32,24,2000,False),(492,194,16,12,0))
        self.assertEqual(sample_key([[0,100,0,1000,255],[1000,0,0,1000,0]],333),
                         [333,67,0,1000,171])

    def test_insert_key_and_crossing_template(self):
        keys=default_track((0,100,64,164))
        new,i=insert_key(keys,500)
        self.assertEqual(i,1)
        self.assertEqual(new[1],sample_key(keys,500))
        self.assertEqual(len(keys),3)
        with self.assertRaises(ValueError):insert_key(keys,0)
        with self.assertRaises(ValueError):insert_key(keys,1000)
        q=crossing_track((0,100,128,228),[500,1000])
        self.assertLess(q[0][1],0);self.assertGreater(q[-1][1],460)
        validate_track(q,[500,1000],128,128)

    def test_invalid_paths_and_large_sprites(self):
        keys=[[0,0,0,1000,255],[1000,460,460,1000,255]]
        invalid=[
            [],keys[:1],[[1,0,0,1000,255],keys[-1]],[[0,0,0,1000,255],[0,10,10,1000,255]],
            [[0,-461,0,1000,255],keys[-1]],[[0,0,921,1000,255],keys[-1]],
            [[0,0,0,99,255],keys[-1]],[[0,0,0,2001,255],keys[-1]],
            [[0,0,0,1000,256],keys[-1]],[[0,0,0,1000,True],keys[-1]],
            [keys[0],[199,0,0,1000,255]],[keys[0],[600001,0,0,1000,255]],
            [[200*i,0,0,1000,255] for i in range(9)]
        ]
        for q in invalid:
            with self.subTest(track=q),self.assertRaises(ValueError):validate_track(q,[500,500],64,64)
        for a in ([1001,0],[-1,0],[500,False],[500],(500,500)):
            with self.assertRaises(ValueError):validate_track(keys,a,64,64)
        with self.assertRaises(ValueError):validate_track(keys,[500,500],129,20)
        with self.assertRaises(ValueError):validate_track([keys[0],[1000,0,0,2000,255]],[500,500],65,64)

    def test_manifest_and_renderer_contract(self):
        l=scene()
        with self.assertRaisesRegex(ValueError,"2d renderer"):studio.describe(l)
        doc,*_=studio.describe(l,renderer="2d")
        self.assertEqual(doc["layers"][0]["anchor"],[500,500])
        self.assertEqual(doc["layers"][0]["track"],l[-2].options["track"])
        self.assertEqual(doc["layers"][0]["x"],100)
        self.assertEqual(doc["layers"][0]["width"],32)
        nonpath=deepcopy(l[-2].options);nonpath.update(motion="still")
        with self.assertRaises(ValueError):studio.check_options("bird",nonpath)
        bad=deepcopy(l[-2].options);bad.update(travel=1)
        with self.assertRaises(ValueError):studio.check_options("bird",bad)
        bad=deepcopy(l[-2].options);bad.update(kind="sky.morning")
        with self.assertRaises(ValueError):studio.check_options("bird",bad)

    def test_preview_clipping_scaling_z_and_alpha(self):
        l=scene()
        im=studio.preview(l,1,1,False,elapsed_ms=0)
        self.assertEqual(im.getpixel((0,220)),(0,0,80,255))
        im=studio.preview(l,1,1,False,elapsed_ms=500)
        self.assertEqual(im.getpixel((80,220)),(248,0,0,255))
        self.assertEqual(im.getpixel((100,220)),(0,0,80,255))
        im=studio.preview(l,1,1,False,elapsed_ms=1000)
        self.assertEqual(im.getpixel((230,240)),(248,0,0,255)) # enlarged
        self.assertEqual(im.getpixel((210,220)),(0,248,0,255)) # painter order
        im=studio.preview(l,1,1,False,elapsed_ms=1500)
        self.assertEqual(im.getpixel((330,220)),(124,0,40,255))
        im=studio.preview(l,1,1,False,elapsed_ms=1000)
        self.assertEqual(im.getpixel((80,220)),(0,0,80,255))
        l[-2].options["weather"]=1<<4
        self.assertEqual(studio.preview(l,1,1,False,elapsed_ms=500).getpixel((80,220)),(0,0,80,255))
        self.assertEqual(studio.preview(l,1,1,False,elapsed_ms=500,inspect_layer=l[-2].name).getpixel((80,220)),(248,0,0,255))

    def test_scaled_pixels_and_independent_animation(self):
        l=scene();bird=l[-2];bird.bbox=(100,160,103,161)
        f=Image.new("RGBA",(460,460))
        for i,c in enumerate(((248,0,0,255),(0,248,0,255),(0,0,248,255))):f.putpixel((100+i,160),c)
        g=f.copy();g.putpixel((102,160),(248,248,0,255))
        bird.image=f;bird.frames=(f,g);bird.fps=1
        bird.options.update(anchor=[0,0],track=[[0,0,0,1500,255],[2000,0,0,1500,255]])
        im=studio.preview(l,1,1,False,elapsed_ms=0)
        self.assertEqual([im.getpixel((i,0)) for i in range(5)],
                         [(248,0,0,255)]*2+[(0,248,0,255)]*2+[(0,0,248,255)])
        self.assertEqual(studio.preview(l,1,1,False,elapsed_ms=1000).getpixel((4,0)),(248,248,0,255))

    def test_settings_roundtrip_and_reject_bad_path_without_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"scene-settings.json";l=scene()
            studio.write_settings(p,l,"prism.test",2,2,renderer="2d")
            q=scene();q[-2].options=studio.default_options(q[-2].name)
            cfg=studio.apply_settings(p,q)
            self.assertEqual(cfg["renderer"],"2d")
            self.assertEqual(q[-2].options,l[-2].options)
            original=deepcopy(q[-2].options)
            data=studio.load_json(p);data["layers"][q[-2].name]["track"][1][0]=0
            p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):studio.apply_settings(p,q)
            self.assertEqual(q[-2].options,original)

    def test_pack_keeps_source_size_and_hash(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"prism.path-test";l=scene()
            l[-2].frames=(l[-2].image,l[-2].image.copy(),l[-2].image.copy());l[-2].fps=8
            report=studio.pack(l,out,"prism.path-test",renderer="2d")
            doc=studio.load_json(out/"manifest.json")
            e=doc["layers"][0];self.assertEqual((out/e["path"]).stat().st_size,32*24*3*3)
            self.assertEqual(report["peak_expanded_bytes_with_reserve"],
                             2*studio.BG_BYTES+studio.RESERVE+32*24*4*2+10*40*4)
            self.assertEqual(e["frames"],3)
            with self.assertRaises(FileExistsError):studio.pack(l,out,"prism.path-test",renderer="2d")

    @unittest.skipUnless(os.environ.get("PRISM_FIRMWARE_TEST"),"set PRISM_FIRMWARE_TEST to d.7 PrismOS")
    def test_runtime_c_pose_and_pack_contract(self):
        import sys
        sys.path.insert(0,str(Path(os.environ["PRISM_FIRMWARE_TEST"])/"tests"))
        from test_theme_scene import SceneTest,Manifest,Pose,Check
        SceneTest.setUpClass()
        try:
            with tempfile.TemporaryDirectory() as td:
                root=Path(td)/"prism.path-test";l=scene()
                studio.pack(l,root,"prism.path-test",renderer="2d")
                rng=random.Random(642)
                doc=studio.load_json(root/"manifest.json")
                for _ in range(30):
                    e=doc["layers"][0]
                    e["anchor"]=[rng.randrange(1001),rng.randrange(1001)]
                    times=[0,300,700,1299,2000]
                    e["track"]=[[t,rng.randint(-460,920),rng.randint(-460,920),rng.randint(100,2000),rng.randint(0,255)] for t in times]
                    raw=json.dumps(doc,separators=(",",":")).encode()
                    m=Manifest()
                    self.assertTrue(SceneTest.parse(raw,len(raw),C.byref(m)))
                    @Check
                    def check(_,name,size):
                        f=root/name.decode();return f.is_file() and f.stat().st_size==size
                    self.assertTrue(SceneTest.check_assets(C.byref(m),check,None))
                    peak=C.c_uint32()
                    self.assertTrue(SceneTest.desktop_cache_for(C.byref(m),2*1024*1024-studio.BG_BYTES,C.byref(peak)))
                    for t in [0,300,700,1299,2000]+[rng.randrange(100000) for _ in range(35)]:
                        p=Pose();self.assertTrue(SceneTest.layer_pose(C.byref(m.sprites[0]),t,C.byref(p)))
                        self.assertEqual((p.x,p.y,p.width,p.height,p.opacity),pose_at(e["track"],e["anchor"],32,24,t))
        finally:SceneTest.doClassCleanups()

if __name__=="__main__":unittest.main(verbosity=2)
