# Sklejenie wierzchołków rozciętych na szwach UV (remove_doubles 1e-5, kształt i UV bez zmian) -> GLB dla SkinTokens. blender -b --python sklej_postac.py -- <we.glb> <wy.glb>
import bpy,sys,bmesh,json,collections,numpy as np
we,wy=sys.argv[sys.argv.index("--")+1:][:2]
def komp(me):
    n=len(me.vertices); ed=np.empty(len(me.edges)*2,int); me.edges.foreach_get("vertices",ed); ed=ed.reshape(-1,2); par=list(range(n))
    def f(x):
        while par[x]!=x: par[x]=par[par[x]]; x=par[x]
        return x
    for u,v in ed:
        a,b=f(int(u)),f(int(v))
        if a!=b: par[a]=b
    return len(set(f(i) for i in range(n)))
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=we)
o=max([x for x in bpy.data.objects if x.type=="MESH"],key=lambda x:len(x.data.vertices))
for x in list(bpy.data.objects):
    if x is not o: bpy.data.objects.remove(x,do_unlink=True)
k0,n0=komp(o.data),len(o.data.vertices)
bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-5); bm.to_mesh(o.data); bm.free(); o.data.update()
k1,n1=komp(o.data),len(o.data.vertices)
o.select_set(True); bpy.context.view_layer.objects.active=o
bpy.ops.export_scene.gltf(filepath=wy,export_format="GLB",use_selection=True)
print("@@",json.dumps({"wierzcholki":[n0,n1],"kawalki":[k0,k1]}))
