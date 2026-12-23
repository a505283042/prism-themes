"""Prism Scene Studio v0.7: Photoshop layers / video sprite clips -> schema 2.
Python 3.10+ and Pillow. UI via Tkinter; CLI is usable headlessly.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import time
import shutil
import tempfile
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageCms, ImageDraw
from path_motion import DEFAULT_ANCHOR, validate_track, pose_at
from time_axis import AUTHOR, LABELS, ALL, FIVE, NINE, old_mask, runtime_mask, choose_axis, validate_axis, at_minute, author_bit

SIZE = 460
PERIODS = ("dawn", "morning", "afternoon", "dusk", "night")
PERIOD_LABELS = ("清晨", "上午", "午后", "黄昏", "夜晚")
WEATHERS = ("unknown","clear","cloudy","overcast","rain","snow","fog")
WEATHER_LABELS = ("未知","晴","多云","阴","雨","雪","雾")
ROLES = ("celestial","cloud","landscape","tree","ground","character","foreground","weather","effect")
MOTIONS = ("still","sway-x","sway-y","path")
SLOTS = ("brand","clock","date","status","apps","settings","rescue","catalog")
DEFAULT_UI = {
    "brand":[34,16,160,32],"clock":[34,64,185,56],"date":[35,124,210,29],
    "status":[264,18,188,24],"apps":[75,419,96,32],"settings":[182,419,96,32],
    "rescue":[289,419,96,32],"catalog":[20,157,420,246],
    "day_text":0x262117,"night_text":0xfff2ce,"panel_bg":0x2d281f,
    "panel_fg":0xfff3d8,"panel_surface":0x564737,"panel_accent":0x98764e,
}
BG_BYTES=SIZE*SIZE*2
RESERVE=16*1024
WEATHER_SKIES=("rain","snow","rain-night","snow-night")
SKY_ALIASES={"sky."+w+"."+phase:"sky."+w+("-night" if phase=="night" else "")
             for w in ("rain","snow") for phase in ("day","night")}
DAY=ALL ^ (author_bit("twilight") | author_bit("night"))
NIGHT=ALL ^ DAY
PERIOD_PRESETS={"全天":ALL,"白天":DAY,"夜晚":NIGHT}
KINDS=("sprite", "skip")+tuple("sky."+p for p in AUTHOR+WEATHER_SKIES)+tuple("ui."+s for s in SLOTS)
SET_KEYS={"kind","role","periods","weather","when","motion","travel","cycle_ms","slot","variant"}
LEGACY_KEYS=SET_KEYS-{"slot","variant"}
PATH_FIELDS={"track","anchor"}
RENDERERS=("lvgl","2d")

def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def default_options(name):
    bits=name.split("@")
    base=bits[0].strip().lower()
    base=SKY_ALIASES.get(base,base)
    kind=base if base in KINDS else "skip" if base.startswith(("skip.","skip:")) else "sprite"
    role=next((role for role in ROLES if base==role or base.startswith(role+".")), "landscape")
    opt=dict(kind=kind,role=role,periods=ALL,weather=127,when="always",
             motion="still",travel=0,cycle_ms=0,slot=0,variant=0)
    # Authoring shorthand only. Original layer name never becomes an asset path.
    if kind=="sprite":
        suffix=base.rsplit(".",1)[-1]
        stem=base.rsplit(".",1)[0] if suffix in ("day","night") else base
        if suffix=="day":opt.update(periods=DAY,lit=1)
        elif suffix=="night":opt.update(periods=NIGHT,lit=0)
        if stem.startswith(("grass_","grass.","grass-")) or stem=="grass":opt["role"]="ground"
        elif stem.startswith("bigtree."):opt["role"]="tree"
        actor={"character.girl":1,"character.boy":1,"character.person":1,
               "character.cat":2,"character.dog":2,"character.pet":2}.get(stem)
        if actor:opt.update(role="character",slot=actor,variant=1)
        if stem=="decoration.music":opt.update(role="effect",when="playing")
    tags=set()
    for bit in bits[1:]:
        key,sep,value=bit.partition("=")
        if not sep: raise ValueError(f"{name}: use @p=dawn+night or @w=clear+cloudy")
        tags.add(key)
        if key=="p": opt["periods"]=sum(1<<AUTHOR.index(v) for v in set(value.split("+")))
        elif key=="w": opt["weather"]=sum(1<<WEATHERS.index(v) for v in set(value.split("+")))
        elif key=="role": opt["role"]=value
        elif key=="when": opt["when"]=value
        elif key=="slot": opt["slot"]=int(value)
        elif key=="variant": opt["variant"]=int(value)
        elif key=="lit": opt["lit"]=int(value)
        else: raise ValueError(f"{name}: unknown layer tag {key}")
    if "slot" in tags and opt["slot"]==0 and "variant" not in tags:opt["variant"]=0
    if "role" in tags and opt["role"]!="character" and not tags.intersection(("slot","variant")):
        opt.update(slot=0,variant=0)
    return opt

@dataclass
class Layer:
    name: str
    file: str
    image: Image.Image
    bbox: tuple[int,int,int,int] | None
    options: dict
    frames: tuple[Image.Image,...]=()
    fps: int=0
    clip_path: Path | None=None
    clip_replace: bool=False
    source_bbox: tuple[int,int,int,int] | None=None
    auto_fit: bool=False

def add_animation(layers,clip_path,target=None,name=None,fit=True):
    from animation import load_clip,refit_clip,has_transparency
    path=Path(clip_path).resolve()
    clip=load_clip(path)
    if target is not None:
        i=next((i for i,l in enumerate(layers) if l.name==target),None)
        if i is None: raise ValueError(f"找不到替换图层：{target}")
        old=layers[i]
        if old.options["kind"]!="sprite": raise ValueError("只能替换 sprite 图层，不能替换天空/UI。")
        original=old.source_bbox or old.bbox
        if fit and original:
            # A fully opaque replacement of an originally transparent sprite is usually
            # a failed color key / lost alpha, not a scene positioning problem.
            if not has_transparency(clip) and old.image.getchannel("A").getextrema()[0]==0:
                raise ValueError("动画完全不透明。请检查绿幕色键或视频 Alpha；若确需不透明素材，可选择保留动画原坐标。")
            x,y,r,b=original
            clip=refit_clip(clip,(x,y,r-x,b-y))
        frames=tuple(clip.full_canvas(i) for i in range(len(clip.images)))
        new=Layer(old.name,old.file,frames[0],clip.bbox,deepcopy(old.options),frames,clip.fps,
                  path,old.clip_replace if old.clip_path else True,original,bool(fit and (not old.clip_path or old.clip_replace)))
        validate_path_layer(new)
        layers[i]=new
    else:
        name=(name or path.parent.name).strip()
        if not name or any(l.name==name for l in layers): raise ValueError("新动画图层名称不能为空或重复。")
        opts=default_options(name)
        frames=tuple(clip.full_canvas(i) for i in range(len(clip.images)))
        new=Layer(name,path.name,frames[0],clip.bbox,opts,frames,clip.fps,path,False)
        layers.append(new)
    return new

def read_image(path, expected):
    with Image.open(path) as src:
        if src.format!="PNG" or src.size!=expected:
            raise ValueError(f"{path.name}: must be a full-canvas PNG, size {expected}")
        rgba=src.convert("RGBA")
        icc=src.info.get("icc_profile")
        if icc:
            import io
            try:
                rgb=ImageCms.profileToProfile(rgba.convert("RGB"),ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                              ImageCms.createProfile("sRGB"),outputMode="RGB")
                rgb.putalpha(rgba.getchannel("A")); rgba=rgb
            except Exception as e:
                raise ValueError(f"{path.name}: invalid/unsupported ICC profile; export sRGB PNG") from e
        if rgba.size!=(SIZE,SIZE):
            rgba=rgba.resize((SIZE,SIZE),Image.Resampling.LANCZOS)
        return rgba

def read_project(path):
    path=Path(path).resolve(); root=path.parent
    doc=load_json(path)
    if (doc.get("format")!="prism-ps-export" or doc.get("version")!=1 or
            doc.get("order")!="back-to-front"):
        raise ValueError("Not a Prism Photoshop export (layers.json)")
    w,h=doc["width"],doc["height"]
    if type(w)!=int or type(h)!=int or w!=h or not 460<=w<=4096:
        raise ValueError("Use a square 460–4096 px canvas.")
    records=doc["layers"]
    if not isinstance(records,list) or not 1<=len(records)<=128:
        raise ValueError("Need 1–128 root-layer exports.")
    layers=[]; names=set(); files=set()
    for row in records:
        name,rel=row["name"],row["file"]
        if not isinstance(name,str) or not name or name in names:
            raise ValueError(f"Missing or duplicate layer name: {name!r}")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.png",rel,re.I) or rel.lower() in files:
            raise ValueError(f"Invalid or duplicate PNG filename: {rel}")
        f=root/rel
        if f.is_symlink() or not f.is_file():
            raise ValueError(f"Missing or linked PNG: {rel}")
        names.add(name); files.add(rel.lower())
        im=read_image(f,(w,h))
        layers.append(Layer(name,rel,im,im.getchannel("A").getbbox(),default_options(name)))
    return layers

def write_settings(path,layers,theme,version,cache,colors=None,renderer="lvgl",axis=None):
    doc={"format":"prism-scene-studio","version":1,"theme":theme,"theme_version":version,
         "cache_mib":cache,"renderer":renderer,"period_schema":2,"layers":{l.name:l.options for l in layers}}
    if axis is not None: doc["timeline"]=validate_axis(axis)
    clips=[]
    for l in layers:
        if not l.clip_path: continue
        try: rel=os.path.relpath(l.clip_path,Path(path).resolve().parent)
        except ValueError: rel=str(l.clip_path) # Windows separate volumes.
        clips.append({"layer":l.name,"clip":rel,"replace":l.clip_replace,"fit":l.auto_fit})
    if clips:doc["animations"]=clips
    if colors is not None: doc["colors"]=colors
    Path(path).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def apply_settings(path,layers):
    doc=load_json(path)
    if doc.get("format")!="prism-scene-studio" or doc.get("version")!=1:
        raise ValueError("Not a Scene Studio settings file")
    if "timeline" in doc: validate_axis(doc["timeline"])
    known=doc.get("layers",{})
    # Stage all changes on a shallow copy; original PNGs remain untouched.
    work=[Layer(l.name,l.file,l.image,l.bbox,deepcopy(l.options),l.frames,l.fps,l.clip_path,l.clip_replace,l.source_bbox,l.auto_fit)
          for l in layers]
    clips=doc.get("animations",[])
    if not isinstance(clips,list) or len(clips)>32: raise ValueError("Invalid animations settings")
    seen=set()
    for item in clips:
        if (set(item) not in ({"layer","clip","replace"},{"layer","clip","replace","fit"}) or type(item.get("fit",False))!=bool or not isinstance(item["layer"],str) or
                item["layer"] in seen or not isinstance(item["clip"],str) or type(item["replace"])!=bool):
            raise ValueError("Invalid animation reference")
        seen.add(item["layer"])
        ref=(Path(path).resolve().parent/item["clip"]).resolve()
        existing=next((l for l in work if l.name==item["layer"]),None)
        if existing and not item["replace"] and not existing.clip_path:
            raise ValueError("Animation layer conflicts with source project: "+item["layer"])
        if item["replace"] and not existing:
            raise ValueError("Missing source layer: "+item["layer"])
        add_animation(work,ref,target=item["layer"] if existing else None,name=item["layer"],fit=item.get("fit",False))
    pending=[]
    for l in work:
        if l.name in known:
            opt=dict(known[l.name])
            if set(opt)==LEGACY_KEYS:opt.update(slot=0,variant=0)
            if doc.get("period_schema")!=2: opt["periods"]=old_mask(opt["periods"])
            if opt.get("motion")=="path":opt.setdefault("anchor",DEFAULT_ANCHOR[:])
            check_options(l.name,opt)
            validate_path_layer(l,opt)
            pending.append((l,deepcopy(opt)))
    for l,opt in pending: l.options=opt
    layers[:]=work
    return doc

def check_options(name,o):
    expected=SET_KEYS | (PATH_FIELDS if o.get("motion")=="path" else set())
    if set(o)-{"lit"}!=expected or o["kind"] not in KINDS or o["role"] not in ROLES or o["motion"] not in MOTIONS or o["when"] not in ("always","playing"):
        raise ValueError(f"{name}: invalid layer options")
    if (type(o["slot"])!=int or not 0<=o["slot"]<=2 or type(o["variant"])!=int or
        not 0<=o["variant"]<=8 or bool(o["slot"])!=bool(o["variant"]) or
        (o["slot"] and (o["kind"]!="sprite" or o["role"]!="character"))):
        raise ValueError(f"{name}: invalid character slot/variant (0/0, or 1–2 and 1–8)")
    if "lit" in o and (type(o["lit"])!=int or o["lit"] not in (0,1)):
        raise ValueError(f"{name}: lit must be 0 or 1")
    for k,limit in (("periods",ALL),("weather",127)):
        if type(o[k])!=int or not 1<=o[k]<=limit: raise ValueError(f"{name}: {k} mask must be 1..{limit}")
    if type(o["travel"])!=int or type(o["cycle_ms"])!=int:
        raise ValueError(f"{name}: motion values must be integers")
    if o["motion"] in ("still","path"):
        if o["travel"] or o["cycle_ms"]: raise ValueError(f"{name}: still/path requires zero travel/cycle")
        if o["motion"]=="path":
            if o["kind"]!="sprite":raise ValueError("路径只能用于独立 sprite 图层。")
            validate_track(o["track"],o["anchor"])
    elif not 1<=o["travel"]<=460 or not 200<=o["cycle_ms"]<=600000:
        raise ValueError(f"{name}: invalid motion travel/cycle")

def validate_path_layer(layer,options=None):
    o=layer.options if options is None else options
    if o["motion"]!="path":return
    if not layer.bbox:raise ValueError(f"{layer.name}: 路径图层不能为空。")
    x,y,r,b=layer.bbox
    try:validate_track(o["track"],o["anchor"],r-x,b-y)
    except ValueError as e:raise ValueError(f"{layer.name}: {e}") from e

def edit_selected(layers,indices,changes=None,*,infer=False):
    """Update selected sprites atomically, without touching coordinates, clips or paths.
    Explicit name recognition re-applies only authoring properties, not motion.
    """
    indices=list(dict.fromkeys(indices))
    if not indices:raise ValueError("请先选择图层。")
    if any(type(i)!=int or not 0<=i<len(layers) for i in indices):
        raise ValueError("无效图层选择。")
    changes=dict(changes or {})
    allowed={"periods","weather","lit","when","role","slot","variant"}
    if set(changes)-allowed:raise ValueError("批量编辑不允许修改位置、用途或动画。")
    pending=[]
    for i in indices:
        l=layers[i]
        if l.options["kind"]!="sprite":raise ValueError("批量编辑仅支持 sprite；请取消选中背景/UI。")
        o=deepcopy(l.options)
        if infer:
            inferred=default_options(l.name)
            if inferred["kind"]!="sprite":raise ValueError(f"{l.name}: 名称不是 sprite。")
            for k in allowed:
                if k=="lit":o[k]=inferred.get(k,0)
                else:o[k]=inferred[k]
        o.update(changes)
        check_options(l.name,o);validate_path_layer(l,o)
        pending.append((l,o))
    for l,o in pending:l.options=o

def validate_ui(ui):
    for slot in SLOTS:
        x,y,w,h=ui[slot]
        if not (0<=x<=460-w and 0<=y<=460-h and 0<w<=460 and 0<h<=460):
            raise ValueError(f"UI {slot}: rectangle out of screen")
    def overlap(a,b):
        x,y,w,h=a; u,v,j,k=b
        return x<u+j and u<x+w and y<v+k and v<y+h
    keys=("apps","settings","rescue")
    for i,k in enumerate(keys):
        if ui[k][2]<64 or ui[k][3]<32:
            raise ValueError(f"UI {k}: at least 64×32")
        if any(overlap(ui[k],ui[p]) for p in keys[:i]) or overlap(ui[k],ui["catalog"]):
            raise ValueError(f"UI {k}: overlaps another action or catalog")
    if ui["catalog"][2]<160 or ui["catalog"][3]<96: raise ValueError("UI catalog: at least 160×96")

def active(o,period,weather,playing):
    return bool(o["periods"] & (1<<period) and o["weather"] & (1<<weather)
                and (o["when"]!="playing" or playing))

def describe(layers,theme="prism.storybook",version=1,cache=2,colors=None,renderer="lvgl",axis=None):
    if not re.fullmatch(r"prism\.[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*",theme) or len(theme)>=48 or theme=="prism.scene":
        raise ValueError("Invalid theme ID; use prism.my-theme")
    if type(version)!=int or not 1<=version<=0x7fffffff: raise ValueError("Invalid theme version")
    if type(cache)!=int or cache not in (1,2,3): raise ValueError("Cache must be 1, 2 or 3 MiB")
    if renderer not in RENDERERS:raise ValueError("Unknown renderer")
    rows=choose_axis(layers,axis)
    ui=deepcopy(DEFAULT_UI); skies={}; weather_skies={}; sprites=[]; seen_ui=set(); first_sprite=None
    if colors:
        for k,v in colors.items():
            if k not in DEFAULT_UI or k in SLOTS or type(v)!=int or not 0<=v<=0xffffff:
                raise ValueError("Invalid system UI color")
            ui[k]=v
    for index,l in enumerate(layers):
        o=l.options; check_options(l.name,o); kind=o["kind"]
        if kind=="skip": continue
        if l.bbox is None: raise ValueError(f"{l.name}: transparent/empty PNG; mark skip or fix source")
        x,y,r,b=l.bbox; w=r-x; h=b-y
        if l.frames and kind!="sprite": raise ValueError("Animation can only be used as a sprite")
        if kind.startswith("sky."):
            p=kind[4:]
            dest=weather_skies if p in WEATHER_SKIES else skies
            if p in dest: raise ValueError(f"Duplicate sky slot: {p}")
            if first_sprite is not None: raise ValueError(f"{l.name}: all skies must be behind every sprite in Photoshop")
            if l.image.getchannel("A").getextrema()!=(255,255):
                raise ValueError(f"{l.name}: sky must be fully opaque, cover entire canvas")
            dest[p]=l
        elif kind.startswith("ui."):
            slot=kind[3:]
            if slot in seen_ui: raise ValueError(f"Duplicate UI guide: {slot}")
            seen_ui.add(slot); ui[slot]=[x,y,w,h]
        else:
            first_sprite=index if first_sprite is None else first_sprite
            if o["motion"]=="path":
                if renderer!="2d":raise ValueError(f"{l.name}: 路径动画必须选择 2d renderer (d.7+)。")
                validate_path_layer(l)
            elif o["motion"]!="still":
                room=(SIZE-r) if o["motion"]=="sway-x" else (SIZE-b)
                if o["travel"]>room: raise ValueError(f"{l.name}: motion exceeds screen by {o['travel']-room} px")
            if l.frames:
                if not 2<=len(l.frames)<=64 or not 1<=l.fps<=10 or any(im.size!=(SIZE,SIZE) for im in l.frames):
                    raise ValueError("Invalid animation frames or FPS")
                if any(not im.getchannel("A").getbbox() for im in l.frames):
                    raise ValueError("Animation has an empty frame")
            entry=dict(path=f"layers/ly-{index:03}.rgb565a8",x=x,y=y,width=w,height=h,
                       frames=len(l.frames) or 1,fps=l.fps if l.frames else 0,
                       **{k:o[k] for k in LEGACY_KEYS if k!="kind"})
            entry["periods"]=runtime_mask(o["periods"],rows)
            if not entry["periods"]: raise ValueError(f"{l.name}: 没有任何启用时段")
            if o.get("lit",0):entry["lit"]=1
            if o["slot"]:entry.update(slot=o["slot"],variant=o["variant"])
            if o["motion"]=="path":entry.update(track=deepcopy(o["track"]),anchor=o["anchor"][:])
            sprites.append((l,entry))
    missing={r[2] for r in rows}-set(skies)
    if missing: raise ValueError("Missing sky: "+", ".join(sorted(missing)))
    if len(sprites)>32: raise ValueError(f"{len(sprites)} sprites exceed engine maximum 32; group static elements or reduce variants")
    validate_ui(ui)
    # Slots are mutually exclusive variants; preserve each slot as a single
    # contiguous painter band, and require each variant in every scene state.
    slot_sets={1:set(),2:set()};closed=set();previous=0
    for l,e in sprites:
        slot=e.get("slot",0)
        if previous and previous!=slot:closed.add(previous)
        if slot in closed:raise ValueError(f"{l.name}: slot painter band must be contiguous")
        if slot:slot_sets[slot].add(e["variant"])
        previous=slot
    for variants in slot_sets.values():
        if variants and variants!=set(range(1,max(variants)+1)):
            raise ValueError("Actor variant numbering must be consecutive from 1")
    states=[]
    for p in range(len(rows)):
        for w in range(7):
            for playing in (False,True):
                enabled=[(l,e) for l,e in sprites if active(e,p,w,playing)]
                def pixels(e):return e["width"]*e["height"]*min(e["frames"],2)
                px=sum(pixels(e) for _,e in enabled if not e.get("slot"))
                actual=[l.name for l,e in enabled if not e.get("slot")]
                for slot,variants in slot_sets.items():
                    counts=[]
                    for variant in sorted(variants):
                        members=[(l,e) for l,e in enabled if e.get("slot")==slot and e.get("variant")==variant]
                        if not members:raise ValueError(f"Slot {slot} variant {variant} is missing in a scene state")
                        counts.append((sum(pixels(e) for _,e in members),[l.name for l,_ in members]))
                    if counts:
                        peak,names=max(counts,key=lambda it:it[0]);px+=peak;actual.extend(names)
                states.append({"period":rows[p][0],"weather":WEATHERS[w],"playing":playing,
                               "bytes":BG_BYTES+RESERVE+4*px+(BG_BYTES if renderer=="2d" else 0),
                               "active":actual})
    worst=max(states,key=lambda s:s["bytes"])
    if worst["bytes"]>cache*1024*1024:
        raise ValueError(f"Cache limit {cache} MiB exceeded: {worst['bytes']/1048576:.2f} MiB, {worst['period']}/{worst['weather']}; trim layers or choose 3 MiB")
    manifest=dict(schema=2,kind="desktop-scene",id=theme,version=version,board="fakepod-s31",
                  width=SIZE,height=SIZE,layers=[e for _,e in sprites],ui=ui)
    if rows==[list(r) for r in FIVE] and axis is None:
        # Prior schema-2 five-state export remains usable on the same engine.
        manifest["sky"]={p:f"backgrounds/bg-{p}.rgb565" for p in PERIODS}
        skies={p:skies[p] for p in PERIODS}
    else:
        assets={}; by_digest={}; paths={}
        for row in rows:
            source=row[2]
            if source in paths:continue
            digest=hashlib.sha256(skies[source].image.tobytes()).digest()
            canonical=by_digest.setdefault(digest,source)
            paths[source]=f"backgrounds/bg-{canonical}.rgb565"
            assets[canonical]=skies[source]
        manifest["timeline"]=[[start,paths[sky],rgb,amount,night]
                              for _,start,sky,rgb,amount,night in rows]
        skies=assets
    if weather_skies:
        manifest["weather_sky"]={p:f"backgrounds/bg-{p}.rgb565" for p in weather_skies}
        skies.update(weather_skies)
    raw=json.dumps(manifest,ensure_ascii=True,separators=(",",":")).encode("ascii")
    if len(raw)+1>16384: raise ValueError("Manifest exceeds engine 16 KiB")
    return manifest,skies,sprites,worst,states

def rgb565(image,alpha):
    data=image.convert("RGBA").tobytes(); stride=3 if alpha else 2
    out=bytearray(len(data)//4*stride); j=0
    for i in range(0,len(data),4):
        r,g,b,a=data[i:i+4]; n=((r>>3)<<11)|((g>>2)<<5)|(b>>3)
        if alpha and not a: n=0
        out[j]=n&255; out[j+1]=n>>8
        if alpha: out[j+2]=a
        j+=stride
    return bytes(out)

def pack(layers,out,theme="prism.storybook",version=1,cache=2,colors=None,renderer="lvgl",axis=None):
    doc,skies,sprites,worst,states=describe(layers,theme,version,cache,colors,renderer,axis)
    out=Path(out).resolve()
    if out.name!=theme: raise ValueError(f"Output directory basename must be {theme}")
    if out.exists(): raise FileExistsError(f"Won't overwrite {out}")
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".prism-stage-",dir=out.parent))
    try:
        (temp/"backgrounds").mkdir(); (temp/"layers").mkdir()
        for p,l in skies.items(): (temp/f"backgrounds/bg-{p}.rgb565").write_bytes(rgb565(l.image,False))
        for l,e in sprites:
            with (temp/e["path"]).open("wb") as f:
                for im in l.frames or (l.image,):f.write(rgb565(im.crop(l.bbox),True))
        (temp/"manifest.json").write_text(json.dumps(doc,ensure_ascii=True,separators=(",",":"))+"\n",encoding="ascii")
        files={f.relative_to(temp).as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
               for f in sorted(temp.rglob("*")) if f.is_file()}
        report=dict(id=theme,renderer=renderer,sprite_count=len(sprites),cache_limit=cache*1024*1024,
                    package_file_bytes=sum(f.stat().st_size for f in temp.rglob("*") if f.is_file()),
                    peak_expanded_bytes_with_reserve=worst["bytes"],worst=worst,states=states,sha256=files)
        # Same-volume rename, only to a new directory.
        if out.exists(): raise FileExistsError(f"Won't overwrite {out}")
        temp.rename(out)
        return report
    finally:
        if temp.exists(): shutil.rmtree(temp)

def composite_clipped(base,frame,x,y):
    # Pillow alpha_composite supports negative offsets inconsistently across
    # versions; explicitly clip source and destination to the screen.
    a,b=max(0,x),max(0,y)
    r,d=min(base.width,x+frame.width),min(base.height,y+frame.height)
    if a<r and b<d:
        base.alpha_composite(frame.crop((a-x,b-y,r-x,d-y)),(a,b))

def preview(layers,period,weather,playing,show_guides=False,elapsed_ms=0,choices=(1,1),
            inspect_layer=None,axis=None):
    """Preview uses d.7 integer poses; inspect_layer shows its final endpoint
    (instead of wrapping), even if masked by period/weather/playing. Art
    compositing is RGBA/Pillow, not byte-exact device RGB565.
    """
    name=AUTHOR[period]
    row=next((r for r in choose_axis(layers,axis) if r[0]==name),None)
    source=row[2] if row else name
    base=next((l.image for l in layers if l.options["kind"]=="sky."+source),None)
    if WEATHERS[weather] in ("rain","snow"):
        w=WEATHERS[weather]
        # At night prefer the dedicated weather sky, then the ordinary weather
        # sky, then the original time background (same priority as C).
        candidates=(w+"-night",w) if row and row[5] else (w,)
        for k in candidates:
            override=next((l.image for l in layers if l.options["kind"]=="sky."+k),None)
            if override is not None:base=override;break
    im=base.copy() if base else Image.new("RGBA",(SIZE,SIZE),(80,90,105,255))
    for l in layers:
        o=l.options
        if o["kind"]=="sprite" and (l.name==inspect_layer or active(o,period,weather,playing)):
            if o.get("slot") and o["variant"]!=choices[o["slot"]-1] and l.name!=inspect_layer:continue
            frame=l.frames[(elapsed_ms*l.fps//1000)%len(l.frames)] if l.frames else l.image
            if row and row[4] and o.get("lit",0):
                rgb=row[3]; amount=row[4]
                # Alpha is untouched and source image is never mutated.
                tint=Image.new("RGBA",frame.size,((rgb>>16)&255,(rgb>>8)&255,rgb&255,255))
                frame=Image.blend(frame,tint,amount/255)
                frame.putalpha((l.frames[(elapsed_ms*l.fps//1000)%len(l.frames)] if l.frames else l.image).getchannel("A"))
            if not l.bbox:continue
            x,y,r,b=l.bbox
            w,h=r-x,b-y
            if o["motion"]=="path":
                x,y,w,h,opacity=pose_at(o["track"],o["anchor"],w,h,elapsed_ms,loop=l.name!=inspect_layer)
                if not opacity:continue
                sprite=frame.crop(l.bbox)
                # Match the C compositor floor(x*src_width/dst_width) nearest sampling,
                # not PIL resize's center-biased nearest-neighbor convention.
                if sprite.size!=(w,h):
                    import numpy as np
                    pixels=np.asarray(sprite)
                    sx=np.arange(w)*sprite.width//w; sy=np.arange(h)*sprite.height//h
                    sprite=Image.fromarray(pixels[sy[:,None],sx[None,:]].copy())
                if opacity!=255:
                    sprite.putalpha(sprite.getchannel("A").point([(a*opacity+127)//255 for a in range(256)]))
                composite_clipped(im,sprite,x,y)
            elif o["motion"] in ("sway-x","sway-y") and o["cycle_ms"]>0:
                phase=(elapsed_ms%o["cycle_ms"])*2
                phase=min(phase,2*o["cycle_ms"]-phase)
                shift=phase*o["travel"]//o["cycle_ms"]
                composite_clipped(im,frame.crop(l.bbox),x+(shift if o["motion"]=="sway-x" else 0),
                                  y+(shift if o["motion"]=="sway-y" else 0))
            else:
                im.alpha_composite(frame)
    if show_guides:
        guides=deepcopy(DEFAULT_UI)
        for l in layers:
            if l.options["kind"].startswith("ui.") and l.bbox:
                x,y,r,b=l.bbox; guides[l.options["kind"][3:]]=[x,y,r-x,b-y]
        d=ImageDraw.Draw(im)
        for slot in SLOTS:
            x,y,w,h=guides[slot]; d.rectangle((x,y,x+w-1,y+h-1),outline="#ff6600",width=1)
            d.text((x+2,y+2),slot,fill="#ff6600")
    return im

def launch_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from PIL import ImageTk
    root=tk.Tk(); root.title("Prism Scene Studio v0.7 — 场景与路径动画编辑器")
    root.geometry("1160x820"); root.minsize(1030,700)
    state={"layers":[],"project":None,"selected":None,"photo":None,"colors":{},"axis":None}
    theme=tk.StringVar(value="prism.storybook")
    version=tk.StringVar(value="1"); cache=tk.StringVar(value="2"); renderer=tk.StringVar(value="2d")
    status=tk.StringVar(value="打开 Photoshop 导出的 layers.json")
    period=tk.StringVar(value=LABELS[1]); weather=tk.StringVar(value=WEATHER_LABELS[1])
    playing=tk.BooleanVar(value=False); guides=tk.BooleanVar(value=True)
    kind=tk.StringVar(value="sprite"); role=tk.StringVar(value="landscape")
    when=tk.StringVar(value="always"); motion=tk.StringVar(value="still")
    travel=tk.StringVar(value="0"); cycle=tk.StringVar(value="0")
    slot=tk.StringVar(value="0");variant=tk.StringVar(value="0")
    animated=tk.BooleanVar(value=True)
    person=tk.StringVar(value="1");pet=tk.StringVar(value="1")
    start=time.monotonic()
    periods=[tk.BooleanVar(value=True) for _ in AUTHOR]
    lit=tk.BooleanVar(value=False)
    minute=tk.DoubleVar(value=600)
    minute_label=tk.StringVar(value="10:00")
    weathers=[tk.BooleanVar(value=True) for _ in WEATHERS]

    def error(e): messagebox.showerror("Prism Scene Studio",str(e),parent=root)
    def guard(fn):
        def protected(*args):
            try: return fn(*args)
            except Exception as e: error(e)
        return protected
    def current_params():
        return theme.get().strip(),int(version.get()),int(cache.get()),state["colors"],renderer.get(),state["axis"]
    def paint_preview():
        elapsed=int((time.monotonic()-start)*1000) if animated.get() else 0
        im=preview(state["layers"],LABELS.index(period.get()),WEATHER_LABELS.index(weather.get()),
                   playing.get(),guides.get(),elapsed,(int(person.get()),int(pet.get())),axis=state["axis"])
        state["photo"]=ImageTk.PhotoImage(im)
        canvas.configure(image=state["photo"])
    def refresh_preview():
        paint_preview()
        if state["layers"]:
            try:
                _,_,sprites,worst,_=describe(state["layers"],*current_params())
                status.set(f"合约检查通过：{len(sprites)}/32 图层，最坏缓存 {worst['bytes']/1048576:.2f} MiB / {cache.get()} MiB")
            except Exception as e:
                status.set(str(e))
    def settings_from_controls(for_path=False):
        m="path" if for_path else motion.get()
        opt=dict(kind=kind.get(),role=role.get(),when=when.get(),motion=m,
                    periods=sum(1<<i for i,v in enumerate(periods) if v.get()),
                    weather=sum(1<<i for i,v in enumerate(weathers) if v.get()),
                    travel=0 if m in ("still","path") else int(travel.get()),
                    cycle_ms=0 if m in ("still","path") else int(cycle.get()),slot=int(slot.get()),variant=int(variant.get()))
        if lit.get(): opt["lit"]=1
        if m=="path":
            n=state["selected"]
            old=state["layers"][n].options if n is not None else {}
            if old.get("motion")=="path":
                opt.update(track=deepcopy(old["track"]),anchor=old["anchor"][:])
            elif not for_path:
                raise ValueError("请先点击「路径动画」创建关键帧。")
        return opt
    def selected_indices():return tuple(int(i) for i in tree.selection())
    def single_selection():
        ids=selected_indices()
        if len(ids)!=1:raise ValueError("请选择单个图层。多选请使用批量设置。")
        return ids[0]
    def show_layer():
        selection=tree.selection()
        selection_summary.set(f"已选 {len(selection)} 层" if selection else "未选择图层")
        if not selection:
            state["selected"]=None;selected_name.set("请选择图层");bbox_text.set("");return
        focus=tree.focus()
        n=int(focus if focus in selection else selection[0]); state["selected"]=n
        l=state["layers"][n]; o=l.options
        selected_name.set(l.name)
        bbox_text.set("空图层" if l.bbox is None else
                    f"x={l.bbox[0]}  y={l.bbox[1]}  w={l.bbox[2]-l.bbox[0]}  h={l.bbox[3]-l.bbox[1]}")
        kind.set(o["kind"]);role.set(o["role"]);when.set(o["when"]);motion.set(o["motion"])
        travel.set(str(o["travel"]));cycle.set(str(o["cycle_ms"]))
        slot.set(str(o["slot"]));variant.set(str(o["variant"]))
        if l.frames:bbox_text.set(bbox_text.get()+f" | {len(l.frames)} 帧 @ {l.fps} FPS")
        if o["motion"]=="path":bbox_text.set(bbox_text.get()+f" | 路径 {len(o['track'])} 点 / {o['track'][-1][0]} ms")
        lit.set(bool(o.get("lit",0)))
        for i,v in enumerate(periods):v.set(bool(o["periods"]&(1<<i)))
        for i,v in enumerate(weathers):v.set(bool(o["weather"]&(1<<i)))
    def update_row(i):
        l=state["layers"][i]; o=l.options
        tree.item(str(i),values=row_values(i))
    def row_values(i):
        l=state["layers"][i];o=l.options
        label=next((name for name,mask in PERIOD_PRESETS.items() if mask==o["periods"]),"自定义")
        tags=" · path" if o["motion"]=="path" else ""
        return (i,l.name,o["kind"]+tags,label if o["kind"]=="sprite" else "—")
    def fill_rows():
        tree.delete(*tree.get_children()); state["selected"]=None
        for i in reversed(range(len(state["layers"]))):
            l=state["layers"][i]
            tree.insert("","end",iid=str(i),values=row_values(i))
        if len(state["layers"]):
            i=str(len(state["layers"])-1); tree.selection_set(i); tree.focus(i);show_layer()
    def apply():
        n=single_selection()
        l=state["layers"][n]; o=settings_from_controls(); check_options(l.name,o);validate_path_layer(l,o)
        l.options=o;update_row(n);refresh_preview()
    def batch_change(changes=None,infer=False):
        ids=selected_indices()
        edit_selected(state["layers"],ids,changes,infer=infer)
        for i in ids:update_row(i)
        show_layer();refresh_preview()
    def infer_selected():
        if not messagebox.askyesno("按名称识别","重新识别所选图层的角色、时段、天气、着色和触发条件？\n现有动作、路径、尺寸及 Z 顺序保持不变。",parent=root):return
        batch_change(infer=True)
    def batch_dialog():
        ids=selected_indices()
        if not ids or any(state["layers"][i].options["kind"]!="sprite" for i in ids):
            raise ValueError("请选择一个或多个 sprite 图层。")
        win=tk.Toplevel(root);win.title(f"批量设置 · {len(ids)} 层");win.transient(root);win.grab_set()
        fields=(("时段","periods",PERIOD_PRESETS),
                ("随时间轴着色","lit",{"启用":1,"关闭":0}),
                ("触发","when",{"始终":"always","播放中":"playing"}),
                ("天气","weather",{"全部":127,**{n:1<<i for i,n in enumerate(WEATHER_LABELS)}}))
        selections=[]
        for row,(label,key,mapping) in enumerate(fields):
            var=tk.StringVar(win,value="保持原值")
            ttk.Label(win,text=label).grid(row=row,column=0,padx=8,pady=5,sticky="w")
            ttk.Combobox(win,textvariable=var,values=("保持原值",*mapping),state="readonly",width=18).grid(row=row,column=1,padx=8,pady=5)
            selections.append((key,mapping,var))
        def commit():
            changes={key:mapping[var.get()] for key,mapping,var in selections if var.get()!="保持原值"}
            batch_change(changes);win.destroy()
        ttk.Button(win,text="应用所选字段",command=guard(commit)).grid(row=len(fields),column=0,padx=8,pady=8)
        ttk.Button(win,text="取消",command=win.destroy).grid(row=len(fields),column=1,padx=8,pady=8)
    def path_editor():
        from path_editor import launch as launch_path
        n=single_selection()
        l=state["layers"][n]
        opt=settings_from_controls(for_path=True)
        if opt["kind"]!="sprite" or not l.bbox:raise ValueError("请选择有透明像素边界的独立 sprite。")
        # Editor owns a draft. No project mutation until a valid Save/Apply.
        def on_save(options):
            check_options(l.name,options);validate_path_layer(l,options)
            l.options=deepcopy(options)
            renderer.set("2d");show_layer();update_row(n);refresh_preview()
        launch_path(root,state["layers"],n,opt,LABELS.index(period.get()),WEATHER_LABELS.index(weather.get()),
                    playing.get(),(int(person.get()),int(pet.get())),on_save,axis=state["axis"])
    def open_project():
        p=filedialog.askopenfilename(title="打开 Photoshop 导出的 layers.json",
                                     filetypes=[("Prism 导出清单","layers.json"),("JSON","*.json")])
        if not p:return
        layers=read_project(p)
        state["layers"]=layers;state["project"]=Path(p);state["colors"]={};state["axis"]=None
        nearby=Path(p).parent/"scene-settings.json"
        if nearby.exists():
            doc=apply_settings(nearby,layers); use_settings_params(doc)
        fill_rows();refresh_preview()
    def use_settings_params(doc):
        theme.set(doc.get("theme","prism.storybook"))
        version.set(str(doc.get("theme_version",1)));cache.set(str(doc.get("cache_mib",2)))
        state["colors"]=doc.get("colors",{});state["axis"]=doc.get("timeline");renderer.set(doc.get("renderer","lvgl"))
    def load_config():
        if not state["layers"]:raise ValueError("先打开 layers.json")
        p=filedialog.askopenfilename(title="载入旧场景设置（按图层名称匹配）",filetypes=[("JSON","*.json")])
        if not p:return
        doc=apply_settings(p,state["layers"]);use_settings_params(doc)
        fill_rows();refresh_preview()
    def save_config():
        if not state["layers"]:raise ValueError("先打开 layers.json")
        if len(selected_indices())==1:apply()
        p=filedialog.asksaveasfilename(title="保存可重复使用的场景设置",defaultextension=".json",
                                      initialfile="scene-settings.json",initialdir=state["project"].parent)
        if not p:return
        write_settings(p,state["layers"],*current_params())
        status.set("设置已保存。下一版 PSD 相同图层名称可复用。")
    def build():
        if not state["layers"]:raise ValueError("先打开 layers.json")
        if len(selected_indices())==1:apply()
        t,v,c,colors,r,axis=current_params()
        describe(state["layers"],t,v,c,colors,r,axis)
        p=filedialog.askdirectory(title="选择输出父目录（新建主题文件夹，不覆盖旧包）")
        if not p:return
        target=Path(p)/t
        report=pack(state["layers"],target,t,v,c,colors,r,axis)
        status.set(f"已生成 {target}；磁盘 {report['package_file_bytes']/1048576:.2f} MiB；缓存 {report['peak_expanded_bytes_with_reserve']/1048576:.2f} MiB")
        messagebox.showinfo("打包成功",str(target)+"\n复制此文件夹到虚拟 SD 的 aster/themes/。",parent=root)

    def timeline_editor():
        win=tk.Toplevel(root);win.title("一天时间轴");win.transient(root);win.grab_set()
        old={r[0]:r for r in choose_axis(state["layers"],state["axis"])}
        presets={r[0]:r for r in NINE};fields=[]
        for c,label in enumerate(("启用","时段","开始 HH:MM","背景图层","RGB 色调","强度 0–255","夜间文字")):
            ttk.Label(win,text=label).grid(row=0,column=c,padx=4,pady=4)
        for i,(name,*_) in enumerate(NINE,1):
            r=old.get(name,presets[name]);enabled=tk.BooleanVar(win,value=name in old)
            st=tk.StringVar(win,value=f"{r[1]//60:02d}:{r[1]%60:02d}")
            sky=tk.StringVar(win,value=r[2]);rgb=tk.StringVar(win,value=f"{r[3]:06x}")
            amount=tk.StringVar(win,value=str(r[4]));dark=tk.BooleanVar(win,value=bool(r[5]))
            ttk.Checkbutton(win,variable=enabled).grid(row=i,column=0)
            ttk.Label(win,text=LABELS[AUTHOR.index(name)]).grid(row=i,column=1)
            ttk.Entry(win,textvariable=st,width=8).grid(row=i,column=2)
            ttk.Combobox(win,textvariable=sky,values=AUTHOR,width=12,state="readonly").grid(row=i,column=3)
            ttk.Entry(win,textvariable=rgb,width=8).grid(row=i,column=4)
            ttk.Entry(win,textvariable=amount,width=5).grid(row=i,column=5)
            ttk.Checkbutton(win,variable=dark).grid(row=i,column=6)
            fields.append((name,enabled,st,sky,rgb,amount,dark))
        def preset():
            for n,e,t,sky,rgb,a,d in fields:
                r=presets[n];e.set(True);t.set(f"{r[1]//60:02d}:{r[1]%60:02d}");sky.set(r[2])
                rgb.set(f"{r[3]:06x}");a.set(str(r[4]));d.set(bool(r[5]))
        def save():
            rows=[]
            for n,e,t,sky,rgb,a,d in fields:
                if not e.get():continue
                h,m=map(int,t.get().split(":"))
                if not 0<=h<24 or not 0<=m<60:raise ValueError("时间必须为 HH:MM")
                rows.append([n,h*60+m,sky.get(),int(rgb.get(),16),int(a.get()),int(d.get())])
            state["axis"]=validate_axis(sorted(rows,key=lambda r:r[1]))
            win.destroy();sync_minute(minute.get());refresh_preview()
        ttk.Button(win,text="九时段预设（03/05 共用 morning）",command=preset).grid(row=10,column=0,columnspan=4,pady=8)
        ttk.Button(win,text="应用时间轴",command=guard(save)).grid(row=10,column=4,columnspan=3)
    def sync_minute(value):
        n=min(1439,max(0,int(float(value))));minute_label.set(f"{n//60:02d}:{n%60:02d}")
        row=at_minute(choose_axis(state["layers"],state["axis"]),n)
        period.set(LABELS[AUTHOR.index(row[0])]);paint_preview()
    def select_period():
        row=next((r for r in choose_axis(state["layers"],state["axis"]) if r[0]==AUTHOR[LABELS.index(period.get())]),None)
        if row:minute.set(row[1]);minute_label.set(f"{row[1]//60:02d}:{row[1]%60:02d}")
        refresh_preview()
    def import_clip(path=None, captured=None):
        if not state["project"]:raise ValueError("先打开 Photoshop 场景 layers.json；单独转换请使用视频工具。")
        if path is None:
            if len(selected_indices())>1:raise ValueError("导入动画请只选择一个目标图层。")
            path=filedialog.askopenfilename(title="打开动画 clip.json",filetypes=[("Prism 动画","clip.json"),("JSON","*.json")])
        if not path:return
        n=state["selected"] if captured is None else next((i for i,l in enumerate(state["layers"]) if l.name==captured),None)
        target=None
        fit=True
        if n is not None and state["layers"][n].options["kind"]=="sprite":
            q=messagebox.askyesnocancel("导入动画","替换选中的图层？\n是：保留原 Z 顺序；否：新增最前方图层。",parent=root)
            if q is None:return
            if q:
                target=state["layers"][n].name
                fit=messagebox.askyesnocancel("动画定位","自动适配 PS 原图层大小与落地位置？\n是：等比缩放、底部居中；否：保留动画自带坐标。",parent=root)
                if fit is None:return
        if target is None:
            from tkinter import simpledialog
            name=simpledialog.askstring("新动画层","图层名称：",initialvalue=Path(path).parent.name,parent=root)
            if not name:return
        else:name=None
        new=add_animation(state["layers"],path,target,name,fit=fit)
        fill_rows()
        idx=str(next(i for i,l in enumerate(state["layers"]) if l is new));tree.selection_set(idx);tree.focus(idx);show_layer()
        refresh_preview()
    def video_tool():
        from animation_gui import launch
        if len(selected_indices())>1:raise ValueError("视频转动画请只选择一个目标图层。")
        box=(0,0,460,460)
        capture=None
        n=state["selected"]
        if n is not None:
            l=state["layers"][n]
            if l.options["kind"]=="sprite" and (l.source_bbox or l.bbox):
                x,y,r,b=l.source_bbox or l.bbox;box=(x,y,r-x,b-y)
                capture=l.name
        launch(parent=root,initial_box=box,on_export=guard(lambda path:import_clip(path,capture)) if state["project"] else None)

    def reference_tool():
        from reference import launch
        n=single_selection()
        if not state["project"]:
            raise ValueError("请先打开 PS 导出目录并选中需要生成动画的图层。")
        l=state["layers"][n]
        if l.options["kind"]!="sprite" or not (l.source_bbox or l.bbox):
            raise ValueError("请选择有内容的独立 sprite，而不是天空或 UI。")
        source=state["project"].parent/l.file
        if not source.is_file():raise ValueError("找不到原始 PS PNG，请选择原始静态图层。")
        x,y,r,b=l.source_bbox or l.bbox
        launch(parent=root,source=source,layer=l.name,target_box=(x,y,r-x,b-y))

    bar=ttk.Frame(root,padding=8);bar.pack(fill="x")
    for title,fn in (("打开导出目录",open_project),("载入旧设置",load_config),
                     ("保存设置",save_config),("生成主题包",build),("时间轴",timeline_editor),("H3 参考图",reference_tool),("AI 视频转动画",video_tool),("导入动画",import_clip)):
        ttk.Button(bar,text=title,command=guard(fn)).pack(side="left",padx=3)
    bar=ttk.Frame(root,padding=(8,0,8,4));bar.pack(fill="x")
    ttk.Label(bar,text="主题 ID").pack(side="left",padx=(16,2))
    ttk.Entry(bar,textvariable=theme,width=20).pack(side="left")
    ttk.Label(bar,text="版本").pack(side="left",padx=3)
    ttk.Entry(bar,textvariable=version,width=5).pack(side="left")
    ttk.Label(bar,text="缓存 MiB").pack(side="left",padx=3)
    cc=ttk.Combobox(bar,textvariable=cache,values=("1","2","3"),width=3,state="readonly")
    cc.pack(side="left");cc.bind("<<ComboboxSelected>>",lambda _:refresh_preview())
    ttk.Combobox(bar,textvariable=renderer,values=RENDERERS,width=5,state="readonly").pack(side="left",padx=3)
    body=ttk.Panedwindow(root,orient="horizontal");body.pack(fill="both",expand=True,padx=8,pady=4)
    left=ttk.Frame(body,padding=4);right=ttk.Frame(body,padding=4);body.add(left,weight=1);body.add(right,weight=1)
    ttk.Label(left,text="PS 图层（顶部为最前景；Ctrl / Shift 多选）").pack(anchor="w")
    table=ttk.Frame(left);table.pack(fill="both",expand=True)
    tree=ttk.Treeview(table,columns=("z","name","kind","period"),show="headings",selectmode="extended",height=10)
    for key,txt,width in (("z","Z",38),("name","图层名称",190),("kind","用途",100),("period","时段",65)):
        tree.heading(key,text=txt);tree.column(key,width=width,stretch=(key=="name"))
    sy=ttk.Scrollbar(table,orient="vertical",command=tree.yview);tree.configure(yscrollcommand=sy.set)
    tree.pack(side="left",fill="both",expand=True);sy.pack(side="right",fill="y")
    tree.bind("<<TreeviewSelect>>",lambda _:show_layer())
    selection_summary=tk.StringVar(value="未选择图层")
    batchbar=ttk.Frame(left);batchbar.pack(fill="x",pady=3)
    ttk.Label(batchbar,textvariable=selection_summary).pack(side="left",padx=(0,5))
    for label,mask in PERIOD_PRESETS.items():
        ttk.Button(batchbar,text=label,width=5,command=guard(lambda m=mask:batch_change({"periods":m}))).pack(side="left",padx=1)
    ttk.Button(batchbar,text="批量设置…",command=guard(batch_dialog)).pack(side="left",padx=2)
    ttk.Button(batchbar,text="按名称识别",command=guard(infer_selected)).pack(side="left",padx=2)
    selected_name=tk.StringVar(value="请选择图层");bbox_text=tk.StringVar(value="")
    ttk.Label(left,textvariable=selected_name,wraplength=550).pack(anchor="w",pady=(7,0))
    ttk.Label(left,textvariable=bbox_text).pack(anchor="w")
    editor=ttk.Frame(left);editor.pack(fill="x",pady=5)
    def dropdown(parent,label,var,values,row,col=0,width=16):
        ttk.Label(parent,text=label).grid(row=row,column=col,sticky="w",padx=3,pady=2)
        ttk.Combobox(parent,textvariable=var,values=values,state="readonly",width=width).grid(row=row,column=col+1,sticky="w",padx=3,pady=2)
    dropdown(editor,"用途",kind,KINDS,0);dropdown(editor,"角色",role,ROLES,0,2)
    dropdown(editor,"触发",when,("always","playing"),1);dropdown(editor,"运动",motion,MOTIONS,1,2)
    ttk.Label(editor,text="位移 px").grid(row=2,column=0,sticky="w")
    ttk.Entry(editor,textvariable=travel,width=10).grid(row=2,column=1,sticky="w")
    ttk.Label(editor,text="周期 ms").grid(row=2,column=2,sticky="w")
    ttk.Entry(editor,textvariable=cycle,width=10).grid(row=2,column=3,sticky="w")
    dropdown(editor,"角色槽 (1人/2宠)",slot,("0","1","2"),3,0,9)
    dropdown(editor,"变体",variant,tuple(str(i) for i in range(9)),3,2,9)
    ttk.Checkbutton(editor,text="随时间轴着色",variable=lit).grid(row=4,column=0,columnspan=2,sticky="w")
    for labels,vars_,heading in ((LABELS,periods,"时段"),(WEATHER_LABELS,weathers,"天气")):
        group=ttk.Labelframe(left,text=heading);group.pack(fill="x",pady=3)
        for i,(label,var) in enumerate(zip(labels,vars_)):ttk.Checkbutton(group,text=label,variable=var).grid(row=i//5,column=i%5,sticky="w")
    layer_actions=ttk.Frame(left);layer_actions.pack(fill="x",pady=5)
    ttk.Button(layer_actions,text="应用单层设置",command=guard(apply)).pack(side="left",fill="x",expand=True,padx=(0,4))
    ttk.Button(layer_actions,text="路径动画…",command=guard(path_editor)).pack(side="left",fill="x",expand=True)
    ttk.Label(right,text="460×460 精灵帧预览（无引擎粒子和实际字体）").pack(anchor="w")
    controls=ttk.Frame(right);controls.pack(fill="x",pady=5)
    for var,values in ((period,LABELS),(weather,WEATHER_LABELS)):
        b=ttk.Combobox(controls,textvariable=var,values=values,state="readonly",width=8);b.pack(side="left",padx=3)
        b.bind("<<ComboboxSelected>>",lambda _,v=var:select_period() if v is period else refresh_preview())
    ttk.Checkbutton(controls,text="播放中",variable=playing,command=refresh_preview).pack(side="left")
    ttk.Checkbutton(controls,text="UI定位框",variable=guides,command=refresh_preview).pack(side="left")
    timeline_controls=ttk.Frame(right);timeline_controls.pack(fill="x")
    ttk.Label(timeline_controls,textvariable=minute_label,width=6).pack(side="left")
    ttk.Scale(timeline_controls,from_=0,to=1439,variable=minute,command=sync_minute).pack(side="left",fill="x",expand=True)
    anim_controls=ttk.Frame(right);anim_controls.pack(fill="x")
    ttk.Checkbutton(anim_controls,text="循环动画",variable=animated,command=paint_preview).pack(side="left")
    for label,var in (("人物",person),("宠物",pet)):
        ttk.Label(anim_controls,text=label).pack(side="left",padx=3)
        c=ttk.Combobox(anim_controls,textvariable=var,values=tuple(str(i) for i in range(1,9)),width=3,state="readonly")
        c.pack(side="left");c.bind("<<ComboboxSelected>>",lambda _:paint_preview())
    canvas=ttk.Label(right);canvas.pack(pady=6)
    ttk.Label(right,text="静态位置来自 PS；路径动画可独立移动、缩放与淡入淡出。\n不会修改 PSD，也不会覆盖已安装主题。",justify="left").pack(anchor="w")
    ttk.Label(root,textvariable=status,wraplength=1100,padding=8,relief="sunken").pack(fill="x",side="bottom")
    def tick():
        if animated.get() and any(l.frames or l.options["motion"]!="still" for l in state["layers"]):paint_preview()
        root.after(100,tick)
    refresh_preview();root.after(100,tick);root.mainloop()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,help="Photoshop export layers.json")
    p.add_argument("--settings",type=Path,help="optional Scene Studio JSON settings")
    p.add_argument("--out",type=Path,help="new theme directory; without out validate only")
    p.add_argument("--theme",default=None)
    p.add_argument("--version",type=int,default=None)
    p.add_argument("--cache-mib",type=int,choices=(1,2,3))
    p.add_argument("--report",type=Path)
    p.add_argument("--renderer",choices=RENDERERS)
    p.add_argument("--animation",action="append",default=[],metavar="LAYER=CLIP_JSON",
                   help="replace named layer, or add new layer if absent")
    a=p.parse_args()
    if not a.project:
        if a.animation or any(v is not None for v in (a.settings,a.out,a.theme,a.version,a.cache_mib,a.report,a.renderer)):
            p.error("CLI options require --project layers.json")
        launch_gui();return
    layers=read_project(a.project)
    cfg=apply_settings(a.settings,layers) if a.settings else {}
    for item in a.animation:
        name,sep,path=item.partition("=")
        if not sep or not name or not path:p.error("--animation requires LAYER=CLIP_JSON")
        add_animation(layers,path,target=name if any(l.name==name for l in layers) else None,name=name)
    args=(a.theme or cfg.get("theme","prism.storybook"),
          a.version if a.version is not None else cfg.get("theme_version",1),
          a.cache_mib if a.cache_mib is not None else cfg.get("cache_mib",2),cfg.get("colors"),a.renderer or cfg.get("renderer","lvgl"),cfg.get("timeline"))
    doc,_,sprites,worst,states=describe(layers,*args)
    report=pack(layers,a.out,*args) if a.out else dict(id=doc["id"],sprite_count=len(sprites),
             peak_expanded_bytes_with_reserve=worst["bytes"],worst=worst,states=states)
    print(f"PASS: {report['sprite_count']} sprites; worst {report['peak_expanded_bytes_with_reserve']/1048576:.2f} MiB")
    if a.out: print(f"Built {a.out.resolve()}")
    if a.report: a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":main()
