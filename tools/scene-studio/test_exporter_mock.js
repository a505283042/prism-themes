/* Node mock verifies ordering, handling hidden layers, metadata and cleanup.
   Does not simulate actual Adobe document rendering or saveAs implementation. */
const vm=require("node:vm"), fs=require("node:fs"), assert=require("node:assert/strict");
const raw=fs.readFileSync(__dirname+"/Photoshop_Export_Prism.jsx","utf8").replace(/^#target photoshop\s*/,"");
const files=new Map(), folders=new Set(), saves=[], alerts=[], calls=[];
const roots=[
    {name:"skip.notes",visible:true},
    {name:"猫咪＠前景",visible:true},
    {name:"tree@p=night",visible:false},
    {name:"sky.dawn",visible:true}
].map(l=>({...l,typename:"ArtLayer",kind:"normal",blendMode:"normal",grouped:false}));
const d={
    width:{as:()=>920},height:{as:()=>920},mode:"rgb",bitsPerChannel:8,layers:roots,
    duplicate(){
        const dup={
            layers:roots.map(l=>({...l})),colorProfileName:"sRGB IEC61966-2.1",
            saveAs(file){const vis=this.layers.filter(l=>l.visible).map(l=>l.name);
                assert.equal(vis.length,1);saves.push(vis[0]);files.set(file.fsName,"PNG");},
            close(option){calls.push(option)}
        };
        return dup;
    }
};
function Folder(path){this.fsName=path}
Object.defineProperty(Folder.prototype,"exists",{get(){return folders.has(this.fsName)}});
Folder.prototype.create=function(){folders.add(this.fsName);return true};
Folder.selectDialog=()=>new Folder("/exports");
function File(path){this.fsName=path}
Object.defineProperty(File.prototype,"exists",{get(){return files.has(this.fsName)}});
File.prototype.open=function(){return true};File.prototype.write=function(s){files.set(this.fsName,s)};
File.prototype.close=function(){};
const app={documents:[d],activeDocument:d,displayDialogs:"before"};
vm.runInNewContext(raw,{app,Folder,File,DocumentMode:{RGB:"rgb"},BitsPerChannelType:{EIGHT:8},
    LayerKind:{NORMAL:"normal"},BlendMode:{NORMAL:"normal",PASSTHROUGH:"pass"},
    DialogModes:{NO:"no"},PNGSaveOptions:function(){},Extension:{LOWERCASE:"lower"},
    SaveOptions:{DONOTSAVECHANGES:"no-save"},alert:s=>alerts.push(s),confirm:()=>true});
assert.deepEqual(saves,["sky.dawn","tree@p=night","猫咪＠前景"]);
const metadata=JSON.parse([...files].find(([p])=>p.endsWith("/layers.json"))[1]);
assert.equal(metadata.order,"back-to-front");assert.equal(metadata.width,920);
assert.equal(metadata.layers[1].visible_in_ps,false);
assert.equal(metadata.layers[2].name,"猫咪＠前景");
assert.deepEqual(metadata.layers.map(l=>l.file),["layer-000.png","layer-001.png","layer-002.png"]);
assert.equal(roots[2].visible,false);assert.equal(app.activeDocument,d);
assert.equal(app.displayDialogs,"before");assert.deepEqual(calls,["no-save"]);
assert.match(alerts.at(-1),/Export complete/);
console.log("PASS: JSX mock root order, hidden variants, PNG file names, Unicode metadata, original untouched");
