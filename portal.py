"""Portal Bites: image + matte + environment -> level -> face-controlled game."""
import io
import json
import re
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from .nodes import ENGINE, stills, crop_to
from .easylens import media, recipe as R

class PortalLevel:
    """Turn a generated image into a game piece. White pixels of the mask keep the subject."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'collectible':('IMAGE',),'mask':('MASK',),'world':('IMAGE',),
                 'level_name':('STRING',{'default':'Sugar Sky'}),'accent':('STRING',{'default':'#FF8AB4'})}}
    RETURN_TYPES=('PORTAL_LEVEL','IMAGE','MASK')
    RETURN_NAMES=('level','cutout','alpha')
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Arcade'
    def make(self,collectible,mask,world,level_name,accent):
        name=' '.join(level_name.upper().split())[:16] or 'PORTAL'
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',accent):
            raise ValueError('Enter a hex colour like #FF8AB4')
        rgba=Image.fromarray(media.to_numpy(collectible[0])[...,:3],'RGB')
        matte=media.mask_to_numpy(mask[0] if mask.ndim==3 else mask,rgba.size).copy()
        matte[matte<12]=0
        ys,xs=np.where(matte>96)
        if not len(xs):raise ValueError('No object detected. Connect the white subject mask.')
        rgba.putalpha(Image.fromarray(matte))
        rgba=rgba.crop((int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)))
        rgba.thumbnail((468,468),Image.Resampling.LANCZOS)
        sheet=Image.new('RGBA',(480,480))
        sheet.paste(rgba,((480-rgba.width)//2,(480-rgba.height)//2))
        b=io.BytesIO()
        sheet.save(b,format='PNG',optimize=True)
        icon=ENGINE.store(b.getvalue(),'png')
        sky=stills(crop_to(world[:1],9/16),max_side=1280)[0]
        data=dict(icon=icon,sky=sky,name=name,color=list(bytes.fromhex(accent[1:])))
        arr=torch.from_numpy(np.asarray(sheet).astype(np.float32)/255.).unsqueeze(0)
        return data,arr[:,:,:,:3],arr[:,:,:,3]

def chime():
    t=np.arange(int(44100*.56))/44100
    a=np.zeros_like(t)
    for i,f in enumerate([659.255,987.77,1318.51]):
        x=np.maximum(t-.065*i,0)
        a+=np.sin(2*np.pi*f*x)*np.exp(-x*14)*(1-np.exp(-x*380))
    return media.audio_to_mp3(a,44100,1)

class PortalGame:
    """Collect by opening your mouth or smiling. Hold to chain catches. Score +1 to travel to the next connected world."""
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'level_1':('PORTAL_LEVEL',),'level_2':('PORTAL_LEVEL',),
            'trigger':(['Mouth opens','Smile'],),'speed':('FLOAT',{'default':1.0,'min':.5,'max':1.6,'step':.05}),
            'first_level':('INT',{'default':1,'min':1,'max':4}),'score_sound':('BOOLEAN',{'default':True})},
            'optional':{'level_3':('PORTAL_LEVEL',),'level_4':('PORTAL_LEVEL',)}}
    RETURN_TYPES=('EASYLENS',)
    RETURN_NAMES=('lens',)
    FUNCTION='make'
    CATEGORY='Snapchat Lens/Arcade'
    def make(self,level_1,level_2,trigger,speed,first_level,score_sound,level_3=None,level_4=None):
        levels=[x for x in (level_1,level_2,level_3,level_4) if x is not None]
        if first_level>len(levels):raise ValueError('First level exceeds the number of connected worlds.')
        if level_4 and not level_3:raise ValueError('Connect level_3 before level_4.')
        blocks=[]
        def block(key,name,**inputs):
            blocks.append(dict(key=key,name=name,inputs=inputs))
        textures={}
        for i,x in enumerate(levels):
            block('portalbg','Background Image',imageTex=R.FILE([x['sky']],'texture'),useSegmentation=R.B(True))
            textures['assetName%d'%i]=R.S('bite%d'%i)
            textures['assetTexture%d'%i]=R.FILE([x['icon']],'texture')
        block('portalitems','Sprite Store',**textures)
        block('portalface','Face Events',enableHint=R.B(False))
        block('portalcanvas','Canvas API')
        if score_sound:
            block('portalding','Sound',audioTrack=R.FILE([ENGINE.store(chime(),'mp3')],'mp3'),volume=R.N(.72),loops=R.N(0))
        code=Path(__file__).with_name('portal.js').read_text(encoding='utf8')
        settings={'SPEED':float(speed),'START':int(first_level-1),'BITE':trigger=='Mouth opens','SOUND':bool(score_sound),
                  'LEVELS':[dict(name=x['name'],color=x['color']) for x in levels]}
        for key,value in settings.items():code=code.replace('__'+key+'__',json.dumps(value))
        return (R.add_part(None,'Portal Bites',blocks,code=[code]),)

NODE_CLASS_MAPPINGS={'EasyLensPortalLevel':PortalLevel,'EasyLensPortalGame':PortalGame}
NODE_DISPLAY_NAME_MAPPINGS={'EasyLensPortalLevel':'Lens: Portal Level','EasyLensPortalGame':'Lens: Portal Bites'}
