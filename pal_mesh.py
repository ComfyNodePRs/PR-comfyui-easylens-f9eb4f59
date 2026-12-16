"""Fit a closed shell to one foreground mask. z² solves a Poisson problem on its interior."""
from io import BytesIO
import numpy as np
import json,struct
from comfy_api.latest import Types
from scipy import ndimage as nd, sparse
from scipy.sparse.linalg import spsolve
from PIL import Image,ImageDraw

def inflate(im,m,air,n,r):
    labels,count=nd.label(m>=140)
    if not count:raise ValueError('Connect a white foreground mask on black.')
    keep=nd.binary_fill_holes(labels==np.argmax(np.bincount(labels.ravel())[1:])+1)
    y,x=np.where(keep)
    if x.size<190:raise ValueError('The object is too small. Use a large, solid silhouette.')
    side=int(max(np.ptp(x),np.ptp(y))*1.075)+2
    l=int((x.min()+x.max()-side)/2)
    t=int((y.min()+y.max()-side)/2)
    crop=(l,t,l+side,t+side)
    tex=im.crop(crop).resize((640,640),Image.Resampling.LANCZOS)
    mask=Image.fromarray(keep.astype('uint8')*255).crop(crop)
    inside=np.array(mask.resize((129,129),Image.Resampling.LANCZOS))>154
    sy,sx=np.indices(inside.shape)
    dist=nd.distance_transform_edt(inside)
    cy,cx=np.unravel_index((dist-.14*np.hypot(sx-64,sy-64)).argmax(),inside.shape)
    if dist[cy,cx]<16:raise ValueError('Choose a more compact shape with space for two eyes.')
    # Discrete Dirichlet problem. Pressure is constant and the outline is pinned to zero.
    ys,xs=np.where(inside)
    ids=np.full(inside.shape,-1)
    ids[ys,xs]=np.arange(len(ys))
    A=sparse.eye(len(ys),format='csr')*4
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
        neighbors=ids[ys+dy,xs+dx]
        good=neighbors>=0
        A-=sparse.csr_matrix((np.ones(good.sum()),(np.flatnonzero(good),neighbors[good])),shape=A.shape)
    u=np.zeros_like(dist)
    u[inside]=spsolve(A,np.ones(len(ys)))
    z=np.sqrt(np.maximum(0,u/u.max()))*air
    angles=np.arange(n)*(np.pi*2/n)
    dx,dy=np.cos(angles),-np.sin(angles)
    def field(a,s):
        return nd.map_coordinates(a,[cy+s*dy,cx+s*dx],order=1,mode='constant')
    step=np.arange(200*4)[:,None]/4
    q=field(dist,step)>0.98
    rad=np.argmax(~q,axis=0)/4.-.54
    if (q & (step>rad+5)).sum()>n*13:raise ValueError('Use a solid outline without deep overhangs. Try filling the mask.')
    rad=nd.gaussian_filter1d(rad,.56,mode='wrap')
    lengths=np.rint(rad*2).astype(int)
    rad=lengths*.5
    rho=np.sin(np.arange(r+1)[:,None]*np.pi*.5/r)
    samples=field(z,rad*rho)
    samples[-1]=0
    # Narrow terminal strip to remove edge artefacts and round the two sides together.
    samples[-2]=np.minimum(samples[-2],samples[-3]*.62)
    Z=np.rint(samples*255).astype(np.uint8)
    X=(cx+rad*rho*dx-64)/60.
    Y=(64-cy-rad*rho*dy)/60.
    xyz=np.stack((X,Y,Z/255.),axis=-1)
    def side(front):
        a=xyz.copy()
        if not front:a[:,:,2]*=-1
        return np.vstack([a[0,:1],a[1:r+int(front)].reshape(-1,3)])
    verts=np.vstack([side(True),side(False)])
    tris=[]
    skip=1+r*n
    for back in (0,1):
        def idx(i,j):
            return (skip if back and i!=r else 0)+(1+(i-1)*n+j%n if i else 0)
        for i in range(1,r+1):
            for j in range(n):
                b=idx(i,j)
                c=idx(i,j+1)
                a=idx(i-1,j)
                tris.append([a,b,c][::-1] if back else [a,b,c])
                if i>1:
                    d=idx(i-1,j+1)
                    tris.append([a,c,d][::-1] if back else [a,c,d])
    tris=np.array(tris,dtype='<u2')
    uv=.5+verts[:,:2]*np.array([60/129,-60/129])
    # Cool shadow to warm highlight. Inspection output only.
    colors=np.array([[30,28,71],[72,90,216],[79,255,235],[250,131,205],[255,224,132]],float)
    rgb=np.dstack([np.interp(z/air,np.linspace(0,1,5),v) for v in colors.T])
    rgb[~inside]=[16,14,36]
    heat=Image.fromarray(rgb.astype('uint8')).resize((640,640),Image.Resampling.BICUBIC)
    cfg=dict(cx=int(cx),cy=int(cy),s=round(float(dist[cy,cx]/60),4),n=n,r=r,
             e=bytes(lengths.astype('uint8')).hex(),z=Z.tobytes().hex())
    return cfg,tex,heat,z,verts,tris,uv

def wire(p,tri):
    x,y,z=p.T
    X=.8*x+.6*z
    Y=.973*y+.23*(.8*z-.6*x)
    Z=.973*(.8*z-.6*x)-.23*y
    xy=np.stack((510+470*X,510-470*Y),-1).astype(int).tolist()
    im=Image.new('RGB',(1024,1024),(16,14,36))
    d=ImageDraw.Draw(im)
    for i in np.argsort(Z[tri].mean(1)):
        face=tri[i]
        d.polygon([tuple(xy[j]) for j in face],fill=(29,30,65),outline=(76,231,229) if z[face].mean()>.018 else (239,113,185),width=2)
    return im.resize((640,640),Image.Resampling.LANCZOS)

def pal_glb(p,uv,tri,png):
    p=np.array(p,dtype='<f4')*.075
    uv=np.array(uv,dtype='<f4')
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
    doc=dict(asset=dict(version='2.0',generator='ComfyUI Easy Lens / Pop Pals'),scene=0,scenes=[dict(nodes=[0])],
        nodes=[dict(mesh=0,name='Pop Pal')],meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1,TEXCOORD_0=2),indices=3,material=0)])],
        materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=.08,roughnessFactor=.45))],
        textures=[dict(source=0)],images=[dict(bufferView=4,mimeType='image/png')],buffers=[dict(byteLength=len(buf))],bufferViews=views,accessors=access)
    meta=json.dumps(doc,separators=(',',':')).encode()
    meta+=b' '*(-len(meta)%4)
    buf.extend(b'\0'*(-len(buf)%4))
    data=struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+len(buf),len(meta),b'JSON')+meta+struct.pack('<I4s',len(buf),b'BIN\0')+buf
    return Types.File3D(BytesIO(data),file_format='glb')
