"""Frame Break • masks to motion meshes, monocular depth stages and seeded 3D camera panels."""
from pathlib import Path
from io import BytesIO
import json,hashlib
import torch
import numpy as np
from scipy import ndimage as nd
from scipy.spatial import Delaunay
from PIL import Image,ImageDraw
from .nodes import ENGINE
from .easylens import media,recipe as R
from .frame_glb import frame_glb

CAT='Snapchat Lens/Frame Break'
abc='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'
def pack(n): return ''.join(abc[int(i)//64]+abc[int(i)%64] for i in np.ravel(n))
def tens(im):return torch.from_numpy(np.asarray(im,dtype=np.float32)/255.)[None]
def image(art):return Image.fromarray(media.to_numpy(art[0])[...,:3])
def save(im,ext='png'):
    f=BytesIO()
    im.save(f,format='PNG' if ext=='png' else 'JPEG',quality=95)
    return ENGINE.store(f.getvalue(),ext),f.getvalue()
def contour(mask):
    # Trace the outer ring without adding an OpenCV dependency.
    edge=mask & ~nd.binary_erosion(mask)
    ys,xs=np.where(edge)
    return np.column_stack([xs,ys])

class MotionMesh:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'art':('IMAGE',),'mask':('MASK',),
               'motion':(['Whale','Koi','Butterfly'],),'volume':('FLOAT',{'default':.93,'min':.0,'max':1.3,'step':.01}),
               'flex':('FLOAT',{'default':1.,'min':0.,'max':1.7,'step':.05}),
               'density':('INT',{'default':37,'min':24,'max':50})}}
    RETURN_TYPES=('FRAME_MESH','IMAGE','IMAGE','FILE_3D_GLB')
    RETURN_NAMES=('actor','wireframe','bend_weights','actor_glb')
    FUNCTION='make'
    CATEGORY=CAT
    def make(self,art,mask,motion,volume,flex,density):
        im=image(art)
        m=media.mask_to_numpy(mask[0] if mask.ndim==3 else mask,im.size)
        labels,total=nd.label(m>151)
        if not total:raise ValueError('Connect a white subject mask.')
        binary=nd.binary_fill_holes(labels==np.argmax(np.bincount(labels.ravel())[1:])+1)
        ys,xs=np.where(binary)
        if len(xs)<1200:raise ValueError('Use one connected subject and leave space on all sides.')
        l,r,t,b=xs.min(),xs.max()+1,ys.min(),ys.max()+1
        rgb=np.asarray(im)[t:b,l:r,:]
        binary=binary[t:b,l:r]
        h,w=binary.shape
        # Extend the interior colours outside the silhouette to avoid a bright fringe on the mesh.
        solid=nd.binary_erosion(binary,iterations=2)
        if not solid.any():raise ValueError('Subject is too thin to create a mesh.')
        iy,ix=nd.distance_transform_edt(~solid,return_distances=False,return_indices=True)
        rgb=rgb[iy,ix]
        texture,png=save(Image.fromarray(rgb))
        dist=nd.distance_transform_edt(np.pad(binary,1))[1:-1,1:-1]
        dist=nd.gaussian_filter(dist,w/330)
        pitch=max(w,h)/density
        edge=contour(binary)
        # Uniform boundary bins remove crowded, needle-shaped triangles.
        _,keep=np.unique(np.floor(edge/(pitch*.36)).astype(int),axis=0,return_index=True)
        edge=edge[keep]
        v,u=np.mgrid[0:h:pitch*.866,0:w:pitch]
        u[::2]+=pitch*.5
        inside=nd.map_coordinates(dist,[v,u],order=1)>pitch*.47
        pts=np.vstack([edge,np.stack([u[inside],v[inside]],axis=1)])
        q=np.round(pts/[w-1,h-1]*1023).astype(int)
        q=np.unique(q,axis=0)
        pts=q/1023.*[w-1,h-1]
        tri=Delaunay(pts).simplices[:,::-1].copy()
        p=pts[tri]
        a=p.mean(axis=1)
        valid=nd.map_coordinates(binary.astype(float),[a[:,1],a[:,0]],order=1)>.26
        for j in range(3):
            mid=(p[:,j]+p[:,(j+1)%3])*.5
            valid&=(nd.map_coordinates(binary.astype(float),[mid[:,1],mid[:,0]],order=1)>.05)|(np.linalg.norm(p[:,j]-p[:,(j+1)%3],axis=1)<pitch*.76)
        tri=tri[valid]
        used,ids=np.unique(tri.ravel(),return_inverse=True)
        tri=ids.reshape(-1,3).astype('<u2')
        q=q[used]
        pts=pts[used]
        if len(q)>=4096 or len(q)<8:raise ValueError('Try a simpler mask or a lower density.')
        di=nd.map_coordinates(dist,[pts[:,1],pts[:,0]],order=1)
        thick=(np.sqrt(np.maximum(0,di*(2*dist.max()-di)))/w)*volume
        thick=np.where(di<2.1,0,thick)
        z=np.rint(np.clip(thick,0,.6)*4095).astype(int)
        uv=q/1023.
        xyz=np.c_[uv[:,0]-.5,(.5-uv[:,1])*h/w,z/4095.]
        actor=dict(v=pack(np.c_[q,z]),t=pack(tri),ratio=round(h/w,5),motion=motion,flex=flex,tex=texture)
        # The same distance along the spine or wing is used in the runtime animation.
        wgt=(np.clip((.72-uv[:,0])/.72,0,1)**1.8 if motion!='Butterfly' else np.abs(uv[:,0]-.5)*2)
        out=[]
        for k in (0,1):
            canvas=Image.new('RGB',(1650,1220),'#100e24')
            pen=ImageDraw.Draw(canvas)
            scale=1440*min(1,.71*w/h)
            xy=(np.array([825,612])+xyz[:,:2]*[scale,-scale]).astype(int)
            for idx in tri:
                pt=[tuple(xy[j]) for j in idx]
                zc=xyz[idx,2].mean()
                wt=wgt[idx].mean()
                if k:
                    col=tuple(int(np.interp(wt,[0,.55,1],r)) for r in [[78,232,255],[244,106,224],[227,187,102]])
                    pen.polygon(pt,fill=col,outline=col)
                else:pen.polygon(pt,fill=(30,28+int(zc*124),71),outline='#63f6ed',width=2)
            if k:
                line=np.array([[.5,.06],[.5,.94]]) if motion=='Butterfly' else np.array([[x,np.median(uv[np.abs(uv[:,0]-x)<.065,1])] for x in np.linspace(.07,.93,9) if np.any(np.abs(uv[:,0]-x)<.065)])
                line=(line-[.5,.5])*[scale,scale*h/w]+[825,612]
                pen.line(list(map(tuple,line)),fill='#221639',width=12)
                for x,y in line:pen.ellipse((x-19,y-19,x+19,y+19),fill='white',outline='#221639',width=7)
            out.append(tens(canvas.resize((880,650),Image.Resampling.LANCZOS)))
        return actor,*out,frame_glb(xyz,uv,tri,png)

class DepthStage:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'scene':('IMAGE',),'geometry':('DA3_GEOMETRY',),
                'parallax':('FLOAT',{'default':.82,'min':.0,'max':1.3,'step':.01})}}
    RETURN_TYPES=('FRAME_STAGE','IMAGE')
    RETURN_NAMES=('stage','depth_mesh')
    FUNCTION='make'
    CATEGORY=CAT
    def make(self,scene,geometry,parallax):
        im=image(scene)
        a=geometry['depth'][0].detach().cpu().float().numpy().squeeze()
        near,far=np.nanpercentile(a,[3,97])
        a=nd.gaussian_filter(np.clip(np.nan_to_num((far-a)/max(1e-6,far-near)),0,1),2.1)
        n,m=23,37
        d=np.rint(np.asarray(Image.fromarray(a).resize((n,m),Image.Resampling.BILINEAR))*255).astype('uint8')
        cv=Image.new('RGB',(840,1190),'#100e24')
        pen=ImageDraw.Draw(cv)
        x,y=np.meshgrid(np.linspace(-.5,.5,n),np.linspace(-.5,.5,m))
        xy=np.stack((373+x*493+d*.89*parallax,554+y*908-x*118+d*.32*parallax),axis=-1)
        for i in range(m-1):
            for j in range(n-1):
                poly=[tuple(xy[a,b].astype(int)) for a,b in [(i,j),(i+1,j),(i+1,j+1),(i,j+1)]]
                pen.polygon(poly,fill='#251f44',outline='#55f8e7' if d[i,j]>92 else '#c983bc',width=3)
        return dict(z=d.tobytes().hex(),n=n,m=m,parallax=parallax,tex=save(im,'png')[0]),tens(cv)

def tiled(seed,count,centre):
    rng=np.random.default_rng(seed)
    ar=.5625
    pts=[[.5*ar,centre]]
    for i in range(count-1):
        # A dense impact area and a looser ring around it.
        if i<count//4:
            a=2*np.pi*i/(count//4)
            r=rng.uniform(.068,.124)
            pts.append([ar*.5+np.cos(a)*r,centre+np.sin(a)*r])
        else:
            pool=rng.uniform([.006,.01],[ar-.006,.99],size=(6,2))
            d=np.linalg.norm(pool[:,None,:]-np.array(pts)[None,:,:],axis=-1).min(axis=1)
            pts.append(pool[d.argmax()].tolist())
    pts=np.array(pts)
    for i,p in enumerate(pts):
        cell=[np.array(a) for a in [[0.,0.],[ar,0.],[ar,1.],[0.,1.]]]
        for j,q in enumerate(pts):
            if i==j:continue
            mid=(q+p)/2
            u=q-p
            result=[]
            for a,b in zip(cell,cell[1:]+cell[:1]):
                aa=(a-mid)@u
                bb=(b-mid)@u
                if aa<=0:result.append(a)
                if (aa<0)!=(bb<0):result.append(a+(b-a)*(aa/(aa-bb)))
            cell=result
        yield np.array(cell)/[ar,1]

class CameraBreak:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'pieces':('INT',{'default':42,'min':20,'max':80}),
               'seed':('INT',{'default':24,'min':1,'max':99999}),
               'centre_y':('FLOAT',{'default':.43,'min':.25,'max':.7,'step':.01}),
               'rim':(['Mint','Rose','Gold'],)}}
    RETURN_TYPES=('FRAME_CUT','IMAGE')
    RETURN_NAMES=('pattern','timing_map')
    CATEGORY=CAT
    FUNCTION='make'
    def make(self,pieces,seed,centre_y,rim):
        cv=Image.new('RGB',(675,1200),'#131025')
        pen=ImageDraw.Draw(cv)
        cells=[]
        for cell in tiled(seed,pieces,centre_y):
            a=np.linalg.norm((cell.mean(0)-[.5,centre_y])*[.5625,1])
            col=tuple(int(np.interp(a,[0,.14,.29,.55],v)) for v in [[255,245,121,26],[220,112,72,28],[114,170,187,63]])
            pts=[tuple(i) for i in (cell*[673,1198]+1).astype(int)]
            pen.polygon(pts,fill=col,outline='#14122c',width=4)
            x,y=cell.mean(0)*[673,1198]+1
            pen.ellipse((x-5,y-5,x+5,y+5),fill='white')
            cells.append(pack(np.rint(cell*4095).astype(int)))
        return dict(parts=cells,origin=centre_y,rim=rim),tens(cv)

def whoosh():
    from scipy.signal import butter,sosfilt
    fs=44100
    t=np.arange(0,int(fs*2.45))/fs
    g=np.random.default_rng(277)
    s=np.zeros_like(t)
    for dt in [.17,.73,1.63]:
        x=np.maximum(0,t-dt)
        s+=np.sin(2*np.pi*(49*x+.94*(1-np.exp(-115*x))))*np.exp(-x*8)*.25
    s+=np.exp(-((t-.32)/.21)**2)*sosfilt(butter(2,[600,6300],btype='bandpass',fs=fs,output='sos'),g.standard_normal(t.size))*.16
    for i in range(23):
        x=np.maximum(0,t-g.uniform(.12,1.01))
        s+=np.sin(2*np.pi*g.choice([554,831,1109,1397,1661,2217])*x)*np.exp(-x*11)*.043
    s*=np.minimum(1,t*300)
    return media.audio_to_mp3(s,fs,1)

class FrameBreak:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'actor':('FRAME_MESH',),'stage':('FRAME_STAGE',),'fracture':('FRAME_CUT',),
               'trigger':(['Auto','Mouth opens','Brows up','Tap'],),
               'duration':('FLOAT',{'default':3.6,'min':2.6,'max':6.,'step':.1}),
               'impact':('FLOAT',{'default':1.,'min':.65,'max':1.35,'step':.05}),
               'audio':('BOOLEAN',{'default':True})},
               'optional':{'actor_2':('FRAME_MESH',),'stage_2':('FRAME_STAGE',),'actor_3':('FRAME_MESH',),'stage_3':('FRAME_STAGE',)}}
    RETURN_TYPES=('EASYLENS',)
    RETURN_NAMES=('lens',)
    CATEGORY=CAT
    FUNCTION='make'
    @classmethod
    def IS_CHANGED(cls,**kwargs):
        return hashlib.sha256(Path(__file__).with_name('frame.js').read_bytes()).hexdigest()
    def make(self,actor,stage,fracture,trigger,duration,impact,audio,actor_2=None,stage_2=None,actor_3=None,stage_3=None):
        parts=[]
        textures={}
        worlds=[]
        def add(key,name,**args):parts.append(dict(key=key,name=name,inputs=args))
        for i,(a,b) in enumerate(((actor,stage),(actor_2,stage_2),(actor_3,stage_3))):
            if not a and not b:continue
            if not (a and b):raise ValueError('Connect both an actor and a stage for each pair.')
            for j,src in enumerate((a,b)):
                n=str(2*i+j)
                textures['assetName'+n]=R.S('slot'+n)
                textures['assetTexture'+n]=R.FILE([src['tex']],'texture')
            worlds.append(dict(actor={k:v for k,v in a.items() if k!='tex'},stage={k:v for k,v in b.items() if k!='tex'},slot=i*2))
        add('rscene','Core3D')
        add('rfeed','Device Camera')
        add('ratlas','Texture Store',**textures)
        add('rtouch','Touch Events',enableHint=R.B(False))
        add('rface','Face Events',enableHint=R.B(False))
        if audio:add('rsfx','Sound',audioTrack=R.FILE([ENGINE.store(whoosh(),'mp3')],'mp3'),volume=R.N(.84),loops=R.N(0))
        cfg=dict(pattern=fracture,worlds=worlds,trigger=trigger,duration=duration,impact=impact,audio=audio)
        code=Path(__file__).with_name('frame.js').read_text().replace('__DATA__',json.dumps(cfg,separators=(',',':')))
        return (R.add_part(None,'Frame Break',parts,code=[code]),)

NODE_CLASS_MAPPINGS={'EasyLensMotionMesh':MotionMesh,'EasyLensDepthStage':DepthStage,'EasyLensCameraBreak':CameraBreak,'EasyLensFrameBreak':FrameBreak}
NODE_DISPLAY_NAME_MAPPINGS={'EasyLensMotionMesh':'Lens: Motion Mesh','EasyLensDepthStage':'Lens: Depth Stage','EasyLensCameraBreak':'Lens: Fracture','EasyLensFrameBreak':'Lens: Frame Break'}
