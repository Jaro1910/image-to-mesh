# Test ruchu (z scripts/kraina/5_testy/test_ruchu.py, wejście GLB): obrót kości startowych łańcuchów o 30°, ile siatki rusza, jak daleko ciągnie, rozciąganie krawędzi.
# WY=<katalog> blender -b --python test_ruchu.py -- <szkielet.glb> ...   -> <katalog>/<id>.json
import bpy, sys, json, re, os
import numpy as np
from mathutils import Quaternion
WY=os.environ["WY"]
for f in sys.argv[sys.argv.index("--")+1:]:
    ID=f.split("/")[-2]; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f)
    a=next(o for o in bpy.data.objects if o.type=="ARMATURE"); o=next(x for x in bpy.data.objects if x.type=="MESH" and (x.parent==a or any(m.type=="ARMATURE" for m in x.modifiers))); bpy.context.view_layer.update()
    me=o.data; n=len(me.vertices); e=np.empty(len(me.edges)*2,int); me.edges.foreach_get("vertices",e); e=e.reshape(-1,2)
    dg=bpy.context.evaluated_depsgraph_get()
    def wsp():
        dg.update(); m=o.evaluated_get(dg).to_mesh(); c=np.empty(n*3); m.vertices.foreach_get("co",c); o.evaluated_get(dg).to_mesh_clear(); return c.reshape(-1,3)
    mw=np.array(o.matrix_world)[:3,:3]; c0=wsp(); c0w=c0@mw.T; S=float((c0w.max(0)-c0w.min(0)).max()) or 1; l0=np.linalg.norm(c0[e[:,0]]-c0[e[:,1]],axis=1)+1e-9
    B=a.data.bones; am=np.array(a.matrix_world); wyb=[b for b in B if b.name!="Root" and (b.parent is None or b.parent.name=="Root" or len(b.parent.children)>1) and len(b.children)>0]
    def _pod(x): return 1+sum(_pod(c) for c in x.children)
    wyb=sorted(wyb,key=lambda b:-_pod(b))[:14]
    wyn=[]
    for b in wyb:
        def pod(x): return [x]+[y for c in x.children for y in pod(c)]
        P=np.array([list(am[:3,:3]@np.array(x.head_local)+am[:3,3]) for x in pod(b)]+[list(am[:3,:3]@np.array(x.tail_local)+am[:3,3]) for x in pod(b)])
        pb=a.pose.bones[b.name]; pb.rotation_mode="QUATERNION"; pb.rotation_quaternion=Quaternion((1,0,0),0.5236)
        c=wsp(); pb.rotation_quaternion=(1,0,0,0)
        cw=c@mw.T; d=np.linalg.norm(cw-c0w,axis=1); ru=d>0.003*S; r=int(ru.sum())
        od=np.linalg.norm((c0w[ru][:,None,:]-P[None,:,:]),axis=2).min(1)/S if r else np.zeros(1)
        rozc=np.linalg.norm(c[e[:,0]]-c[e[:,1]],axis=1)/l0
        wyn.append({"k":b.name,"rusza":r,"daleko_p99":round(float(np.percentile(od,99)),3),"rozc_p999":round(float(np.percentile(rozc,99.9)),2),"rozc_gt3":int((rozc>3).sum())})
    os.makedirs(WY,exist_ok=True); json.dump({"id":ID,"v":n,"testy":wyn},open(f"{WY}/{ID}.json","w"))
