"""Make local, padded chroma-key H3 reference images from transparent PS layers."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import numpy as np
from PIL import Image, ImageCms
from animation import check_box, color_rgb, SIZE

def read_png(path):
    with Image.open(path) as im:
        if im.format != "PNG" or max(im.size) > 4096:
            raise ValueError("需要边长不超过 4096 的 PNG。")
        rgba=im.convert("RGBA")
        if im.info.get("icc_profile"):
            rgb=ImageCms.profileToProfile(rgba.convert("RGB"),ImageCms.ImageCmsProfile(io.BytesIO(im.info["icc_profile"])),ImageCms.createProfile("sRGB"),outputMode="RGB")
            rgb.putalpha(rgba.getchannel("A"))
            rgba=rgb
        return rgba

def make_reference(image, *, width=768, height=768, padding=12, key="#00ff00",
                   layer=None, target_box=None):
    if type(width)!=int or type(height)!=int or not 128<=width<=2048 or not 128<=height<=2048:
        raise ValueError("参考图宽高须在 128–2048。")
    if type(padding)!=int or not 0<=padding<=35:
        raise ValueError("留边比例须在 0–35%。")
    k=color_rgb(key)
    if target_box is not None: target_box=list(check_box(tuple(target_box)))
    rgba=image.convert("RGBA")
    alpha=rgba.getchannel("A")
    box=alpha.getbbox()
    if box is None or alpha.getextrema()==(255,255):
        raise ValueError("需要已经抠好的透明 PNG，不能从不透明整幅图片自动分离角色。")
    cropped=rgba.crop(box)
    mx=round(width*padding/100); my=round(height*padding/100)
    scale=min((width-2*mx)/cropped.width,(height-2*my)/cropped.height)
    w=max(1,min(width-2*mx,round(cropped.width*scale)))
    h=max(1,min(height-2*my,round(cropped.height*scale)))
    x=(width-w)//2; y=(height-h)//2
    fitted=cropped.resize((w,h),Image.Resampling.LANCZOS)
    canvas=Image.new("RGBA",(width,height),tuple(k)+(255,))
    canvas.alpha_composite(fitted,(x,y))
    pixels=np.asarray(cropped,dtype=np.int16); opaque=pixels[:,:,3]>=224
    near=(np.max(np.abs(pixels[:,:,:3]-np.array(k,dtype=np.int16)),axis=2)<=68)&opaque
    risk=float(near.sum()/max(1,opaque.sum()))
    meta={"format":"prism-h3-reference","version":1,"layer":layer,
          "source_size":list(rgba.size),"source_alpha_bbox":list(box),
          "target_box":target_box,
          "target_anchor_bottom_center":None if target_box is None else [target_box[0]+target_box[2]/2,target_box[1]+target_box[3]],
          "reference_size":[width,height],"reference_bbox":[x,y,w,h],
          "key_color":key.lower(),"padding_percent":padding,
          "foreground_near_key_fraction":round(risk,6),
          "reference_file":"reference.png","transparent_file":"subject.png"}
    return canvas.convert("RGB"), cropped, meta

def export_reference(image, out, **kwargs):
    ref, subject, meta=make_reference(image,**kwargs)
    out=Path(out).resolve()
    if out.exists(): raise FileExistsError(f"不会覆盖已有目录：{out}")
    out.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".prism-h3-",dir=out.parent))
    try:
        ref.save(stage/"reference.png");subject.save(stage/"subject.png")
        meta["reference_sha256"]=hashlib.sha256((stage/"reference.png").read_bytes()).hexdigest()
        (stage/"reference.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (stage/"prompt.zh-CN.txt").write_text(
            "保持参考图中角色、画风、服装、身体比例和原有坐姿。固定镜头、角色位置和大小。"
            "只做轻微呼吸、眨眼及局部摆动。保留纯色背景 "+meta["key_color"]+"，"
            "不添加阴影、景物、字幕，不改变背景颜色，不让角色或尾巴超出画面。"
            "动画约3秒，首尾姿态尽量一致。\n",encoding="utf-8")
        if out.exists():raise FileExistsError(out)
        stage.rename(out)
        return out/"reference.json"
    finally:
        if stage.exists():shutil.rmtree(stage)

def load_reference(path):
    data=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if data.get("format")!="prism-h3-reference" or data.get("version")!=1:
        raise ValueError("不是 Prism H3 参考素材清单。")
    color_rgb(data["key_color"])
    if data.get("target_box") is not None:check_box(tuple(data["target_box"]))
    return data

def launch(parent=None,source=None,layer=None,target_box=None):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox,colorchooser,simpledialog
    from PIL import ImageTk
    win=tk.Toplevel(parent) if parent else tk.Tk()
    win.title("Prism Scene Studio v0.4 — H3 参考图")
    win.geometry("900x590");win.minsize(760,510)
    path=tk.StringVar(win,value=str(source or ""))
    size=tk.StringVar(win,value="768×768")
    padding=tk.StringVar(win,value="12")
    key=tk.StringVar(win,value="#00ff00")
    name=tk.StringVar(win,value=layer or "独立 PNG")
    status=tk.StringVar(win,value="透明 PNG → 带留白的纯色参考图；不修改原文件。")
    state={"preview":None}
    def browse():
        p=filedialog.askopenfilename(parent=win,filetypes=[("透明 PNG","*.png")])
        if p:path.set(p);name.set("独立 PNG");refresh()
    def choose():
        _,c=colorchooser.askcolor(key.get(),parent=win)
        if c:key.set(c);refresh()
    def params():
        w,h=map(int,size.get().split("×"))
        same=source is not None and Path(path.get()).resolve()==Path(source).resolve()
        return dict(width=w,height=h,padding=int(padding.get()),key=key.get(),
                    layer=layer if same else None,target_box=target_box if same else None)
    def refresh():
        try:
            ref,_,meta=make_reference(read_png(path.get()),**params())
            ref.thumbnail((470,470),Image.Resampling.LANCZOS)
            state["preview"]=ImageTk.PhotoImage(ref,master=win)
            preview.configure(image=state["preview"])
            risk=meta["foreground_near_key_fraction"]
            status.set(f"参考图 {meta['reference_size']} · 场景目标框 {meta['target_box'] or '未绑定'}"+
                       (f" · 注意：{risk*100:.1f}% 角色像素接近色键，建议换品红或蓝色！" if risk>0.005 else ""))
        except Exception as e:status.set(str(e))
    def save():
        try:
            im=read_png(path.get()); opts=params()
            _,_,meta=make_reference(im,**opts)
            if meta["foreground_near_key_fraction"]>0.005 and not messagebox.askyesno("色键冲突","角色本身含有接近背景色的像素，生成后可能被误抠。建议先换色。仍要导出？",parent=win,default="no"):return
            base=filedialog.askdirectory(parent=win,title="选择参考素材输出父目录")
            if not base:return
            dirname=simpledialog.askstring("参考素材","新文件夹名称",initialvalue="h3-reference",parent=win)
            if not dirname:return
            if dirname in (".","..") or Path(dirname).name!=dirname or any(c in dirname for c in '/\\:*?"<>|'):
                raise ValueError("请输入普通文件夹名称。")
            p=export_reference(im,Path(base)/dirname,**opts)
            messagebox.showinfo("导出成功",f"{p.parent}\n把 reference.png 交给 H3，reference.json 留在本地。",parent=win)
        except Exception as e:messagebox.showerror("导出失败",str(e),parent=win)
    left=ttk.Frame(win,padding=12);left.pack(side="left",fill="both",expand=True)
    right=ttk.Frame(win,padding=10);right.pack(side="right",fill="both")
    ttk.Label(left,text="源透明 PNG（PS 原始分辨率）").pack(anchor="w")
    ttk.Entry(left,textvariable=path,width=35).pack(fill="x",pady=4)
    ttk.Button(left,text="选择 PNG",command=browse).pack(anchor="w")
    ttk.Label(left,textvariable=name,wraplength=330).pack(anchor="w",pady=6)
    ttk.Label(left,text="参考图尺寸").pack(anchor="w")
    ttk.Combobox(left,textvariable=size,values=("768×768","512×768","768×512","1024×1024","768×1024","1024×768"),state="readonly").pack(fill="x")
    ttk.Label(left,text="每侧留边（%）").pack(anchor="w",pady=(6,0))
    ttk.Spinbox(left,textvariable=padding,from_=0,to=35).pack(fill="x")
    ttk.Label(left,text="纯色背景").pack(anchor="w",pady=(6,0))
    ttk.Entry(left,textvariable=key).pack(fill="x")
    ttk.Button(left,text="选择背景色",command=choose).pack(anchor="w")
    ttk.Button(left,text="预览",command=refresh).pack(fill="x",pady=8)
    ttk.Button(left,text="导出 H3 参考素材",command=save).pack(fill="x")
    ttk.Label(left,textvariable=status,wraplength=320).pack(fill="x",pady=10)
    preview=ttk.Label(right);preview.pack()
    if source:refresh()
    if not parent:win.mainloop()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--png",type=Path);p.add_argument("--out",type=Path)
    p.add_argument("--width",type=int,default=768);p.add_argument("--height",type=int,default=768)
    p.add_argument("--padding",type=int,default=12);p.add_argument("--key",default="#00ff00")
    p.add_argument("--box",type=int,nargs=4);p.add_argument("--layer")
    a=p.parse_args()
    if a.png is None:launch();return
    if a.out is None:p.error("--out required")
    print(export_reference(read_png(a.png),a.out,width=a.width,height=a.height,padding=a.padding,key=a.key,target_box=a.box,layer=a.layer))

if __name__=="__main__":main()
