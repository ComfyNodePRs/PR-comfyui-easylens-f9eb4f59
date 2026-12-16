"""Doodle Drift, an image-to-course toolset for Easy Lens."""
import io, hashlib, json
from pathlib import Path
import numpy as np
import torch
from scipy import ndimage as nd
from PIL import Image, ImageDraw, ImageColor
from .nodes import ENGINE
from .easylens import media,recipe as R
from .frame_nodes import MotionMesh, tens, image, save, pack
from .frame_glb import frame_glb

CAT='Snapchat Lens/Doodle Drift'
abc='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'
def decode(data):
    return np.array([abc.index(a)*64+abc.index(b) for a,b in zip(data[::2],data[1::2])])
def pil(c):return tuple(int(round(v)) for v in c)
def color(c):return np.array(ImageColor.getrgb(c))
def down(img,w):return img.resize((w,int(img.height*w/img.width)),Image.Resampling.LANCZOS)
def png(img):
    buf=io.BytesIO()
    img.save(buf,format='PNG')
    return buf.getvalue()

class Course:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'drawing':('IMAGE',),'smoothing':('FLOAT',{'default':1.6,'min':.4,'max':7.,'step':.1}),'bends':('FLOAT',{'default':1.,'min':.25,'max':1.4,'step':.05}),'flip':('BOOLEAN',{'default':False})}}
    RETURN_TYPES=('DRIFT_LINE','IMAGE','IMAGE')
    RETURN_NAMES=('course','samples','road')
    FUNCTION='run'
    CATEGORY=CAT
    def run(self,drawing,smoothing,bends,flip):
        a=np.array(image(drawing).convert('L'),dtype=float)
        h,w=a.shape
        # Use the corners for the paper value so light-on-dark sketches work too.
        corners=np.r_[a[:4,:4].ravel(),a[:4,-4:].ravel(),a[-4:,:4].ravel(),a[-4:,-4:].ravel()]
        bg=np.median(corners)
        fg=(a>bg+58 if bg<128 else a<bg-58)
        ok=np.where(fg.sum(1)>0)[0]
        if len(ok)<max(12,h*.15):raise ValueError('Draw one strong stroke from the bottom to the top of the image.')
        pos=np.array([np.median(np.where(fg[i])[0]) for i in ok])
        t=np.linspace(0,1,193)
        x=np.interp(1-t,(ok-ok[0])/(ok[-1]-ok[0]),pos)
        x=nd.gaussian_filter1d(2*x/w-1,smoothing*1.92,mode='nearest')*bends*(-1 if flip else 1)
        x=np.clip(x,-1.2,1.2)
        v=np.gradient(x)
        def line(d,a,c,width):d.line(list(map(tuple,a)),fill=c,width=width,joint='curve')
        charts=[]
        for j in [0,1]:
            im=Image.new('RGB',(1200,1570),'#100e24')
            d=ImageDraw.Draw(im)
            for k in range(42,1200,52):
                for u in range(42,1570,52):d.ellipse((k-2,u-2,k+2,u+2),'#322f4a')
            xy=np.c_[600+x*480,1470-t*1370]
            if not j:
                for i,(px,py) in enumerate(xy[::6]):
                    d.line((124,py,px,py),'#673963',4)
                    d.line((px,py,1076,py),'#2f4e5d',4)
                line(d,xy,'#ff93c6',18)
                for px,py in xy[::6]:d.ellipse((px-13,py-13,px+13,py+13),'#74ffeb',outline='#131126',width=4)
            else:
                for col,width in [('#58ffef',168),('#252044',150),('#ff91bf',129),('#3e3666',103)]:line(d,xy,col,width)
                for i in range(0,192,5):line(d,xy[i:i+3],'#ffffff',9)
                for i in range(8,192,14):
                    px,py=xy[i]
                    d.ellipse((px-17,py-17,px+17,py+17),'#ffbd2b',outline='#fff29a',width=5)
            for idx,cc in [(0,'#58ffef'),(-1,'#ffe081')]:
                px,py=xy[idx]
                d.ellipse((px-31,py-31,px+31,py+31),cc,outline='#141125',width=6)
            charts.append(tens(down(im,712)))
        return dict(x=[round(float(u),4) for u in x]),*charts

class Kart:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'art':('IMAGE',),'mask':('MASK',),'geometry':('DA3_GEOMETRY',),
                'relief':('FLOAT',{'default':.16,'min':0.,'max':.32,'step':.01}),'density':('INT',{'default':39,'min':24,'max':50})}}
    RETURN_TYPES=('DRIFT_KART','IMAGE','IMAGE','FILE_3D_GLB')
    RETURN_NAMES=('kart','cutout','wireframe','kart_glb')
    FUNCTION='run'
    CATEGORY=CAT
    def run(self,art,mask,geometry,relief,density):
        # Use the same silhouette tessellator as Frame Break, then resample actual DA3 depth at the vertices.
        o,_,_,_=MotionMesh().make(art,mask,'Whale',0.,1.,density)
        im=image(art)
        m=media.mask_to_numpy(mask[0] if mask.ndim==3 else mask,im.size)
        labels,_=nd.label(m>151)
        a=nd.binary_fill_holes(labels==np.argmax(np.bincount(labels.ravel())[1:])+1)
        iy,ix=np.where(a)
        l,r,t,b=ix.min(),ix.max()+1,iy.min(),iy.max()+1
        maskc=a[t:b,l:r]
        w,h=r-l,b-t
        d=geometry['depth'][0].detach().cpu().float().numpy().squeeze()
        d=np.asarray(Image.fromarray(d).resize(im.size,Image.Resampling.BILINEAR))[t:b,l:r]
        near,far=np.nanpercentile(d[maskc],[3,97])
        dist=nd.gaussian_filter(np.clip((far-d)/max(far-near,1e-6),0,1),w*.006)
        uvz=decode(o['v']).reshape(-1,3)
        uv=uvz[:,:2]/1023
        z=nd.map_coordinates(dist,[uv[:,1]*(h-1),uv[:,0]*(w-1)],order=1)*relief
        uvz[:,2]=np.rint(z*4095).astype(int)
        tri=decode(o['t']).reshape(-1,3).astype('<u2')
        xyz=np.c_[uv[:,0]-.5,(.5-uv[:,1])*h/w,z]
        driver=dict(v=pack(uvz),t=o['t'],ratio=o['ratio'],tex=o['tex'])
        tex=Path(ENGINE.path(o['tex'])).read_bytes()
        cut=im.crop((l,t,r,b))
        mk=Image.fromarray(maskc.astype('uint8')*255)
        outputs=[]
        for wire in [False,True]:
            bg=Image.new('RGB',(1440,1140),'#100e24')
            pen=ImageDraw.Draw(bg)
            sz=min(1290/w,990/h)
            if not wire:
                sc=(round(w*sz),round(h*sz))
                bg.paste(cut.resize(sc),((1440-sc[0])//2,(1140-sc[1])//2),mk.resize(sc))
            else:
                pos=np.c_[720+w*sz*(xyz[:,0]*.82+xyz[:,2]*.52),610-w*sz*(xyz[:,1]*.93+xyz[:,0]*.15+xyz[:,2]*.2)]
                for idx in tri[xyz[tri,2].mean(1).argsort()]:
                    k=xyz[idx,2].mean()
                    pen.polygon([tuple(q) for q in pos[idx]],fill=(37,29+int(k*215),78),outline='#64ffe9' if k>.044 else '#d58cc8',width=2)
            outputs.append(tens(down(bg,816)))
        return driver,*outputs,frame_glb(xyz,uv,tri,tex)
class Paint:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'backdrop':('IMAGE',),'finish':(['Sorbet','After dark'],),'contrast':('FLOAT',{'default':1.,'min':.4,'max':1.4,'step':.05})}}
    RETURN_TYPES=('DRIFT_STAGE','IMAGE','IMAGE')
    RETURN_NAMES=('stage','palette','asphalt')
    FUNCTION='run'
    CATEGORY=CAT
    def run(self,backdrop,finish,contrast):
        sky=image(backdrop)
        sm=sky.resize((180,180)).quantize(colors=7)
        swatches=np.array(sm.getpalette()[:21]).reshape(7,3)
        swatches=swatches[np.argsort(swatches.mean(1))]
        cv=Image.new('RGB',(952,594),'#100e24')
        p=ImageDraw.Draw(cv)
        cv.paste(sky.resize((952,round(sky.height*952/sky.width))).crop((0,136,952,525)),(0,0))
        for i,c in enumerate(swatches):p.rounded_rectangle((i*132+17,423,i*132+140,566),19,fill=pil(c))
        dark=finish!='Sorbet'
        edge=color('#ff55af' if not dark else '#30fffa')
        tint=swatches[1]*.26+swatches[2]*.19+color('#381982' if not dark else '#39146e')*.55
        size=768
        if dark:tint+=color('#3c2872')*.28
        y,x=np.indices((size,size))
        d=abs(x-size/2)/(size/2)
        pix=tint[None,None,:]*(.61+.32*d[:,:,None]+.055*((x//64+y//64)%2)[:,:,None])
        pix+=np.exp(-(d-.84)**2/.002)[:,:,None]*edge*(.3 if dark else .12)
        pix+=np.random.default_rng(5).normal(0,1.4,(size,size,1))
        tex=Image.fromarray(np.uint8(np.clip(pix*contrast,0,255)))
        p=ImageDraw.Draw(tex)
        wall='#ffe384' if not dark else '#e954ff'
        for k in [0,1]:
            def band(a,b,y=0,h=768,fill='white'):
                if k:a,b=size-1-b,size-1-a
                p.rectangle((a,y,b,y+h-1),fill)
            band(0,69,fill='#240f50')
            band(5,22,fill=wall)
            band(24,58,fill=pil(edge))
            for z in range(0,768,192):band(24,58,z,96,fill='#fffdf3')
            band(60,65,fill='white')
            band(273,278,159,400,fill=pil(.48*swatches[-1]+.36*tint))
            band(84,86,fill=pil(.67*edge))
        return dict(sky=save(sky)[0],road=save(tex)[0],night=dark),tens(cv),tens(tex)

def pickup():
    t=np.arange(17200)/44100
    s=np.zeros_like(t)
    for i,f in enumerate([1047,1568,2093]):
        x=np.maximum(0,t-i*.05)
        s+=np.sin(x*2*np.pi*f)*np.exp(-21*x)*np.minimum(1,x*180)*.32
    return media.audio_to_mp3(s,44100,1)
class Drift:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'course':('DRIFT_LINE',),'kart':('DRIFT_KART',),'stage':('DRIFT_STAGE',),'seconds':('FLOAT',{'default':8.5,'min':6.,'max':24.,'step':.5}),
                'sensitivity':('FLOAT',{'default':1.,'min':.35,'max':2.,'step':.05}),'stars':('INT',{'default':14,'min':6,'max':24}),
                'mirror':('BOOLEAN',{'default':True}),'sound':('BOOLEAN',{'default':True})}}
    RETURN_TYPES=('EASYLENS',)
    RETURN_NAMES=('lens',)
    FUNCTION='run'
    CATEGORY=CAT
    @classmethod
    def IS_CHANGED(cls,**kwargs):return hashlib.sha1(Path(__file__).with_name('drift.js').read_bytes()).hexdigest()
    def run(self,course,kart,stage,seconds,sensitivity,stars,mirror,sound):
        blocks=[]
        mediaArgs={}
        for i,(id,data) in enumerate([('car',kart['tex']),('backdrop',stage['sky']),('lane',stage['road'])]):
            mediaArgs['assetName'+str(i)]=R.S(id)
            mediaArgs['assetTexture'+str(i)]=R.FILE([data],'texture')
        def add(k,n,**args): blocks.append(dict(key=k,name=n,inputs=args))
        add('dc','Core3D')
        add('df','FaceLandmarks')
        add('da','Texture Store',**mediaArgs)
        add('dl','Device Camera')
        add('dt','Touch Events',enableHint=R.B(False))
        if sound:add('ds','Sound',audioTrack=R.FILE([ENGINE.store(pickup(),'mp3')],'mp3'),volume=R.N(.65),loops=R.N(0))
        cfg=dict(x=course['x'],kart={k:v for k,v in kart.items() if k!='tex'},night=stage['night'],time=seconds,steer=sensitivity,num=stars,mirror=mirror,sound=sound)
        js=Path(__file__).with_name('drift.js').read_text().replace('__DATA__',json.dumps(cfg,separators=(',',':')))
        return (R.add_part(None,'Doodle Drift',blocks,code=[js]),)
NODE_CLASS_MAPPINGS={'EasyLensCourse':Course,'EasyLensKart':Kart,'EasyLensLivery':Paint,'EasyLensDrift':Drift}
NODE_DISPLAY_NAME_MAPPINGS={'EasyLensCourse':'Lens: Sketch to Track','EasyLensKart':'Lens: Kart Mesh','EasyLensLivery':'Lens: Road Paint','EasyLensDrift':'Lens: Doodle Drift'}
