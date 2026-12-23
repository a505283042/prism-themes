"""Fallback for manually exported full-canvas PNG files.
Name them 000-sky.dawn.png, 001-sky.morning.png, ... 010-tree.png, etc.
Numbers increase from back to front. No cropping or flattening.
"""
import argparse, json, re
from pathlib import Path
from PIL import Image

def index_folder(folder):
    folder=Path(folder).resolve(); target=folder/"layers.json"
    if target.exists(): raise FileExistsError(f"Won't overwrite {target}")
    records=[];size=None;seen=set();names=set()
    for path in folder.glob("*.png"):
        m=re.fullmatch(r"(\d{3})-(.+)\.png",path.name,re.I)
        if not m: raise ValueError("Invalid filename, use NNN-layername.png: "+path.name)
        n=int(m[1]);name=m[2]
        if n in seen or name in names: raise ValueError("Duplicate number/name: "+path.name)
        seen.add(n);names.add(name)
        with Image.open(path) as im:
            if im.format!="PNG" or (size and size!=im.size):raise ValueError("All PNGs must have the same original canvas size")
            size=im.size
        # Studio permits only ASCII safe basenames; keep name Unicode in metadata
        # and use a distinct, simple output filename by copying into a new folder if needed.
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.png",path.name,re.I):
            raise ValueError("Manual index requires ASCII filename (JSX auto export supports Chinese names): "+path.name)
        records.append((n,dict(name=name,file=path.name,visible_in_ps=True)))
    if not size or not 1<=len(records)<=128 or size[0]!=size[1] or not 460<=size[0]<=4096:
        raise ValueError("Use 1–128 square, 460–4096 px full-canvas PNGs")
    doc=dict(format="prism-ps-export",version=1,width=size[0],height=size[1],
             order="back-to-front",layers=[row for _,row in sorted(records)])
    with target.open("x",encoding="utf-8") as out:json.dump(doc,out,ensure_ascii=False,indent=2)
    return target
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("folder",type=Path)
    print(index_folder(p.parse_args().folder))
