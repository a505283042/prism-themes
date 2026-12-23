"""Modal visual path editor. No rotation or new firmware fields."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal, InvalidOperation
import math
import time

from path_motion import (DEFAULT_ANCHOR, MAX_KEYS, MIN_COORD, MAX_COORD,
                         default_track, crossing_track, insert_key, sample_key,
                         pose_at, validate_track)


def percent_to_permille(value):
    try:
        n=Decimal(value)*10
        if not n.is_finite() or not 0<=n<=2000 or n!=n.to_integral_value():raise ValueError
        return int(n)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError("百分比最多保留一位小数。") from None


def percent(value):
    return f"{value/10:g}"


def launch(parent,layers,index,options,period,weather,playing,choices,on_save,axis=None):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from PIL import ImageTk,Image
    from studio import preview

    layer=layers[index]
    x,y,r,b=layer.bbox; w,h=r-x,b-y
    anchor=deepcopy(options.get("anchor",DEFAULT_ANCHOR))
    track=deepcopy(options["track"]) if "track" in options else default_track(layer.bbox,anchor)
    validate_track(track,anchor,w,h)
    draft=deepcopy(options);draft.update(motion="path",travel=0,cycle_ms=0)
    local=list(layers)
    # A private layer options draft preserves source images and z-order.
    local[index]=replace(layer,options=draft)
    choices=list(choices)
    if draft.get("slot"):choices[draft["slot"]-1]=draft["variant"]

    win=tk.Toplevel(parent)
    win.title(f"路径动画 — {layer.name}")
    win.geometry("1100x735");win.minsize(920,660)
    win.transient(parent);win.grab_set()
    st=dict(track=track,anchor=anchor,selected=0,t=0,playing=False,start=0.0,
            fit_all=True,transform=(1.,0.,0.),drag=False,sync=False,photo=None,after=None)
    fields=[tk.StringVar(win) for _ in range(5)]
    ax=tk.StringVar(win);ay=tk.StringVar(win)
    slider=tk.DoubleVar(win,value=0)
    time_text=tk.StringVar(win); info=tk.StringVar(win)
    play_text=tk.StringVar(win,value="播放")
    status=tk.StringVar(win,value="拖动编号点，或修改右侧数值后应用。")
    overlay=tk.BooleanVar(win,value=True)

    def fail(e):messagebox.showerror("路径编辑器",str(e),parent=win)
    def guarded(fn):
        def call(*a):
            try:return fn(*a)
            except (ValueError,RuntimeError,tk.TclError) as e:fail(e)
        return call
    def stop():
        st["playing"]=False;play_text.set("播放")
    def sync_draft():
        draft.update(track=deepcopy(st["track"]),anchor=st["anchor"][:])
    def set_fields():
        k=st["track"][st["selected"]]
        for var,v in zip(fields,(k[0],k[1],k[2],percent(k[3]),k[4])):var.set(str(v))
        ax.set(percent(st["anchor"][0]));ay.set(percent(st["anchor"][1]))
        first=st["selected"]==0
        time_entry.configure(state="disabled" if first else "normal")
        delete_btn.configure(state="normal" if 0<st["selected"]<len(st["track"])-1 else "disabled")
        add_btn.configure(state="normal" if len(st["track"])<MAX_KEYS else "disabled")
    def update_table():
        st["sync"]=True
        try:
            keys=st["track"]
            existing=table.get_children()
            for iid in existing:
                if int(iid)>=len(keys):table.delete(iid)
            for i,k in enumerate(keys):
                values=(i+1,k[0],k[1],k[2],percent(k[3])+"%",k[4])
                if table.exists(str(i)):table.item(str(i),values=values)
                else:table.insert("","end",iid=str(i),values=values)
            iid=str(st["selected"])
            table.selection_set(iid);table.focus(iid)
        finally:st["sync"]=False
    def set_time(value):
        value=max(0,min(int(value),st["track"][-1][0]))
        st["t"]=value
        st["sync"]=True
        try:
            seek.configure(to=st["track"][-1][0])
            slider.set(value)
        finally:st["sync"]=False
    def apply_fields(redraw=True,seek_selected=True):
        """Apply all edited values atomically, never publish invalid keys."""
        stop()
        k=[int(fields[0].get()),int(fields[1].get()),int(fields[2].get()),
           percent_to_permille(fields[3].get()),int(fields[4].get())]
        a=[percent_to_permille(ax.get()),percent_to_permille(ay.get())]
        q=deepcopy(st["track"]);q[st["selected"]]=k
        validate_track(q,a,w,h)
        st.update(track=q,anchor=a)
        sync_draft();set_fields();update_table()
        set_time(k[0] if seek_selected else st["t"])
        if redraw:paint()
    def view_transform():
        cw=max(1,canvas.winfo_width());ch=max(1,canvas.winfo_height())
        if cw<100 or ch<100:cw,ch=610,570
        if st["fit_all"]:
            xs=[0,460]+[k[1] for k in st["track"]]
            ys=[0,460]+[k[2] for k in st["track"]]
            lo_x,hi_x=min(xs),max(xs);lo_y,hi_y=min(ys),max(ys)
        else:lo_x=lo_y=0;hi_x=hi_y=460
        s=min((cw-58)/max(1,hi_x-lo_x),(ch-58)/max(1,hi_y-lo_y),1.25)
        st["transform"]=(s,(cw-s*(lo_x+hi_x))/2,(ch-s*(lo_y+hi_y))/2)
    def point(x,y):
        s,ox,oy=st["transform"]
        return x*s+ox,y*s+oy
    def paint(reframe=False):
        if reframe:view_transform()
        sync_draft()
        im=preview(local,period,weather,playing,False,st["t"],tuple(choices),
                   inspect_layer=layer.name,axis=axis)
        # The full scene clips at 460×460. Offscreen key anchors are shown in
        # the surrounding dark editing area.
        s,ox,oy=st["transform"]
        n=max(1,round(460*s))
        if n!=460:im=im.resize((n,n),Image.Resampling.NEAREST)
        st["photo"]=ImageTk.PhotoImage(im,master=win)
        canvas.delete("all")
        canvas.create_image(ox,oy,anchor="nw",image=st["photo"])
        canvas.create_rectangle(ox,oy,ox+460*s,oy+460*s,outline="#8aa9ba",width=1)
        k=sample_key(st["track"],st["t"],loop=False)
        px,py,pw,ph,opacity=pose_at(st["track"],st["anchor"],w,h,st["t"],loop=False)
        if overlay.get():
            pts=[point(q[1],q[2]) for q in st["track"]]
            if len(pts)>1:
                canvas.create_line(*[z for p in pts for z in p],fill="#122333",width=4)
                canvas.create_line(*[z for p in pts for z in p],fill="#72dcf6",width=2,dash=(6,4))
                for i in range(len(pts)-1):
                    p1,p2=pts[i:i+2]
                    a=(p1[0]*.42+p2[0]*.58,p1[1]*.42+p2[1]*.58)
                    c=(p1[0]*.32+p2[0]*.68,p1[1]*.32+p2[1]*.68)
                    if math.hypot(c[0]-a[0],c[1]-a[1])>5:
                        canvas.create_line(*a,*c,fill="#72dcf6",arrow="last",width=2)
            a,c=point(px,py),point(px+pw,py+ph)
            canvas.create_rectangle(*a,*c,outline="#ffd36b",dash=(3,2))
            for i,(a,b) in enumerate(pts):
                selected=i==st["selected"];radius=11 if selected else 9
                canvas.create_oval(a-radius,b-radius,a+radius,b+radius,fill="#fbd274" if selected else "#204052",
                                   outline="white" if selected else "#93cbde",width=2)
                canvas.create_text(a,b,text=str(i+1),fill="#142231" if selected else "white",font=("TkDefaultFont",9,"bold"))
            a,b=point(k[1],k[2])
            canvas.create_line(a-5,b,a+5,b,fill="#ff7d62",width=2)
            canvas.create_line(a,b-5,a,b+5,fill="#ff7d62",width=2)
        time_text.set(f"{st['t']/1000:.3f} / {st['track'][-1][0]/1000:.3f} 秒")
        offscreen=px+pw<=0 or py+ph<=0 or px>=460 or py>=460
        info.set(f"当前 X {k[1]}  Y {k[2]}  |  {pw}×{ph}px  |  {percent(k[3])}%  |  Alpha {opacity}"+("  · 完全离屏" if offscreen else ""))
    def choose(i,commit=True):
        if commit:apply_fields(redraw=False,seek_selected=False)
        stop();st["selected"]=i
        set_fields();update_table();set_time(st["track"][i][0]);paint()
    def selection(_):
        if st["sync"]:return
        selected=table.selection()
        if not selected:return
        i=int(selected[0])
        if i==st["selected"]:return
        try:choose(i)
        except ValueError as e:
            update_table();fail(e)
    def drag_start(e):
        if not overlay.get():return
        pts=[point(k[1],k[2]) for k in st["track"]]
        i=min(range(len(pts)),key=lambda i:math.hypot(e.x-pts[i][0],e.y-pts[i][1]))
        if math.hypot(e.x-pts[i][0],e.y-pts[i][1])>16:return
        choose(i);st["drag"]=True
        # Hold view transform fixed throughout drag.
    def drag_move(e):
        if not st["drag"]:return
        s,ox,oy=st["transform"]
        k=st["track"][st["selected"]]
        k[1]=max(MIN_COORD,min(MAX_COORD,round((e.x-ox)/s)))
        k[2]=max(MIN_COORD,min(MAX_COORD,round((e.y-oy)/s)))
        set_fields();update_table();set_time(k[0]);paint()
    def drag_end(_):st["drag"]=False
    def scrub(v):
        if st["sync"]:return
        stop();st["t"]=round(float(v));paint()
    def toggle_play():
        if st["playing"]:stop();return
        apply_fields(redraw=False,seek_selected=False)
        if st["t"]==st["track"][-1][0]:set_time(0)
        st["start"]=time.monotonic()-st["t"]/1000
        st["playing"]=True;play_text.set("暂停")
    def tick():
        if not win.winfo_exists():return
        if st["playing"]:
            set_time(int((time.monotonic()-st["start"])*1000)%st["track"][-1][0])
            paint()
        st["after"]=win.after(100,tick)
    def add():
        apply_fields(redraw=False,seek_selected=False)
        t=st["t"];keys=st["track"]
        if t==0 or t==keys[-1][0] or any(k[0]==t for k in keys):
            i=min(st["selected"],len(keys)-2)
            t=(keys[i][0]+keys[i+1][0])//2
        q,i=insert_key(keys,t)
        validate_track(q,st["anchor"],w,h)
        st["track"]=q;choose(i,commit=False)
    def delete():
        apply_fields(redraw=False)
        i=st["selected"]
        if not 0<i<len(st["track"])-1:raise ValueError("起点和终点不能删除。")
        del st["track"][i];choose(i-1,commit=False)
    def preset():
        apply_fields(redraw=False)
        if not messagebox.askyesno("飞行模板","将当前路径替换为从左侧飞入、中央变大、右侧飞出的三关键帧路径？",parent=win):return
        st["track"]=crossing_track(layer.bbox,st["anchor"])
        choose(0,commit=False);paint(reframe=True)
    def fit(all_points):
        st["fit_all"]=all_points;paint(reframe=True)
    def set_anchor(a,b):
        ax.set(str(a));ay.set(str(b));apply_fields()
    def close():
        stop()
        if st["after"] is not None:win.after_cancel(st["after"])
        win.grab_release();win.destroy()
    def save():
        apply_fields(redraw=False)
        # Callback performs full studio-level validation and switches backend.
        on_save(deepcopy(draft));close()
    win.protocol("WM_DELETE_WINDOW",close)

    top=ttk.Frame(win,padding=(12,9));top.pack(fill="x")
    ttk.Label(top,text=layer.name,font=("TkDefaultFont",13,"bold")).pack(side="left")
    ttk.Label(top,text=f"原始精灵 {w}×{h}  |  {len(layer.frames) or 1} 帧 @ {layer.fps} FPS  |  Prism2D").pack(side="left",padx=12)
    body=ttk.Panedwindow(win,orient="horizontal");body.pack(fill="both",expand=True,padx=10)
    left=ttk.Frame(body,padding=4);right=ttk.Frame(body,padding=4)
    body.add(left,weight=3);body.add(right,weight=2)
    tools=ttk.Frame(left);tools.pack(fill="x",pady=(0,4))
    ttk.Button(tools,text="适合全部路径",command=lambda:fit(True)).pack(side="left")
    ttk.Button(tools,text="仅看屏幕",command=lambda:fit(False)).pack(side="left",padx=3)
    ttk.Checkbutton(tools,text="路径及位置框",variable=overlay,command=paint).pack(side="right")
    canvas=tk.Canvas(left,bg="#24323b",highlightthickness=0,width=590,height=490)
    canvas.pack(fill="both",expand=True)
    canvas.bind("<Configure>",lambda _:paint(reframe=True))
    canvas.bind("<Button-1>",guarded(drag_start));canvas.bind("<B1-Motion>",guarded(drag_move));canvas.bind("<ButtonRelease-1>",drag_end)
    timeline=ttk.Frame(left);timeline.pack(fill="x",pady=(6,0))
    ttk.Button(timeline,textvariable=play_text,command=guarded(toggle_play),width=8).pack(side="left")
    ttk.Button(timeline,text="回到起点",command=lambda:(stop(),set_time(0),paint())).pack(side="left",padx=4)
    ttk.Label(timeline,textvariable=time_text).pack(side="right")
    seek=ttk.Scale(left,from_=0,to=track[-1][0],variable=slider,command=scrub)
    seek.pack(fill="x",pady=4)
    ttk.Label(left,textvariable=info).pack(anchor="w")
    ttk.Label(left,text="黄色框为精灵实际大小；蓝色编号点为锚点。末帧仅在编辑时停留。",wraplength=560).pack(anchor="w",pady=(4,0))
    ttk.Label(right,text="关键帧",font=("TkDefaultFont",12,"bold")).pack(anchor="w")
    table=ttk.Treeview(right,columns=("n","ms","x","y","scale","opacity"),show="headings",height=8,selectmode="browse")
    for key,label,width in (("n","#",28),("ms","时间 ms",75),("x","X",53),("y","Y",53),("scale","缩放",69),("opacity","Alpha",55)):
        table.heading(key,text=label);table.column(key,width=width,stretch=True,anchor="center")
    table.pack(fill="x",pady=4);table.bind("<<TreeviewSelect>>",selection)
    buttons=ttk.Frame(right);buttons.pack(fill="x")
    add_btn=ttk.Button(buttons,text="+ 插入关键帧",command=guarded(add));add_btn.pack(side="left")
    delete_btn=ttk.Button(buttons,text="删除中间帧",command=guarded(delete));delete_btn.pack(side="left",padx=4)
    ttk.Button(buttons,text="飞行模板",command=guarded(preset)).pack(side="right")
    box=ttk.LabelFrame(right,text="选中关键帧",padding=8);box.pack(fill="x",pady=8)
    for i,(label,var) in enumerate(zip(("时间 (ms)","锚点 X","锚点 Y","缩放 (%)","透明度 (0–255)"),fields)):
        row=i//2;col=(i%2)*2
        ttk.Label(box,text=label).grid(row=row,column=col,sticky="w",padx=3,pady=4)
        entry=ttk.Entry(box,textvariable=var,width=9)
        entry.grid(row=row,column=col+1,sticky="ew",padx=3)
        entry.bind("<Return>",guarded(lambda _:apply_fields()))
        if i==0:time_entry=entry
    box.columnconfigure(1,weight=1);box.columnconfigure(3,weight=1)
    ttk.Label(box,text="透明度 0 为完全透明，255 为不额外透明。",wraplength=370).grid(row=3,column=0,columnspan=4,sticky="w",pady=4)
    ab=ttk.LabelFrame(right,text="全路径统一锚点 (%)",padding=8);ab.pack(fill="x")
    ttk.Label(ab,text="X").grid(row=0,column=0);ttk.Entry(ab,textvariable=ax,width=9).grid(row=0,column=1,padx=4)
    ttk.Label(ab,text="Y").grid(row=0,column=2);ttk.Entry(ab,textvariable=ay,width=9).grid(row=0,column=3,padx=4)
    ttk.Button(ab,text="中心",command=guarded(lambda:set_anchor(50,50))).grid(row=1,column=0,columnspan=2,sticky="ew",pady=4)
    ttk.Button(ab,text="底部居中",command=guarded(lambda:set_anchor(50,100))).grid(row=1,column=2,columnspan=2,sticky="ew",pady=4)
    ttk.Button(right,text="应用关键帧及锚点",command=guarded(apply_fields)).pack(fill="x",pady=8)
    ttk.Label(right,text="2–8 点 · 线性插值 · 10–200% · 源/目标 ≤128×128\n原动作帧独立循环。修改 Z 顺序仍回到 PS。\n编辑时强制显示所选层；其他层保持条件筛选。",justify="left",wraplength=385).pack(anchor="w")
    foot=ttk.Frame(win,padding=10);foot.pack(fill="x")
    ttk.Label(foot,textvariable=status).pack(side="left")
    ttk.Button(foot,text="取消",command=close).pack(side="right",padx=4)
    ttk.Button(foot,text="保存路径到图层",command=guarded(save)).pack(side="right")
    update_table();set_fields();set_time(0)
    win.update_idletasks();paint(reframe=True);st["after"]=win.after(100,tick)
