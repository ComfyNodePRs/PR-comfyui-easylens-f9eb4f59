"""Pack the same surface, UVs and texture as the Core3D driver into a standalone glTF binary."""
from io import BytesIO
import json,struct
import numpy as np
from comfy_api.latest import Types

def driver_file(q,rim,png):
    rings,segments=q.shape[0]-1,q.shape[1]
    uv=[[.5,.5]]
    p=[[0.,0.,q[0,0]/255.]]
    tri=[]
    for i in range(1,rings+1):
        b=1+(i-1)*segments
        for j in range(segments):
            ang=2*np.pi*j/segments
            x,y=i*np.cos(ang)/rings,i*np.sin(ang)/rings
            p.append([x,y,q[i,j]/255.])
            uv.append([.5+.5*x*rim[j]/255.,.5-.5*y*rim[j]/255.])
            a=b+j
            c=b+(j+1)%segments
            if i==1:tri.append([0,a,c])
            else:tri.extend([[a-segments,a,c],[a-segments,c,c-segments]])
    p=np.array(p,dtype='<f4')*.0378
    uv=np.array(uv,dtype='<f4')
    tri=np.array(tri,dtype='<u2')
    n=np.zeros_like(p)
    u,v,w=p[tri].transpose(1,0,2)
    normals=np.cross(v-u,w-u)
    for t in tri.T:np.add.at(n,t,normals)
    n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9)
    buf=bytearray()
    views=[]
    access=[]
    def chunk(d,typ):
        buf.extend(b'\0'*(-len(buf)%4))
        views.append(dict(buffer=0,byteOffset=len(buf),byteLength=len(d),**({'target':typ} if typ else {})))
        buf.extend(d)
    for idx,(a,kind) in enumerate(zip((p,n,uv,tri.reshape(-1)),('VEC3','VEC3','VEC2','SCALAR'))):
        chunk(a.tobytes(),34963 if idx==3 else 34962)
        access.append(dict(bufferView=idx,componentType=5123 if idx==3 else 5126,count=len(a),type=kind))
    access[0].update(min=p.min(axis=0).tolist(),max=p.max(axis=0).tolist())
    chunk(png,None)
    doc=dict(asset=dict(version='2.0',generator='ComfyUI Easy Lens / SIGNAL'),scene=0,scenes=[dict(nodes=[0])],
        nodes=[dict(mesh=0,name='SIGNAL driver')],meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1,TEXCOORD_0=2),indices=3,material=0)])],
        materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=.08,roughnessFactor=.45))],
        textures=[dict(source=0)],images=[dict(bufferView=4,mimeType='image/png')],buffers=[dict(byteLength=len(buf))],bufferViews=views,accessors=access)
    meta=json.dumps(doc,separators=(',',':')).encode()
    meta+=b' '*(-len(meta)%4)
    buf.extend(b'\0'*(-len(buf)%4))
    data=struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+len(buf),len(meta),b'JSON')+meta+struct.pack('<I4s',len(buf),b'BIN\0')+buf
    return Types.File3D(BytesIO(data),file_format='glb')
