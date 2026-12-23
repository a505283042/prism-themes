"""Run on Windows or Linux with a GUI display: python test_path_gui.py."""
import os
import unittest
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from test_path import scene
from path_editor import launch

@unittest.skipUnless(os.environ.get("PRISM_GUI_TEST")=="1","GUI display opt-in: PRISM_GUI_TEST=1")
class GuiTest(unittest.TestCase):
    def test_editor_drag_scrub_save_cancel(self):
        root=tk.Tk();self.addCleanup(root.destroy)
        root.geometry("1160x780")
        layers=scene();idx=len(layers)-2
        original=deepcopy(layers[idx].options)
        results=[]
        root.report_callback_exception=lambda a,b,c:self.fail(str(b))
        def walk(widget):
            for c in widget.winfo_children():
                yield c
                yield from walk(c)
        def open_editor():
            launch(root,layers,idx,deepcopy(original),1,1,False,(1,1),results.append)
            root.update()
            return next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        win=open_editor()
        tree=next(w for w in walk(win) if isinstance(w,ttk.Treeview))
        canvas=next(w for w in walk(win) if isinstance(w,tk.Canvas))
        def button(label):
            return next(w for w in walk(win) if isinstance(w,ttk.Button) and w.cget("text")==label)
        tree.selection_set("1");root.update()
        self.assertEqual(tree.selection(),("1",))
        # Drag the selected second marker a few px, read the edited key from table.
        mark=next(i for i in canvas.find_all() if canvas.type(i)=="text" and canvas.itemcget(i,"text")=="2")
        x,y=map(round,canvas.coords(mark))
        canvas.event_generate("<Button-1>",x=x,y=y)
        canvas.event_generate("<B1-Motion>",x=x+15,y=y+10)
        canvas.event_generate("<ButtonRelease-1>",x=x+15,y=y+10)
        root.update()
        self.assertNotEqual(int(tree.item("1","values")[2]),original["track"][1][1])
        seek=next(w for w in walk(win) if isinstance(w,ttk.Scale))
        seek.set(750);root.update()
        button("+ 插入关键帧").invoke();root.update()
        self.assertEqual(len(tree.get_children()),6)
        button("保存路径到图层").invoke();root.update()
        self.assertEqual(len(results),1);self.assertEqual(len(results[0]["track"]),6)
        self.assertEqual(layers[idx].options,original)
        win=open_editor();button("取消").invoke();root.update()
        self.assertEqual(len(results),1)
        self.assertEqual(layers[idx].options,original)

if __name__=="__main__":
    os.environ["PRISM_GUI_TEST"]="1"
    unittest.main(verbosity=2)
