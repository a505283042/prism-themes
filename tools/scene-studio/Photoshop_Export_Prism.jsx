#target photoshop
/* Export each top-level Photoshop layer/group as a full-canvas PNG.
   Never modify the original PSD. Ordered bottom -> top, hidden variants included. */
(function () {
    function quote(s) {
        s = String(s);
        var out = '"', i, c, n, h;
        for (i=0;i<s.length;i++) {
            c=s.charAt(i); n=s.charCodeAt(i);
            if (c=='"' || c=='\\') out+='\\'+c;
            else if (n<32 || n>126) {
                h=n.toString(16);
                out+='\\u'+('0000'+h).slice(-4);
            } else out+=c;
        }
        return out+'"';
    }
    function pad(n) { return ('000'+n).slice(-3); }
    if (!app.documents.length) { alert("Open your PSD first."); return; }
    var orig=app.activeDocument, dup=null, meta=null;
    var oldDialogs=app.displayDialogs, out=null;
    try {
        var w=Number(orig.width.as("px")), h=Number(orig.height.as("px"));
        if (w!==h || w<460 || w>4096 || Math.round(w)!==w)
            throw new Error("Use a square 460–4096 px PSD (460/920/1840 recommended).");
        if (orig.mode!==DocumentMode.RGB || orig.bitsPerChannel!==BitsPerChannelType.EIGHT)
            throw new Error("Use RGB, 8 bits/channel, sRGB IEC61966-2.1.");
        var rows=[], names={}, passThrough=[], i, j, layer, name;
        for (i=orig.layers.length-1;i>=0;i--) {
            layer=orig.layers[i]; name=String(layer.name);
            if (/^skip[.:]/i.test(name)) continue;
            if (names["#"+name]) throw new Error("Duplicate top-level layer name: "+name);
            names["#"+name]=true;
            /* Cross-layer adjustment/blending cannot be reproduced as sprites. */
            if (layer.typename==="ArtLayer") {
                if (layer.grouped) throw new Error("Clipping mask at root: "+name+"; group it with its base.");
                if (layer.kind!==LayerKind.NORMAL && layer.kind!==LayerKind.TEXT &&
                    layer.kind!==LayerKind.SMARTOBJECT && layer.kind!==LayerKind.SOLIDFILL)
                    throw new Error("Unsupported root layer type: "+name+"; put self-contained effects in a group or rasterize a copy.");
            }
            if (layer.blendMode!==BlendMode.NORMAL &&
                !(layer.typename==="LayerSet" && layer.blendMode===BlendMode.PASSTHROUGH))
                throw new Error("Non-normal root blend mode: "+name+"; isolate/bake it within its own group.");
            if (layer.typename==="LayerSet" && layer.blendMode===BlendMode.PASSTHROUGH) passThrough.push(name);
            rows.push({index:i,name:name,file:'layer-'+pad(rows.length)+'.png',visible:layer.visible});
        }
        if (!rows.length || rows.length>128) throw new Error("Need 1–128 exportable root layers/groups.");
        if (passThrough.length && !confirm("Pass-through groups: "+passThrough.join(", ")+"\nExternal adjustment/blending may look different when isolated. For exact appearance use Normal groups. Continue?")) return;
        var parent=Folder.selectDialog("Choose a folder for the Prism layer export");
        if (!parent) return;
        var d=new Date();
        var stamp=d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate())+"-"+d.getTime();
        out=new Folder(parent.fsName+"/PrismExport-"+stamp);
        if (out.exists || !out.create()) throw new Error("Cannot create a new export folder.");
        app.displayDialogs=DialogModes.NO;
        dup=orig.duplicate("PrismExport-TEMP",false);
        app.activeDocument=dup;
        /* The original PSD should already be sRGB; convert only this copy if needed. */
        if (dup.colorProfileName!=="sRGB IEC61966-2.1") {
            dup.convertProfile("sRGB IEC61966-2.1",Intent.RELATIVECOLORIMETRIC,true,false);
        }
        for (j=0;j<dup.layers.length;j++) dup.layers[j].visible=false;
        var opts=new PNGSaveOptions(); opts.interlaced=false;
        var records=[];
        for (i=0;i<rows.length;i++) {
            var row=rows[i];
            layer=dup.layers[row.index]; layer.visible=true;
            var file=new File(out.fsName+"/"+row.file);
            dup.saveAs(file,opts,true,Extension.LOWERCASE);
            if (!file.exists) throw new Error("PNG export failed: "+row.name);
            layer.visible=false;
            records.push('{"name":'+quote(row.name)+',"file":'+quote(row.file)+
                         ',"visible_in_ps":'+(row.visible?"true":"false")+'}');
        }
        meta=new File(out.fsName+"/layers.json"); meta.encoding="UTF8";
        if (!meta.open("w")) throw new Error("Cannot write layers.json.");
        meta.write('{"format":"prism-ps-export","version":1,"width":'+w+',"height":'+h+
                   ',"order":"back-to-front","layers":['+records.join(',\n')+']}\n');
        meta.close(); meta=null;
        alert("Export complete: "+rows.length+" layers.\n"+out.fsName+"\nOpen layers.json in Prism Scene Studio.");
    } catch(e) {
        alert("Prism export stopped: "+e.message+
              (out?"\nIncomplete folder (do not import without layers.json): "+out.fsName:""));
    } finally {
        if (meta) try { meta.close(); } catch(ignored) {}
        if (dup) try { dup.close(SaveOptions.DONOTSAVECHANGES); } catch(ignored2) {}
        app.activeDocument=orig;
        app.displayDialogs=oldDialogs;
    }
})();
