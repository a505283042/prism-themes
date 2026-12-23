"""Offline video -> fixed-anchor Prism sprite clip. No changes to source video.
Requires Pillow, numpy and FFmpeg (external, only for extracting video).
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile

from PIL import Image
import numpy as np

SIZE=460
MAX_FRAMES=64
CACHE_FRAMES=2
MAX_FPS=10
MIN_FPS=1
SOURCE_LIMIT=1024
RESERVE=16384
BG_BYTES=SIZE*SIZE*2

@dataclass
class Clip:
    x: int
    y: int
    fps: int
    images: tuple[Image.Image,...]  # all same cropped rectangle
    diagnostics: dict

    @property
    def width(self): return self.images[0].width
    @property
    def height(self): return self.images[0].height
    @property
    def bbox(self): return (self.x,self.y,self.x+self.width,self.y+self.height)
    @property
    def pixels(self): return self.width*self.height*len(self.images)
    def full_canvas(self,index):
        im=Image.new("RGBA",(SIZE,SIZE))
        # Preserve straight RGB/Alpha, including partially transparent edges.
        im.paste(self.images[index],(self.x,self.y))
        return im

def check_box(box):
    if len(box)!=4 or any(type(n)!=int for n in box):
        raise ValueError("目标框必须为整数 x,y,w,h。")
    x,y,w,h=box
    if x<0 or y<0 or w<1 or h<1 or x+w>SIZE or y+h>SIZE:
        raise ValueError("目标框必须完全位于 460×460 内。")
    return x,y,w,h

def check_fps(fps):
    if type(fps)!=int or not MIN_FPS<=fps<=MAX_FPS:
        raise ValueError("帧率必须为 1–10 FPS。")
    return fps

def color_rgb(key):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",key):
        raise ValueError("抠图颜色应为 #RRGGBB，例如 #ff00ff。")
    return [int(key[i:i+2],16) for i in (1,3,5)]

def run_ffmpeg(path, start=0.0, fps=8, count=12, exe=None):
    """Extract uniform samples from start; engine plays them at the same fps.
    No whole-video decode cache. Bounded frame count, resolution and timeout.
    """
    check_fps(fps)
    if type(count)!=int or not 2<=count<=MAX_FRAMES:
        raise ValueError("抽帧数量必须为 2–64。")
    if not math.isfinite(start) or start<0 or start>86400:
        raise ValueError("起点秒数无效。")
    path=Path(path).resolve(strict=True)
    if not path.is_file(): raise ValueError("请选择本地视频文件。")
    exe=exe or shutil.which("ffmpeg")
    if not exe:
        raise FileNotFoundError("未找到 FFmpeg。安装后重开工具，或选择 ffmpeg.exe 的完整路径。")
    decoder=[]
    if path.suffix.lower() in (".webm",".mkv"):
        sibling=Path(exe).with_name("ffprobe.exe" if Path(exe).suffix.lower()==".exe" else "ffprobe")
        probe=str(sibling) if sibling.is_file() else shutil.which("ffprobe")
        if probe:
            r=subprocess.run([probe,"-v","error","-select_streams","v:0","-show_entries",
                              "stream=codec_name:stream_tags=alpha_mode","-of","json",str(path)],
                             capture_output=True,timeout=15,check=True)
            streams=json.loads(r.stdout).get("streams",[])
            if streams:
                info=streams[0];tags=info.get("tags",{})
                alpha=any(k.lower()=="alpha_mode" and str(v)=="1" for k,v in tags.items())
                if alpha and info.get("codec_name") in ("vp8","vp9"):
                    decoder=["-c:v","libvpx-vp9" if info["codec_name"]=="vp9" else "libvpx"]
    # No shell, no URL access, no audio, no overwrite. Only a private
    # temporary directory receives extracted source-resolution-limited PNGs.
    with tempfile.TemporaryDirectory(prefix="prism-video-") as temp:
        dest=Path(temp)
        vf=f"fps={fps},scale='min({SOURCE_LIMIT},iw)':'min({SOURCE_LIMIT},ih)':force_original_aspect_ratio=decrease"
        cmd=[str(exe),"-nostdin","-hide_banner","-loglevel","error","-n",
             "-protocol_whitelist","file,pipe","-ss",f"{start:.6f}",*decoder,"-i",str(path),
             "-map","0:v:0","-an","-sn","-dn","-vf",vf,
             "-frames:v",str(count),"-threads","1","-pix_fmt","rgba",str(dest/"frame-%03d.png")]
        try:
            r=subprocess.run(cmd,capture_output=True,timeout=90,check=False)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("FFmpeg 抽帧超时。请用更短的视频或更早的截取起点。") from e
        if r.returncode:
            raise RuntimeError("FFmpeg 抽帧失败："+r.stderr.decode(errors="replace")[-1600:])
        paths=sorted(dest.glob("frame-*.png"))
        if len(paths)<2:
            raise ValueError("有效视频不足 2 帧，请提前起点或提高采样帧率。")
        frames=[]
        for p in paths:
            with Image.open(p) as im:
                if max(im.size)>SOURCE_LIMIT: raise ValueError("视频抽帧尺寸超出限制。")
                frames.append(im.convert("RGBA"))
        if decoder and all(im.getchannel("A").getextrema()==(255,255) for im in frames):
            raise ValueError("视频声明 Alpha，但抽取帧全部不透明。请检查 FFmpeg libvpx 或改用原始绿幕 MP4。")
        return frames

def chroma_key(image,key="#ff00ff",tolerance=32,softness=36,alpha_floor=8):
    """RGB max-channel distance key (not AI semantic segmentation).
    Combine source alpha and soft chroma matte; remove approximate key spill
    at partly transparent edges. Fully transparent RGB is zeroed.
    """
    if type(tolerance)!=int or type(softness)!=int or type(alpha_floor)!=int or not (
        0<=tolerance<=254 and 0<=softness<=255-tolerance and 0<=alpha_floor<=32):
        raise ValueError("抠图阈值/柔化范围无效（阈值+柔化不能超过 255）。")
    a=np.array(image.convert("RGBA"),dtype=np.uint8,copy=True)
    if key is not None:
        rgb=a[:,:,:3].astype(np.float32)
        k=np.array(color_rgb(key),dtype=np.float32)
        distance=np.max(np.abs(rgb-k),axis=2)
        if softness:
            matte=np.clip((distance-tolerance)/softness,0,1)
        else:
            matte=(distance>tolerance).astype(np.float32)
        # Approximate unmatting of RGB at soft keyed edges only.
        edge=(matte>0)&(matte<1)
        if np.any(edge):
            m=matte[edge,None]
            rgb[edge]=np.clip((rgb[edge]-k*(1-m))/m,0,255)
        a[:,:,:3]=np.rint(rgb).astype(np.uint8)
        a[:,:,3]=np.rint(a[:,:,3].astype(np.float32)*matte).astype(np.uint8)
    a[a[:,:,3]<=alpha_floor]=0
    return Image.fromarray(a)

def union_bbox(frames):
    boxes=[im.getchannel("A").getbbox() for im in frames]
    if any(b is None for b in boxes):
        raise ValueError("至少一帧完全透明。请调整颜色、阈值或截取范围。")
    return (min(b[0] for b in boxes),min(b[1] for b in boxes),
            max(b[2] for b in boxes),max(b[3] for b in boxes))

def seam_score(a,b):
    # Compare premultiplied RGB + alpha, not invisible RGB. Lower is closer.
    x=np.asarray(a.convert("RGBA"),dtype=np.float32)
    y=np.asarray(b.convert("RGBA"),dtype=np.float32)
    x[:,:,:3]*=x[:,:,3:4]/255.0; y[:,:,:3]*=y[:,:,3:4]/255.0
    mask=(x[:,:,3]>0)|(y[:,:,3]>0)
    if not np.any(mask): return 0.0
    return float(np.abs(x[mask]-y[mask]).mean()/255.0)

def prepare(frames,*,fps=8,box=(0,0,460,460),key="#ff00ff",tolerance=32,
            softness=36,alpha_floor=8,dedupe=False,trim_last=False):
    """One shared crop/scale/anchor for ALL frames. No per-frame centering.
    Fit union inside explicit 460-space target box, horizontally centered and
    bottom-aligned. Preserve motion and source alpha. Optional exact-frame
    duplicate removal changes time; default retains authored holds.
    """
    check_fps(fps);x,y,w,h=check_box(box)
    if not 2<=len(frames)<=MAX_FRAMES or any(im.size!=frames[0].size for im in frames):
        raise ValueError("需要 2–64 张尺寸一致的源帧。")
    if max(frames[0].size)>SOURCE_LIMIT: raise ValueError("源帧边长不得超过 1024。")
    keyed=[chroma_key(im,key,tolerance,softness,alpha_floor) for im in frames]
    union=union_bbox(keyed);l,t,r,b=union
    sw,sh=frames[0].size
    touches=bool(l==0 or t==0 or r==sw or b==sh)
    factor=min(w/(r-l),h/(b-t))
    dw,dh=max(1,min(w,round((r-l)*factor))),max(1,min(h,round((b-t)*factor)))
    fitted=[im.crop(union).resize((dw,dh),Image.Resampling.LANCZOS) for im in keyed]
    actual=union_bbox(fitted)
    fitted=[im.crop(actual) for im in fitted]
    final_x=x+(w-dw)//2+actual[0]
    final_y=y+h-dh+actual[1]
    before=len(fitted)
    adjacent_equal=sum(a.tobytes()==b.tobytes() for a,b in zip(fitted,fitted[1:]))
    removed=0
    if dedupe:
        kept=[]
        for im in fitted:
            if not kept or kept[-1].tobytes()!=im.tobytes(): kept.append(im)
        # Engine's static representation uses frames=1/fps=0, but a clip is
        # intentionally a moving sequence. Preserve original holds if all
        # samples are equal rather than inventing a fake duration.
        if len(kept)>=2:
            removed=len(fitted)-len(kept);fitted=kept
    endpoint_removed=False
    if trim_last and len(fitted)>2 and fitted[0].tobytes()==fitted[-1].tobytes():
        fitted.pop();endpoint_removed=True
    diag={"source_size":[sw,sh],"source_union_bbox":list(union),"fit_box":list(box),
          "input_frames":before,"exact_adjacent_duplicates":adjacent_equal,
          "removed_adjacent":removed,"removed_endpoint":endpoint_removed,
          "touches_source_edge":touches,"source_all_opaque_after_key":all(im.getchannel("A").getextrema()==(255,255) for im in keyed),
          "loop_seam_score":round(seam_score(fitted[0],fitted[-1]),6),
          "key_color":key,"tolerance":tolerance,"softness":softness,"alpha_floor":alpha_floor}
    clip=Clip(final_x,final_y,fps,tuple(fitted),diag)
    validate_clip(clip)
    return clip

def refit_clip(clip, box):
    """Keep a single union crop and fixed bottom-center anchor; preserve all frames."""
    validate_clip(clip)
    check_box(tuple(box))
    if clip.bbox==(box[0],box[1],box[0]+box[2],box[1]+box[3]):
        return clip
    fitted=prepare(clip.images,fps=clip.fps,box=tuple(box),key=None,alpha_floor=0)
    fitted.diagnostics.update({"refitted_from_bbox":list(clip.bbox),"refit_box":list(box)})
    return fitted

def has_transparency(clip):
    return any(im.getchannel("A").getextrema()[0]<255 for im in clip.images)

def validate_clip(clip):
    check_fps(clip.fps)
    if not 2<=len(clip.images)<=MAX_FRAMES: raise ValueError("动画必须有 2–64 帧。")
    check_box((clip.x,clip.y,clip.width,clip.height))
    for im in clip.images:
        if im.mode!="RGBA" or im.size!=(clip.width,clip.height) or not im.getchannel("A").getbbox():
            raise ValueError("透明 PNG 帧尺寸必须一致且不能完全透明。")

def packed_rgb565a8(image):
    rgba=np.asarray(image.convert("RGBA"),dtype=np.uint8)
    r,g,b,a=[rgba[:,:,i].astype(np.uint16) for i in range(4)]
    rgb=(r>>3)<<11|(g>>2)<<5|(b>>3)
    rgb[a==0]=0
    packed=np.stack((rgb&255,rgb>>8,a),axis=2).astype(np.uint8)
    return packed.tobytes()

def report(clip):
    validate_clip(clip)
    packed=clip.pixels*3; expanded=clip.pixels*4
    resident_pixels=clip.width*clip.height*min(len(clip.images),CACHE_FRAMES)
    return {"x":clip.x,"y":clip.y,"width":clip.width,"height":clip.height,
            "frames":len(clip.images),"fps":clip.fps,"duration_seconds":len(clip.images)/clip.fps,
            "packed_bytes":packed,"expanded_bytes":expanded,
            "resident_packed_bytes":resident_pixels*3,"resident_expanded_bytes":resident_pixels*4,
            "resident_frames":min(len(clip.images),CACHE_FRAMES),
            "minimum_reference_scene_bytes":BG_BYTES+RESERVE+resident_pixels*4,
            "minimum_2d_scene_conservative_bytes":BG_BYTES*2+RESERVE+resident_pixels*4,
            "diagnostics":clip.diagnostics}

def export_clip(clip,out):
    """New directory bundle; retains transparent PNGs and engine raw bytes."""
    validate_clip(clip)
    out=Path(out).resolve()
    if out.exists(): raise FileExistsError(f"不会覆盖已有目录：{out}")
    out.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".prism-clip-",dir=out.parent))
    try:
        (stage/"frames").mkdir()
        frame_paths=[]
        for i,im in enumerate(clip.images):
            rel=f"frames/frame-{i:03}.png"
            im.save(stage/rel)
            frame_paths.append(rel)
        digest=hashlib.sha256()
        with (stage/"sprite.rgb565a8").open("wb") as out_file:
            for im in clip.images:
                raw=packed_rgb565a8(im);out_file.write(raw);digest.update(raw)
        doc={"format":"prism-sprite-clip","version":1,
             **report(clip),"frame_paths":frame_paths,"packed_file":"sprite.rgb565a8",
             "packed_sha256":digest.hexdigest()}
        (stage/"clip.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        # Explicitly a layer fragment, not a standalone theme or installable app.
        layer={"path":"layers/ly-animation.rgb565a8","x":clip.x,"y":clip.y,
               "width":clip.width,"height":clip.height,"frames":len(clip.images),"fps":clip.fps,
               "role":"character","periods":511,"weather":127,"when":"always",
               "motion":"still","travel":0,"cycle_ms":0}
        (stage/"layer-entry.json").write_text(json.dumps(layer,indent=2)+"\n",encoding="utf-8")
        if out.exists(): raise FileExistsError(out)
        stage.rename(out)
        return out/"clip.json"
    finally:
        if stage.exists(): shutil.rmtree(stage)

def load_clip(path):
    path=Path(path).resolve(strict=True)
    root=path.parent
    if path.stat().st_size>65536: raise ValueError("clip.json 超出大小限制。")
    doc=json.loads(path.read_text(encoding="utf-8-sig"))
    if doc.get("format")!="prism-sprite-clip" or doc.get("version")!=1:
        raise ValueError("不是 Prism 动画清单。")
    n,fps=doc["frames"],doc["fps"]
    if type(n)!=int or not 2<=n<=MAX_FRAMES: raise ValueError("动画帧数无效。")
    check_fps(fps)
    x,y,w,h=check_box(tuple(doc[k] for k in ("x","y","width","height")))
    paths=doc["frame_paths"]
    if paths!=[f"frames/frame-{i:03}.png" for i in range(n)]:
        raise ValueError("动画清单包含不允许的帧路径。")
    frames=[]
    if (root/"frames").is_symlink(): raise ValueError("帧目录不能为链接。")
    for rel in paths:
        p=root/rel
        if p.is_symlink() or not p.is_file(): raise ValueError(f"帧缺失或为链接: {rel}")
        with Image.open(p) as im:
            if im.format!="PNG" or im.size!=(w,h): raise ValueError(f"帧尺寸不匹配: {rel}")
            frames.append(im.convert("RGBA"))
    clip=Clip(x,y,fps,tuple(frames),doc.get("diagnostics",{}))
    validate_clip(clip)
    return clip

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--ffmpeg")
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--fps",type=int,default=8)
    p.add_argument("--frames",type=int,default=12)
    p.add_argument("--box",type=int,nargs=4,default=[0,0,460,460],metavar=("X","Y","W","H"))
    p.add_argument("--key",default="#ff00ff")
    p.add_argument("--no-key",action="store_true")
    p.add_argument("--tolerance",type=int,default=32)
    p.add_argument("--softness",type=int,default=36)
    p.add_argument("--dedupe",action="store_true")
    p.add_argument("--trim-last",action="store_true")
    a=p.parse_args()
    if a.video is None:
        from animation_gui import launch
        launch();return
    if a.out is None:p.error("--video requires --out NEW_DIRECTORY")
    frames=run_ffmpeg(a.video,a.start,a.fps,a.frames,a.ffmpeg)
    clip=prepare(frames,fps=a.fps,box=tuple(a.box),key=None if a.no_key else a.key,
                 tolerance=a.tolerance,softness=a.softness,dedupe=a.dedupe,trim_last=a.trim_last)
    path=export_clip(clip,a.out)
    print(json.dumps(report(clip),ensure_ascii=False,indent=2))
    print("Exported:",path)

if __name__=="__main__":
    main()
