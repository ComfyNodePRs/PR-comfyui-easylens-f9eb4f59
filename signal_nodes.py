"""SIGNAL • turn circular artwork and a track into a reactive headset."""
from pathlib import Path
import io, json
from .driver_glb import driver_file
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import torch
from .nodes import ENGINE
from .easylens import media, recipe as R

def tensor(im):
    return torch.from_numpy(np.asarray(im).astype(np.float32)/255.)[None]
def mesh_preview(z):
    # Project exactly the same radial lattice that the Lens uses.
    nr,nc=z.shape
    size=1000
    canvas=Image.new('RGB',(size,size),(11,14,18))
    dr=ImageDraw.Draw(canvas)
    ang=np.arange(nc)*2*np.pi/nc
    r=np.arange(nr)[:,None]/(nr-1)
    x,y=r*np.cos(ang),r*np.sin(ang)
    X=.79*x+.61*z
    Y=.94*y-.20*x+.26*z
    Z=-.57*x-.33*y+.74*z
    p=np.stack([470+440*X,515-440*Y],2).round().astype(int)
    def pt(i,j):return tuple(map(int,p[i,j%nc]))
    quads=sorted(((Z[i,j],i,j) for i in range(nr-1) for j in range(nc)))
    for _,i,j in quads:
        a,b,c,d=pt(i,j),pt(i+1,j),pt(i+1,j+1),pt(i,j+1)
        v=float(np.clip(z[i+1,j]*2.5,0,1))
        edge=(255,round(85+157*v),round(15+200*v))
        dr.polygon([a,b,c,d],fill=(round(38+52*v),23,18),outline=edge,width=2)
        dr.line([b,d],fill=(146,66,36),width=1)
    return canvas.resize((704,704),Image.Resampling.LANCZOS)

class Radial:
    """A circular relief, not a reconstruction of the object's hidden side. Mask fits the disc. DA3 shapes the visible surface."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'art':('IMAGE',),'mask':('MASK',),'geometry':('DA3_GEOMETRY',),
               'relief':('FLOAT',{'default':.32,'min':.01,'max':.65,'step':.01}),
               'rings':('INT',{'default':16,'min':6,'max':28}),'segments':('INT',{'default':56,'min':24,'max':80,'step':4})}}
    RETURN_TYPES=('SIGNAL_MESH','IMAGE','IMAGE','FILE_3D_GLB')
    RETURN_NAMES=('mesh','wireframe','texture','driver_glb')
    CATEGORY='Snapchat Lens/Signal'
    FUNCTION='make'
    def make(self,art,mask,geometry,relief,rings,segments):
        image=Image.fromarray(media.to_numpy(art[0])[...,:3])
        m=media.mask_to_numpy(mask[0] if mask.ndim==3 else mask,image.size)
        ys,xs=np.where(m>128)
        if len(xs)<200:raise ValueError('Connect a white foreground mask of a circular object.')
        l,t,r,b=map(int,(xs.min(),ys.min(),xs.max()+1,ys.max()+1))
        w,h=r-l,b-t
        dep=geometry['depth'][0].detach().cpu().float().numpy()
        dep=np.asarray(Image.fromarray(dep).resize(image.size,Image.Resampling.BILINEAR))
        near,far=np.nanpercentile(dep[ys,xs],[1,96])
        depth=np.clip(np.nan_to_num((far-dep)/max(far-near,1e-7)),0,1)
        # Trace the mask to fit non-perfect circles without including white margins.
        rad=np.arange(rings+1)[:,None]/rings
        theta=np.arange(segments)*2*np.pi/segments
        def xy(rho):
            return (np.clip(np.rint(l+w*(.5+.5*rho*np.cos(theta))).astype(int),0,m.shape[1]-1),
                    np.clip(np.rint(t+h*(.5-.5*rho*np.sin(theta))).astype(int),0,m.shape[0]-1))
        test=np.linspace(0,1,320)[:,None]
        xx,yy=xy(test)
        radius=np.clip(np.where(m[yy,xx]>205,test,0).max(axis=0)-.012,.72,.985)
        xx,yy=xy(rad*radius)
        z=depth[yy,xx]
        z=np.clip((z-.7*z[-1:].mean())*relief+.055*(1-rad**4),0,.65)
        z[-1]=0
        z[0,:]=z[0].mean()
        q=np.round(z*255).astype('uint8')
        rim=np.floor(radius*255).astype('uint8')
        tex=image.crop((l,t,r,b)).resize((640,640),Image.Resampling.LANCZOS)
        f=io.BytesIO()
        tex.save(f,format='PNG')
        data=dict(texture=ENGINE.store(f.getvalue(),'png'),r=rings,n=segments,z=q.tobytes().hex(),rim=rim.tobytes().hex())
        return data,tensor(mesh_preview(q/255.)),tensor(tex),driver_file(q,rim,f.getvalue())

class Spectrum:
    """Log-frequency FFT bands, relative loudness and decay envelopes. Bakes the result and the same audio into the Lens."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'audio':('AUDIO',),'sensitivity':('FLOAT',{'default':1.0,'min':.3,'max':2.,'step':.05}),
                            'release':('FLOAT',{'default':.12,'min':.02,'max':.6,'step':.01})}}
    RETURN_TYPES=('SIGNAL_TRACK','IMAGE','IMAGE')
    RETURN_NAMES=('track','spectrum','waveform')
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Signal'
    def make(self,audio,sensitivity,release):
        sr=int(audio['sample_rate'])
        y=audio['waveform'][0].detach().cpu().float().numpy()
        y=y.mean(0) if y.ndim==2 else y
        y=y[:sr*24]
        if len(y)<sr or abs(y).max()<.0001:raise ValueError('Use at least a second of audible music.')
        y=y/max(abs(y).max(),.001)*.93
        y[:int(sr*.009)]*=np.linspace(0,1,int(sr*.009))
        y[-int(sr*.035):]*=np.linspace(1,0,int(sr*.035))
        fps,bands,N=20,24,4096
        n=int(np.ceil(len(y)*fps/sr))
        start=(np.arange(n)*sr/fps).astype(int)
        windows=np.pad(y,N//2)[start[:,None]+np.arange(N)]
        fft=abs(np.fft.rfft(windows*np.hanning(N),axis=1))
        hz=np.fft.rfftfreq(N,1/sr)
        edge=np.geomspace(34,min(14000,.48*sr),bands+1)
        energy=np.stack([np.sqrt(np.sum(fft[:,(hz>=lo)&(hz<hi)]**2,axis=1)) for lo,hi in zip(edge,edge[1:])],axis=1)
        ref=np.maximum(np.percentile(energy,97,axis=0),1e-6)
        z=np.clip((20*np.log10(energy/ref+1e-6)+26)/26*sensitivity,0,1)**1.65
        for i in range(1,len(z)):z[i]=np.maximum(z[i],z[i-1]*np.exp(-1/(release*fps)))
        pack=np.round(z*15).astype(int)
        chars=''.join('0123456789abcdef'[v] for v in pack.ravel())
        fn=ENGINE.store(media.audio_to_mp3(y,sr,len(y)/sr),'mp3')
        data=dict(audio=fn,values=chars,fps=fps,frames=n,bands=bands,duration=len(y)/sr)
        # The last row is bass. Both images use the same left-to-right time scale.
        x=np.arange(1000)*n//1000
        mat=pack[x,::-1].T/15.
        rgb=np.stack([np.interp(mat,[0,.22,.65,1],col) for col in [[12,112,255,255],[15,36,97,245],[21,39,20,186]]],-1)
        heat=np.repeat(rgb,18,0)
        heat[::18]=[8,12,17]
        chunks=np.array_split(y,1000)
        amp=[np.max(np.abs(a)) for a in chunks]
        wave=Image.new('RGB',(1000,362),(12,15,21))
        pen=ImageDraw.Draw(wave)
        for i,a in enumerate(amp):
            v=int(a*180)
            pen.line((i,181-v,i,181+v),fill=(255,round(90+130*a),round(32+120*a)))
        return data,tensor(heat.astype('uint8')),tensor(wave)

class HeadFit:
    """Set a shared fit for the left and right cups. In the default mode the head shell writes depth only."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{
            'occlusion':(['Depth only','Inspect mesh','Off'],{'tooltip':'Inspect mesh shows the tracked occluder. Return to Depth only for normal use.'}),
            'ear_height_cm':('FLOAT',{'default':7.5,'min':5.8,'max':10.0,'step':.1,'tooltip':'Height above the chin anchor.'}),
            'ear_depth_cm':('FLOAT',{'default':-.6,'min':-3.,'max':2.,'step':.1,'tooltip':'Forward is positive Z. Lower this to move both cups toward the back.'}),
            'cup_yaw_deg':('FLOAT',{'default':88.,'min':70.,'max':100.,'step':1.,'tooltip':'Mirrored yaw. 90 degrees faces straight out from the ear.'}),
            'width_scale':('FLOAT',{'default':1.,'min':.90,'max':1.12,'step':.01,'tooltip':'Scales the tracked shell, ear spacing and visor together.'}),
            'crown_cm':('FLOAT',{'default':23.,'min':21.8,'max':25.8,'step':.1,'tooltip':'Band centreline height above the chin. Raise for taller hair.'})}}
    RETURN_TYPES=('SIGNAL_FIT',)
    RETURN_NAMES=('fit',)
    CATEGORY='Snapchat Lens/Signal'
    FUNCTION='settings'
    def settings(self,occlusion='Depth only',ear_height_cm=7.5,ear_depth_cm=-.6,cup_yaw_deg=88.,width_scale=1.,crown_cm=23.):
        return (dict(mode=occlusion,y=ear_height_cm,z=ear_depth_cm,yaw=cup_yaw_deg,w=width_scale,top=crown_cm),)

class Signal:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'driver':('SIGNAL_MESH',),'music':('SIGNAL_TRACK',),
                            'finish':(['Solar','Ice','Ultraviolet'],),'cup_size':('FLOAT',{'default':1.,'min':.65,'max':1.35,'step':.05}),
                            'visor':(['Deploy','Always down','Tap'],),'volume':('FLOAT',{'default':.8,'min':0,'max':1,'step':.05})},
                'optional':{'lens':('EASYLENS',),'fit':('SIGNAL_FIT',)}}
    RETURN_TYPES=('EASYLENS',)
    RETURN_NAMES=('lens',)
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Signal'
    def make(self,driver,music,finish,cup_size,visor,volume,lens=None,fit=None):
        blocks=[]
        def add(key,name,**inputs):blocks.append(dict(key=key,name=name,inputs=inputs))
        add('stage','Core3D')
        add('pose','FaceLandmarks')
        add('decal','Texture Store',assetName0=R.S('driver'),assetTexture0=R.FILE([driver['texture']],'texture'))
        add('mix','Sound',audioTrack=R.FILE([music['audio']],'mp3'),loops=R.N(-1),volume=R.N(volume))
        add('switch','Touch Events',enableHint=R.B(False))
        config=dict(driver={k:v for k,v in driver.items() if k!='texture'},music={k:v for k,v in music.items() if k!='audio'},
                    finish=finish,size=cup_size,visor=visor,fit=fit or HeadFit().settings()[0])
        code=Path(__file__).with_name('signal_rig.js').read_text().replace('__DATA__',json.dumps(config,separators=(',',':')))
        return (R.add_part(lens,'SIGNAL',blocks,code=[code]),)

NODE_CLASS_MAPPINGS={'EasyLensHeadFit':HeadFit,'EasyLensRadialMesh':Radial,'EasyLensSpectrum':Spectrum,'EasyLensSignal':Signal}
NODE_DISPLAY_NAME_MAPPINGS={'EasyLensHeadFit':'Lens: Head Fit','EasyLensRadialMesh':'Lens: Radial Mesh','EasyLensSpectrum':'Lens: Spectrum Bake','EasyLensSignal':'Lens: SIGNAL Headset'}
