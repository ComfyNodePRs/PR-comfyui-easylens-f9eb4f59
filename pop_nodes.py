"""Pop Pals. Inflate artwork, place a face and drive it in Snap Core3D."""
import io,json
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np,torch
from scipy.ndimage import map_coordinates
from .nodes import ENGINE
from .easylens import media,recipe as R
from .portal import chime as ping
from .pal_mesh import inflate,wire,pal_glb

def tensor(im):
    return torch.from_numpy(np.asarray(im).astype(np.float32)/255.)[None]

class Inflate:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'art':('IMAGE',),'mask':('MASK',),
               'puff':('FLOAT',{'default':.49,'min':.12,'max':.80,'step':.01}),
               'rings':('INT',{'default':13,'min':6,'max':20}),
               'segments':('INT',{'default':64,'min':24,'max':96,'step':4})}}
    RETURN_TYPES=('PAL_MESH','IMAGE','IMAGE','FILE_3D_GLB')
    RETURN_NAMES=('shell','height_map','wireframe','shell_glb')
    CATEGORY='Snapchat Lens/Pop Pals'
    FUNCTION='make'
    def make(self,art,mask,puff,rings,segments):
        im=Image.fromarray(media.to_numpy(art[0])[...,:3])
        m=media.mask_to_numpy(mask[0] if mask.ndim==3 else mask,im.size)
        c,texture,heat,z,p,tri,uv=inflate(im,m,puff,segments,rings)
        b=io.BytesIO()
        texture.save(b,format='PNG')
        data=(c,ENGINE.store(b.getvalue(),'png'),texture,z)
        return data,tensor(heat),tensor(wire(p,tri)),pal_glb(p,uv,tri,b.getvalue())

class FaceRig:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'shell':('PAL_MESH',),
                'eye_spacing':('FLOAT',{'default':.47,'min':.32,'max':.62,'step':.01}),
                'eye_size':('FLOAT',{'default':1.,'min':.60,'max':1.40,'step':.05}),
                'face_lift':('FLOAT',{'default':.0,'min':-.2,'max':.2,'step':.01}),
                'blush':('BOOLEAN',{'default':True})}}
    RETURN_TYPES=('POP_PAL','IMAGE','IMAGE')
    RETURN_NAMES=('pal','anchors','expressions')
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Pop Pals'
    def make(self,shell,eye_spacing,eye_size,face_lift,blush):
        cfg,tex,pic,z=shell
        c=cfg.copy()
        s=c['s']
        cx=c['cx']
        cy=c['cy']
        def point(x,y):
            px=cx+60*x*s
            py=cy-60*(y+face_lift)*s
            dep=float(map_coordinates(z,[[py],[px]],order=1)[0])
            return [round(v,4) for v in [(px-64)/60,(64-py)/60,dep]]
        c.update(eyes=[point(j*eye_spacing,.112) for j in (-1,1)],
            cheeks=[point(j*(eye_spacing+.11),-.162) for j in (-1,1)],
            brows=[point(j*eye_spacing,.407) for j in (-1,1)],
            mouth=point(0,-.164),big=eye_size,blush=blush)
        def xy(a):return ((.5+a[0]*60/129)*640,(.5-a[1]*60/129)*640)
        def sketch(mode):
            im=pic.copy()
            d=ImageDraw.Draw(im)
            unit=s*640*60/129
            dark='#231333'
            def spot(x,y,a,b,col):
                d.ellipse((x-unit*a,y-unit*b,x+unit*a,y+unit*b),col)
            if not mode:
                d.line([xy(k) for k in c['eyes']+[c['mouth'],c['eyes'][0]]],fill=dark,width=4)
                for i,p in enumerate(c['eyes']+c['brows']+[c['mouth']]+(c['cheeks'] if blush else [])):
                    x,y=xy(p)
                    spot(x,y,.096,.096,dark)
                    spot(x,y,.064,.064,['#59ffec','#ffe189','#faf9ef','#ee87cc'][i//2])
                return im
            for j,p in enumerate(c['eyes']):
                x,y=xy(p)
                a=.143*eye_size
                spot(x,y,a,a*1.19,dark)
                spot(x-.29*a*unit,y-.45*a*unit,.33*a,.33*a,'white')
                spot(x+.36*a*unit,y+.38*a*unit,.18*a,.18*a,'white')
                bx,by=xy(c['brows'][j])
                spot(bx,by-(mode==3)*unit*.085,.101,.029,dark)
                if blush:spot(*xy(c['cheeks'][j]),.16,.077,'#ff758e')
            x,y=xy(c['mouth'])
            if mode==1:d.arc((x-.13*unit,y-.09*unit,x+.13*unit,y+.055*unit),10,170,dark,9)
            else:
                a,b=(.225,.13) if mode==2 else (.139,.205)
                spot(x,y+unit*.045,a,b,dark)
                spot(x,y+unit*(.045+b*.46),a*.7,b*.38,'#ff839c')
            return im
        strip=Image.new('RGB',(3*640,640),'white')
        for j in range(3):strip.paste(sketch(j+1),(640*j,0))
        return (c,tex),tensor(sketch(0)),tensor(strip)

class FaceSignals:
    """Use the tracked eyelids and lips. Display optional live guides on the camera feed."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'tracking':(['Landmarks','Events only'],),
                'mouth_gain':('FLOAT',{'default':1.,'min':.4,'max':2.,'step':.05}),
                'sync_blinks':('BOOLEAN',{'default':True}),
                'show_guides':('BOOLEAN',{'default':False})}}
    RETURN_TYPES=('PAL_SIGNALS',)
    RETURN_NAMES=('signals',)
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Pop Pals'
    def make(self,tracking='Landmarks',mouth_gain=1.,sync_blinks=True,show_guides=False):
        return (dict(live=tracking=='Landmarks',gain=mouth_gain,blink=sync_blinks,debug=show_guides),)

class PopPals:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'pal_1':('POP_PAL',),'switch_on':(['Tap','Timer','Brows up'],),
                'size':('FLOAT',{'default':1.,'min':.5,'max':1.2,'step':.05}),
                'spring':('FLOAT',{'default':1.,'min':0.,'max':1.8,'step':.1}),
                'hearts':('BOOLEAN',{'default':True}),'chime':('BOOLEAN',{'default':True})},
                'optional':{'pal_2':('POP_PAL',),'pal_3':('POP_PAL',),'signals':('PAL_SIGNALS',),'lens':('EASYLENS',)}}
    RETURN_TYPES=('EASYLENS',)
    RETURN_NAMES=('lens',)
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Pop Pals'
    @classmethod
    def IS_CHANGED(cls,**kwargs):
        import hashlib
        return hashlib.sha256(Path(__file__).with_name('pop_rig.js').read_bytes()).hexdigest()
    def make(self,pal_1,switch_on,size,spring,hearts,chime,pal_2=None,pal_3=None,signals=None,lens=None):
        signals=signals or FaceSignals().make()[0]
        pals=[i for i in [pal_1,pal_2,pal_3] if i is not None]
        blocks=[]
        def add(key,name,**inputs):blocks.append(dict(key=key,name=name,inputs=inputs))
        add('theatre','Core3D')
        add('motion','FaceLandmarks')
        add('emotion','Face Events',enableHint=R.B(False))
        add('swap','Touch Events',enableHint=R.B(False))
        assets={}
        for i,pal in enumerate(pals):
            assets['assetName'+str(i)]=R.S('pal'+str(i))
            assets['assetTexture'+str(i)]=R.FILE([pal[1]],'texture')
        add('skin','Texture Store',**assets)
        if chime:add('cheer','Sound',audioTrack=R.FILE([ENGINE.store(ping(),'mp3')],'mp3'),volume=R.N(.6),loops=R.N(0))
        if signals['debug']:add('reader','Canvas API')
        config=dict(driver=signals,pals=[p[0] for p in pals],mode=switch_on,size=size,spring=spring,hearts=hearts,chime=chime)
        code=Path(__file__).with_name('pop_rig.js').read_text().replace('__DATA__',json.dumps(config,separators=(',',':')))
        return (R.add_part(lens,'Pop Pals',blocks,code=[code]),)

NODE_CLASS_MAPPINGS={'EasyLensFaceSignals':FaceSignals,'EasyLensInflate':Inflate,'EasyLensFaceRig':FaceRig,'EasyLensPopPals':PopPals}
NODE_DISPLAY_NAME_MAPPINGS={'EasyLensFaceSignals':'Lens: Face Signals','EasyLensInflate':'Lens: Inflate','EasyLensFaceRig':'Lens: Face Rig','EasyLensPopPals':'Lens: Pop Pals'}
