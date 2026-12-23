"""Tkinter video clip editor. Uses the same validation and exporter as CLI."""
from __future__ import annotations
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
from PIL import Image, ImageTk, ImageDraw

from animation import prepare, run_ffmpeg, export_clip, report, MAX_FRAMES

def launch(parent=None,initial_box=(0,0,460,460),on_export=None):
    win=tk.Toplevel(parent) if parent else tk.Tk()
    win.title("Prism Scene Studio v0.4 — 视频转精灵动画")
    win.geometry("1050x720");win.minsize(920,650)
    variables={
        "video":tk.StringVar(win),"ffmpeg":tk.StringVar(win),
        "start":tk.StringVar(win,value="0"),"fps":tk.StringVar(win,value="8"),
        "count":tk.StringVar(win,value="12"),"key":tk.StringVar(win,value="#00ff00"),
        "tol":tk.StringVar(win,value="32"),"soft":tk.StringVar(win,value="36"),
        "x":tk.StringVar(win,value=str(initial_box[0])),"y":tk.StringVar(win,value=str(initial_box[1])),
        "w":tk.StringVar(win,value=str(initial_box[2])),"h":tk.StringVar(win,value=str(initial_box[3])),
        "key_on":tk.BooleanVar(win,value=True),"dedupe":tk.BooleanVar(win,value=False),
        "trim":tk.BooleanVar(win,value=False),"playing":tk.BooleanVar(win,value=False),
        "index":tk.DoubleVar(win,value=0),"status":tk.StringVar(win,value="选择 H3 或其他本地动画视频。"),
        "summary":tk.StringVar(win,value="没有已转换的帧"),"frame_label":tk.StringVar(win,value="—")
    }
    v=variables
    state={"clip":None,"photo":None,"raw":None,"raw_key":None,"busy":False,"closed":False,
           "timer":None,"job_id":0,"exported":None}
    results=queue.Queue()

    def browse_video():
        p=filedialog.askopenfilename(parent=win,title="选择动作源视频",filetypes=[
            ("视频","*.mp4 *.mov *.webm *.mkv *.avi"),("所有文件","*.*")])
        if p:v["video"].set(p)
    def browse_ffmpeg():
        p=filedialog.askopenfilename(parent=win,title="选择 ffmpeg 可执行文件",
                                     filetypes=[("FFmpeg","ffmpeg.exe ffmpeg"),("所有文件","*.*")])
        if p:v["ffmpeg"].set(p)
    def open_reference():
        from reference import load_reference
        p=filedialog.askopenfilename(parent=win,title="选择 H3 参考素材清单",filetypes=[("H3 参考清单","reference.json"),("JSON","*.json")])
        if not p:return
        try:
            meta=load_reference(p)
            if meta.get("target_box"):
                for n,val in zip(("x","y","w","h"),meta["target_box"]):v[n].set(str(val))
            v["key"].set(meta["key_color"]);v["key_on"].set(True)
            v["status"].set("参考图颜色、目标框已读取；请选择 H3 输出视频。")
        except Exception as e:messagebox.showerror("参考图错误",str(e),parent=win)
    def choose_key():
        _,color=colorchooser.askcolor(v["key"].get(),parent=win,title="选择纯色背景")
        if color:v["key"].set(color)
    def draw():
        clip=state["clip"]
        im=Image.new("RGBA",(460,460),(242,242,242,255))
        d=ImageDraw.Draw(im)
        for y in range(0,460,20):
            for x in range(0,460,20):
                if (x//20+y//20)%2:d.rectangle((x,y,min(x+19,459),min(y+19,459)),fill="#d4d8df")
        if clip:
            index=min(max(round(v["index"].get()),0),len(clip.images)-1)
            im.alpha_composite(clip.images[index],(clip.x,clip.y))
            d=ImageDraw.Draw(im)
            d.rectangle((clip.x,clip.y,clip.x+clip.width-1,clip.y+clip.height-1),outline="#19a477",width=1)
            v["frame_label"].set(f"{index+1}/{len(clip.images)} 帧")
        state["photo"]=ImageTk.PhotoImage(im,master=win)
        canvas.configure(image=state["photo"])
    def advance():
        state["timer"]=None
        if not state["closed"] and v["playing"].get() and state["clip"]:
            v["index"].set((round(v["index"].get())+1)%len(state["clip"].images))
            draw()
            state["timer"]=win.after(max(1,round(1000/state["clip"].fps)),advance)
    def play():
        if not state["clip"]:v["playing"].set(False)
        if state["timer"] is not None:win.after_cancel(state["timer"]);state["timer"]=None
        if v["playing"].get():advance()
    def mark_dirty(*_):
        # The previous result is still visible for reference, but export is
        # disabled until it matches the currently edited controls.
        if state["clip"]:
            export_btn.configure(state="disabled")
            v["status"].set("参数已更改，请重新转换后导出。")
    def source_key(path,ff,start,fps,count):
        source=Path(path).resolve(strict=True)
        st=source.stat()
        return (str(source),ff,start,fps,count,st.st_size,st.st_mtime_ns)
    def convert():
        if state["busy"]:return
        try:
            path=v["video"].get().strip()
            if not path:raise ValueError("请选择视频文件。")
            ff=v["ffmpeg"].get().strip() or None
            start=float(v["start"].get());fps=int(v["fps"].get());count=int(v["count"].get())
            raw_key=source_key(path,ff,start,fps,count)
            box=tuple(int(v[n].get()) for n in ("x","y","w","h"))
            params=dict(fps=fps,box=box,key=v["key"].get().strip() if v["key_on"].get() else None,
                        tolerance=int(v["tol"].get()),softness=int(v["soft"].get()),
                        dedupe=v["dedupe"].get(),trim_last=v["trim"].get())
        except Exception as e:messagebox.showerror("参数错误",str(e),parent=win);return
        v["playing"].set(False);play()
        state["busy"]=True;state["job_id"]+=1;job=state["job_id"]
        convert_btn.configure(state="disabled");export_btn.configure(state="disabled")
        v["status"].set("抽帧并处理透明边缘…（不修改源视频）")
        cached=state["raw"] if raw_key==state["raw_key"] else None
        # Snapshot configuration so no Tk API is accessed from the worker.
        def work():
            try:
                raw=cached if cached is not None else run_ffmpeg(path,start,fps,count,ff)
                clip=prepare(raw,**params)
                results.put((job,raw_key,raw,clip,None))
            except Exception as exc:results.put((job,raw_key,None,None,str(exc)))
        threading.Thread(target=work,daemon=True).start()
    def poll():
        if state["closed"]:return
        try:
            while True:
                job,raw_key,raw,clip,error=results.get_nowait()
                if job!=state["job_id"]:continue
                state["busy"]=False;convert_btn.configure(state="normal")
                if error:
                    v["status"].set("转换失败");messagebox.showerror("转换失败",error,parent=win)
                    continue
                state.update(clip=clip,raw=raw,raw_key=raw_key,exported=None)
                v["index"].set(0);slider.configure(to=len(clip.images)-1)
                d=report(clip);diag=d["diagnostics"]
                v["summary"].set(
                    f'{d["width"]}×{d["height"]} · {d["frames"]}帧 · {d["fps"]} FPS · {d["duration_seconds"]:.2f}s\n'
                    f'位置 ({d["x"]},{d["y"]}) · 磁盘 {d["packed_bytes"]/1024:.1f} KiB · 驻留 {d["resident_frames"]} 帧 {d["resident_expanded_bytes"]/1024:.1f} KiB\n'
                    f'2D 保守最低场景预算 {d["minimum_2d_scene_conservative_bytes"]/1048576:.2f} MiB（还未含其他图层）\n'
                    f'首尾差异 {diag["loop_seam_score"]:.3f}（0最接近）· 相邻重复 {diag["exact_adjacent_duplicates"]} 帧')
                warnings=[]
                if diag["touches_source_edge"]:warnings.append("角色触及源画面边界，检查裁切/抠图")
                if diag["source_all_opaque_after_key"]:warnings.append("源帧全部不透明，检查背景颜色")
                if diag["removed_adjacent"]:warnings.append("去重缩短了原动作时长")
                v["status"].set("转换完成"+("；"+"；".join(warnings) if warnings else "；请播放检查首尾衔接"))
                # If edits occurred during conversion, do not enable stale export.
                current=(v["video"].get().strip(),v["ffmpeg"].get().strip() or None)
                try:
                    now=source_key(current[0],current[1],float(v["start"].get()),int(v["fps"].get()),int(v["count"].get()))
                    # A tracked edit counter also covers key and box controls.
                    ready=(now==raw_key and state["editing_at_start"]==state["edits"])
                except Exception:ready=False
                if ready:
                    if diag["source_all_opaque_after_key"]:
                        v["status"].set("全部帧不透明：请检查色键 / Alpha。若确实需要不透明素材，可点击导出并确认。")
                    export_btn.configure(state="normal")
                else:v["status"].set("转换完成，但参数在转换中有修改，请再次转换。")
                draw();v["playing"].set(True);play()
        except queue.Empty:pass
        win.after(80,poll)
    def save():
        if not state["clip"]:return
        if state["clip"].diagnostics["source_all_opaque_after_key"]:
            if not messagebox.askyesno("动画没有透明背景","所有帧均不透明。通常是色键不匹配或透明视频解码丢失 Alpha。确定仍要导出？",parent=win,default="no"):return
        # Directory chooser is the parent. A separate named directory avoids
        # overwriting the original video, frames or installed theme.
        parent_dir=filedialog.askdirectory(parent=win,title="选择动画输出父目录")
        if not parent_dir:return
        from tkinter import simpledialog
        name=simpledialog.askstring("导出动画","新文件夹名称（建议角色-动作）：",
                                   initialvalue="character-idle",parent=win)
        if not name:return
        if Path(name).name!=name or name in (".","..") or any(c in name for c in '/\\:*?"<>|'):
            messagebox.showerror("目录名称无效","请输入一个普通文件夹名称。",parent=win);return
        try:
            path=export_clip(state["clip"],Path(parent_dir)/name)
            state["exported"]=path
            messagebox.showinfo("导出成功",f"{path}\n可在场景工具导入此 clip.json。",parent=win)
            if on_export:
                on_export(path)
        except Exception as exc:messagebox.showerror("导出失败",str(exc),parent=win)
    def close():
        state["closed"]=True
        if state["timer"] is not None:win.after_cancel(state["timer"])
        win.destroy()
    win.protocol("WM_DELETE_WINDOW",close)

    shell=ttk.Frame(win,padding=12);shell.pack(fill="both",expand=True)
    left=ttk.Frame(shell);right=ttk.Frame(shell)
    left.pack(side="left",fill="both",expand=True,padx=(0,12));right.pack(side="right",fill="y")
    ttk.Label(left,text="源视频与抽帧",font=("Microsoft YaHei UI",12,"bold")).pack(anchor="w")
    paths=ttk.Frame(left);paths.pack(fill="x",pady=5)
    for i,(label,name,fn) in enumerate((("动画视频","video",browse_video),("FFmpeg（可选）","ffmpeg",browse_ffmpeg))):
        ttk.Label(paths,text=label).grid(row=i,column=0,sticky="w",pady=4)
        ttk.Entry(paths,textvariable=v[name],width=30).grid(row=i,column=1,sticky="ew",padx=4)
        ttk.Button(paths,text="浏览",command=fn).grid(row=i,column=2)
    paths.columnconfigure(1,weight=1)
    ttk.Button(left,text="读取 H3 参考清单（可选）",command=open_reference).pack(anchor="w",pady=2)
    params=ttk.LabelFrame(left,text="截取参数",padding=6);params.pack(fill="x",pady=5)
    for i,(label,name,values) in enumerate((("起点（秒）","start",None),
                    ("播放/抽帧 FPS","fps",tuple(str(i) for i in range(1,11))),
                    ("最多帧数","count",tuple(str(i) for i in range(2,MAX_FRAMES+1))))):
        ttk.Label(params,text=label).grid(row=i,column=0,sticky="w",pady=3)
        if values:widget=ttk.Combobox(params,width=10,textvariable=v[name],values=values,state="readonly")
        else:widget=ttk.Entry(params,width=12,textvariable=v[name])
        widget.grid(row=i,column=1,sticky="w",padx=8)
    ttk.Checkbutton(params,text="去除相邻完全重复帧（会缩短时长）",variable=v["dedupe"]).grid(row=3,columnspan=2,sticky="w")
    ttk.Checkbutton(params,text="首尾完全相同时去除末帧",variable=v["trim"]).grid(row=4,columnspan=2,sticky="w")
    key=ttk.LabelFrame(left,text="纯色背景抠图",padding=6);key.pack(fill="x",pady=5)
    ttk.Checkbutton(key,text="启用色键（非 AI 语义抠图）",variable=v["key_on"]).grid(row=0,columnspan=3,sticky="w")
    ttk.Label(key,text="背景色").grid(row=1,column=0,sticky="w")
    ttk.Entry(key,textvariable=v["key"],width=12).grid(row=1,column=1)
    ttk.Button(key,text="选色",command=choose_key).grid(row=1,column=2,padx=3)
    for i,(label,name) in enumerate((("去除阈值","tol"),("边缘柔化","soft")),2):
        ttk.Label(key,text=label).grid(row=i,column=0,sticky="w")
        ttk.Entry(key,textvariable=v[name],width=9).grid(row=i,column=1,sticky="w",pady=2)
    pos=ttk.LabelFrame(left,text="目标框（460×460；等比缩放、水平居中、底部对齐）",padding=6)
    pos.pack(fill="x",pady=5)
    for i,(label,name) in enumerate((("X","x"),("Y","y"),("宽","w"),("高","h"))):
        ttk.Label(pos,text=label).grid(row=0,column=i*2)
        ttk.Entry(pos,textvariable=v[name],width=6).grid(row=0,column=i*2+1,padx=3)
    state["edits"]=0
    state["editing_at_start"]=0
    def edited(*args):
        state["edits"]+=1;mark_dirty(*args)
    for name in ("video","ffmpeg","start","fps","count","key","tol","soft","x","y","w","h","key_on","dedupe","trim"):
        v[name].trace_add("write",edited)
    def begin():
        state["editing_at_start"]=state["edits"];convert()
    convert_btn=ttk.Button(left,text="转换 / 重新处理",command=begin)
    convert_btn.pack(fill="x",pady=(8,3))
    export_btn=ttk.Button(left,text="导出动画文件夹",command=save,state="disabled")
    export_btn.pack(fill="x",pady=3)
    ttk.Label(left,textvariable=v["summary"],wraplength=490,justify="left").pack(anchor="w",pady=5)
    ttk.Label(right,text="共享坐标 / 循环预览",font=("Microsoft YaHei UI",12,"bold")).pack(anchor="w")
    canvas=ttk.Label(right);canvas.pack(pady=8)
    controls=ttk.Frame(right);controls.pack(fill="x")
    ttk.Checkbutton(controls,text="循环播放",variable=v["playing"],command=play).pack(side="left")
    ttk.Label(controls,textvariable=v["frame_label"]).pack(side="right")
    def scrub(value):
        v["index"].set(round(float(value)));draw()
    slider=ttk.Scale(right,from_=0,to=0,variable=v["index"],command=scrub)
    slider.pack(fill="x",pady=5)
    ttk.Label(win,textvariable=v["status"],padding=8,wraplength=1020,relief="sunken").pack(fill="x",side="bottom")
    draw();win.after(80,poll)
    if not parent:win.mainloop()

if __name__=="__main__":
    launch()
