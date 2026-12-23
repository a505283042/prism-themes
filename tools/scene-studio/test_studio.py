import ctypes as C
import json
import os
from pathlib import Path
import tempfile
import unittest
from PIL import Image, ImageDraw
import studio
from index_png import index_folder

class StudioTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.records=[]
    def layer(self,name,rect=None,color=(255,0,0,255),size=460):
        i=len(self.records);p=self.root/f"layer-{i:03}.png"
        im=Image.new("RGBA",(size,size),(0,0,0,0))
        if rect is not None: ImageDraw.Draw(im).rectangle(rect,fill=color)
        else: im.paste(color,(0,0,size,size))
        im.save(p)
        self.records.append({"name":name,"file":p.name})
    def skies(self,size=460):
        for i,p in enumerate(studio.PERIODS):
            self.layer("sky."+p,color=(8+i*8,64,112,255),size=size)
    def project(self,size=460):
        p=self.root/"layers.json"
        p.write_text(json.dumps(dict(format="prism-ps-export",version=1,width=size,height=size,
                                    order="back-to-front",layers=self.records)))
        return studio.read_project(p)
    def test_position_z_alpha_and_c_runtime(self):
        self.skies()
        self.layer("tree",(20,100,89,179),color=(0,255,0,128))
        self.layer("cat",(40,130,109,199),color=(255,0,0,255))
        self.layer("ui.clock",(15,55,195,120))
        layers=self.project()
        doc,_,sprites,worst,states=studio.describe(layers)
        self.assertEqual([(e["x"],e["y"],e["width"],e["height"]) for _,e in sprites],[(20,100,70,80),(40,130,70,70)])
        self.assertEqual(doc["ui"]["clock"],[15,55,181,66])
        self.assertEqual(studio.preview(layers,1,1,False).getpixel((60,160)),(255,0,0,255))
        self.assertEqual(len(states),70)
        out=self.root/"prism.storybook";rep=studio.pack(layers,out)
        self.assertEqual(rep["peak_expanded_bytes_with_reserve"],studio.BG_BYTES+studio.RESERVE+(70*80+70*70)*4)
        self.assertEqual((out/"layers/ly-005.rgb565a8").read_bytes()[:3],bytes([0xe0,0x07,128]))
        self.assertEqual((out/"backgrounds/bg-morning.rgb565").stat().st_size,423200)
        with self.assertRaises(FileExistsError):studio.pack(layers,out)
        fw=os.environ.get("PRISM_FIRMWARE_TEST")
        if fw:
            import sys
            sys.path.insert(0,str(Path(fw)/"tests"))
            from test_theme_scene import SceneTest,Manifest,Plan,Check
            SceneTest.setUpClass()
            try:
                raw=(out/"manifest.json").read_bytes();buf=C.create_string_buffer(raw);m=Manifest()
                self.assertTrue(SceneTest.parse(buf,len(raw),C.byref(m)))
                @Check
                def check(_,path,size):
                    f=out/path.decode();return f.is_file() and f.stat().st_size==size
                self.assertTrue(SceneTest.check_assets(C.byref(m),check,None))
                peak=C.c_uint32()
                self.assertTrue(SceneTest.desktop_cache_for(C.byref(m),2*1024*1024,C.byref(peak)))
                self.assertEqual(peak.value,rep["peak_expanded_bytes_with_reserve"])
                for minute in (360,600,900,1110,1320):
                    for weather in range(7):
                        for playing in (False,True):
                            p=Plan();self.assertTrue(SceneTest.plan(C.byref(m),minute,weather,playing,C.byref(p)))
                            self.assertEqual(p.sprite_mask,3)
            finally:SceneTest.doClassCleanups()
    def test_exclusive_period_and_weather(self):
        self.skies()
        self.layer("tree@p=dawn+morning",(10,100,59,199))
        self.layer("tree@p=afternoon+dusk+night",(10,100,59,199),color=(0,255,0,255))
        self.layer("cloud@w=rain+snow",(100,100,149,149))
        layers=self.project();_,_,_,_,states=studio.describe(layers)
        self.assertEqual(len(states),70)
        self.assertEqual(studio.preview(layers,1,1,False).getpixel((20,110)),(255,0,0,255))
        self.assertEqual(studio.preview(layers,4,1,False).getpixel((20,110)),(0,255,0,255))
        self.assertNotEqual(studio.preview(layers,1,1,False).getpixel((110,110)),(255,0,0,255))
        self.assertEqual(studio.preview(layers,1,4,False).getpixel((110,110)),(255,0,0,255))
        p=self.root/"scene-settings.json"
        layers[-1].options["motion"]="sway-x";layers[-1].options["travel"]=12;layers[-1].options["cycle_ms"]=2000
        studio.write_settings(p,layers,"prism.storybook",2,2)
        new=self.project();studio.apply_settings(p,new)
        self.assertEqual(new[-1].options,layers[-1].options)
    def test_nine_times_eight_assets_and_runtime(self):
        from time_axis import AUTHOR, NINE, at_minute, author_bit, choose_axis
        for i,p in enumerate(dict.fromkeys(r[2] for r in NINE)):
            self.layer("sky."+p,color=(8+i*16,64,112,255))
        self.layer("grass@lit=1",(10,100,49,129),color=(0,255,0,255))
        self.layer("shadow@p=dawn+sunrise+morning+noon+afternoon+evening+dusk",(80,100,89,109))
        layers=self.project();doc,_,_,_,states=studio.describe(layers)
        self.assertEqual(len(states),126)
        self.assertEqual(doc["timeline"][2][1],doc["timeline"][4][1])
        self.assertNotEqual(doc["timeline"][2][3],doc["timeline"][4][3])
        self.assertEqual(doc["layers"][0]["periods"],511)
        self.assertEqual(doc["layers"][1]["periods"],127)
        self.assertEqual(doc["layers"][0]["lit"],1)
        self.assertEqual(studio.preview(layers,AUTHOR.index("morning"),1,False).getpixel((0,0)),
                         studio.preview(layers,AUTHOR.index("afternoon"),1,False).getpixel((0,0)))
        self.assertNotEqual(studio.preview(layers,AUTHOR.index("morning"),1,False).getpixel((20,110)),
                            studio.preview(layers,AUTHOR.index("afternoon"),1,False).getpixel((20,110)))
        out=self.root/"prism.storybook";rep=studio.pack(layers,out)
        self.assertEqual(len(list((out/"backgrounds").glob("*.rgb565"))),8)
        self.assertFalse((out/"backgrounds/bg-afternoon.rgb565").exists())
        rows=choose_axis(layers)
        self.assertEqual(at_minute(rows,0)[0],"night")
        self.assertEqual(at_minute(rows,810)[0],"afternoon")
        cfg=self.root/"scene-settings.json"
        rows[4][1]=825
        studio.write_settings(cfg,layers,"prism.storybook",2,2,axis=rows)
        self.assertEqual(studio.apply_settings(cfg,self.project())["timeline"],rows)
        fw=os.environ.get("PRISM_FIRMWARE_TEST")
        if fw:
            import sys
            sys.path.insert(0,str(Path(fw)/"tests"))
            from test_theme_scene import SceneTest,Manifest,Plan,Check
            SceneTest.setUpClass()
            try:
                raw=(out/"manifest.json").read_bytes();m=Manifest()
                self.assertTrue(SceneTest.parse(C.create_string_buffer(raw),len(raw),C.byref(m)))
                self.assertEqual(m.period_count,9)
                self.assertEqual(m.backgrounds[2].value,m.backgrounds[4].value)
                self.assertEqual(m.night_mask,384)
                @Check
                def check(_,path,size):
                    f=out/path.decode();return f.is_file() and f.stat().st_size==size
                self.assertTrue(SceneTest.check_assets(C.byref(m),check,None))
                for minute in range(1440):
                    plan=Plan();self.assertTrue(SceneTest.plan(C.byref(m),minute,1,False,C.byref(plan)))
                    self.assertEqual(plan.sprite_mask,1 if plan.period>=7 else 3)
            finally: SceneTest.doClassCleanups()

    def test_short_names_and_explicit_overrides(self):
        for name,role,slot,mask,tint in (
            ("grass_1.day","ground",0,studio.DAY,1),
            ("bigtree.right.night","tree",0,studio.NIGHT,0),
            ("tree.left.day","tree",0,studio.DAY,1),
            ("character.girl.day","character",1,studio.DAY,1),
            ("character.cat.night","character",2,studio.NIGHT,0)):
            o=studio.default_options(name)
            studio.check_options(name,o)
            self.assertEqual((o["role"],o["slot"],o["variant"],o["periods"],o["lit"]),
                             (role,slot,int(bool(slot)),mask,tint))
        o=studio.default_options("character.girl.day@p=night@lit=0@slot=2@variant=3")
        self.assertEqual((o["periods"],o["lit"],o["slot"],o["variant"]),(16,0,2,3))
        self.assertEqual(studio.default_options("character.cat@slot=0")["variant"],0)
        self.assertEqual(studio.default_options("decoration.music")["when"],"playing")
        self.assertEqual(studio.default_options("decoration.music@when=always")["when"],"always")
        self.assertEqual(studio.default_options("sky.rain.night")["kind"],"sky.rain-night")
        self.assertEqual(studio.default_options("sky.snow.day")["kind"],"sky.snow")

    def test_batch_edits_are_atomic_and_preserve_geometry(self):
        from copy import deepcopy
        self.skies()
        self.layer("grass_1.day",(10,100,25,119))
        self.layer("bigtree.right.day",(50,100,79,129))
        self.layer("character.girl.day",(100,100,129,129))
        layers=self.project()
        layers[5].options.update(motion="path",track=[[0,18,115,1000,255],[1000,22,115,1000,255]],anchor=[500,500])
        before=[deepcopy(l.options) for l in layers]
        geometry=[(l.name,l.file,l.bbox,id(l.image)) for l in layers]
        studio.edit_selected(layers,[5,6],{"periods":studio.NIGHT,"lit":0})
        self.assertEqual(geometry,[(l.name,l.file,l.bbox,id(l.image)) for l in layers])
        self.assertEqual(layers[5].options["track"],before[5]["track"])
        self.assertEqual(layers[5].options["anchor"],before[5]["anchor"])
        self.assertEqual(layers[5].options["weather"],before[5]["weather"])
        self.assertEqual(layers[7].options,before[7])
        snapshot=[deepcopy(l.options) for l in layers]
        with self.assertRaises(ValueError):studio.edit_selected(layers,[5,0],{"periods":studio.DAY})
        with self.assertRaises(ValueError):studio.edit_selected(layers,[5,6],{"periods":0})
        with self.assertRaises(ValueError):studio.edit_selected(layers,[5,7],{"role":"ground"})
        self.assertEqual([l.options for l in layers],snapshot)
        studio.edit_selected(layers,[5,6],infer=True)
        self.assertEqual(layers[5].options,before[5])
        self.assertEqual(layers[6].options,before[6])
        studio.edit_selected(layers,[5,6],{"periods":studio.ALL})
        config=self.root/"scene-settings.json"
        studio.write_settings(config,layers,"prism.storybook",1,2)
        new=self.project();studio.apply_settings(config,new)
        self.assertEqual([l.options for l in new],[l.options for l in layers])

    def test_nine_periods_weather_backgrounds_no_resident_growth(self):
        from time_axis import AUTHOR,NINE
        for p in dict.fromkeys(r[2] for r in NINE):
            self.layer("sky."+p,color=(20,100,150,255))
        # Distinct skies to verify the four weather/day-night states.
        colors={"rain.day":(60,70,80,255),"rain.night":(10,20,30,255),
                "snow.day":(210,220,230,255),"snow.night":(35,45,65,255)}
        for sky,color in colors.items():self.layer("sky."+sky,color=color)
        for slot in ("girl","cat"):
            for phase,col in (("day",(255,0,0,255)),("night",(0,0,255,255))):
                self.layer(f"character.{slot}.{phase}",(50 if slot=="girl" else 90,200,65 if slot=="girl" else 105,219),color=col)
        layers=self.project()
        doc,_,_,worst,_=studio.describe(layers,renderer="2d")
        no_weather=[l for l in layers if l.options["kind"] not in ("sky.rain","sky.snow","sky.rain-night","sky.snow-night")]
        self.assertEqual(worst["bytes"],studio.describe(no_weather,renderer="2d")[3]["bytes"])
        self.assertEqual([l["periods"] for l in doc["layers"]],[127,384,127,384])
        self.assertEqual(len(doc["weather_sky"]),4)
        for p in AUTHOR:
            night=p in ("twilight","night")
            for w in ("rain","snow"):
                im=studio.preview(layers,AUTHOR.index(p),studio.WEATHERS.index(w),False)
                self.assertEqual(im.getpixel((0,0)),colors[w+(".night" if night else ".day")])
        out=self.root/"prism.storybook";rep=studio.pack(layers,out,renderer="2d")
        for path in doc["weather_sky"].values():self.assertEqual((out/path).stat().st_size,studio.BG_BYTES)
        self.assertEqual(rep["peak_expanded_bytes_with_reserve"],worst["bytes"])
        fw=os.environ.get("PRISM_FIRMWARE_TEST")
        if fw:
            import sys
            sys.path.insert(0,str(Path(fw)/"tests"))
            from test_theme_scene import SceneTest,Manifest,Plan,Check
            SceneTest.setUpClass()
            try:
                raw=(out/"manifest.json").read_bytes();m=Manifest()
                self.assertTrue(SceneTest.parse(C.create_string_buffer(raw),len(raw),C.byref(m)))
                @Check
                def check(_,path,size):
                    f=out/path.decode();return f.is_file() and f.stat().st_size==size
                self.assertTrue(SceneTest.check_assets(C.byref(m),check,None))
                for minute in range(1440):
                    for w in (1,4,5):
                        plan=Plan();self.assertTrue(SceneTest.plan(C.byref(m),minute,w,False,C.byref(plan)))
                        night=bool(m.night_mask & (1<<plan.period))
                        expected=m.backgrounds[plan.period].value if w==1 else doc["weather_sky"][("rain" if w==4 else "snow")+("-night" if night else "")].encode()
                        self.assertEqual(SceneTest.background(C.byref(m),plan.period,w),expected)
                        self.assertEqual(plan.sprite_mask,10 if night else 5)
            finally:SceneTest.doClassCleanups()

    def test_optional_weather_background_keeps_five_periods_and_rejects_bad_alpha(self):
        self.skies();self.layer("sky.rain",color=(60,80,100,255))
        layers=self.project();doc,_,_,_,states=studio.describe(layers)
        self.assertEqual(len(states),70)
        self.assertIn("sky",doc)
        self.assertEqual(studio.preview(layers,4,4,False).getpixel((0,0)),(60,80,100,255))
        layers[-1].image.putpixel((0,0),(0,0,0,0))
        with self.assertRaisesRegex(ValueError,"opaque"):studio.describe(layers)

    def test_high_res_position(self):
        self.skies(920);self.layer("girl",(200,400,499,799),size=920)
        layers=self.project(920);_,_,sprites,_,_=studio.describe(layers)
        e=sprites[0][1]
        # Lanczos antialiasing extends the visible edge slightly; the source
        # canvas itself is scaled as a whole, never separately aligned.
        self.assertLessEqual(abs(e["x"]-100),3);self.assertLessEqual(abs(e["y"]-200),3)
        self.assertLessEqual(abs(e["width"]-150),6)
    def test_budget_refusal(self):
        self.skies()
        for i in range(3): self.layer(f"large{i}")
        layers=self.project()
        with self.assertRaisesRegex(ValueError,"Cache limit"):studio.describe(layers,cache=2)
        studio.describe(layers,cache=3)
    def test_wrong_geometry_or_invalid_sky(self):
        self.skies();self.layer("cloud",(400,200,459,229))
        layers=self.project();layers[-1].options.update(motion="sway-x",travel=1,cycle_ms=1500)
        with self.assertRaisesRegex(ValueError,"exceeds screen"):studio.describe(layers)
        layers[-1].options.update(motion="still",travel=0,cycle_ms=0)
        with self.assertRaisesRegex(ValueError,"behind"):studio.describe([layers[-1]]+layers[:-1])
        layers[0].image.putpixel((0,0),(0,0,0,0))
        with self.assertRaisesRegex(ValueError,"opaque"):studio.describe(layers)
    def test_manual_index(self):
        im=Image.new("RGBA",(460,460))
        im.save(self.root/"002-cat.png");im.save(self.root/"001-tree.png")
        path=index_folder(self.root)
        layers=studio.read_project(path)
        self.assertEqual([l.name for l in layers],["tree","cat"])
    def test_reject_path_escape(self):
        self.skies();self.records[-1]["file"]="../bad.png"
        with self.assertRaisesRegex(ValueError,"Invalid"):self.project()

if __name__=="__main__":unittest.main(verbosity=2)
