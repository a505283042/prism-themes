"""Generate an original diagnostic scene for the path editor, not production art."""
from pathlib import Path
import argparse
import json
from PIL import Image,ImageDraw
import studio

def make_demo(root):
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=False)
    records=[]
    def save(name,im):
        f=f"layer-{len(records):03}.png";im.save(root/f)
        records.append({"name":name,"file":f})
    for label,bg in zip(studio.PERIODS,("#f2c685","#a6d3df","#b7ddd6","#d2a9ad","#324b6c")):
        im=Image.new("RGBA",(460,460),bg)
        d=ImageDraw.Draw(im)
        d.polygon([(0,350),(85,250),(155,350),(245,230),(350,350),(460,260),(460,459),(0,459)],fill="#6c9889")
        d.rectangle((0,390,459,459),fill="#4a7564")
        save("sky."+label,im)
    im=Image.new("RGBA",(460,460));d=ImageDraw.Draw(im)
    d.polygon([(85,226),(50,200),(55,223),(38,229),(82,241)],fill="#7e5a3f",outline="#493a2e")
    d.polygon([(87,235),(103,197),(116,231)],fill="#c19b6c",outline="#493a2e")
    d.ellipse((82,224,121,245),fill="#c79458",outline="#493a2e",width=2)
    d.ellipse((112,215,130,234),fill="#dfb581",outline="#493a2e",width=2)
    d.ellipse((123,220,126,223),fill="#30251c")
    d.polygon([(130,223),(139,227),(130,230)],fill="#ecb83f")
    save("effect.bird",im)
    im=Image.new("RGBA",(460,460));d=ImageDraw.Draw(im)
    d.rectangle((338,205,368,407),fill="#685c42")
    d.ellipse((286,150,428,290),fill="#507860",outline="#41654f",width=3)
    save("tree.front",im)
    path=root/"layers.json"
    path.write_text(json.dumps(dict(format="prism-ps-export",version=1,order="back-to-front",width=460,height=460,layers=records),indent=2),encoding="utf-8")
    layers=studio.read_project(path);bird=layers[-2]
    from path_motion import crossing_track
    bird.options.update(motion="path",anchor=[500,500],track=crossing_track(bird.bbox,[500,500]))
    studio.write_settings(root/"scene-settings.json",layers,"prism.path-demo",1,2,renderer="2d")
    return path

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True,help="new project directory")
    print(make_demo(p.parse_args().out))
