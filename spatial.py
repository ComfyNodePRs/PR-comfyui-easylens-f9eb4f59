"""Editable simulator coordinates become a stroke for the existing Course node."""
import numpy as np
from PIL import Image,ImageDraw
from .frame_nodes import tens
class Spatial:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{s:('FLOAT',{'min':-.85,'max':.85,'default':v,'step':.01}) for s,v in zip(['entry','apex','exit'],[-.57,.68,-.46])}}
    RETURN_TYPES=('IMAGE',)
    RETURN_NAMES=('sketch',)
    FUNCTION='draw'
    CATEGORY='Snapchat Lens/Doodle Drift'
    def draw(self,entry,apex,exit):
        B=np.array([0,0,entry,apex,exit,0,0])
        u=np.linspace(0,1,1012)
        f=4*(u+.047*np.sin(2*np.pi*u))
        i=np.minimum(3,f.astype(int))
        t=f-i
        a,b,c,d=(B[i+k] for k in range(4))
        p=.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)
        canvas=Image.new('RGB',(720,1116),'white')
        draw=ImageDraw.Draw(canvas)
        for j,x in enumerate(np.rint(p*360+360).astype(int)):
            draw.line((x-11,1064-j,x+11,1064-j),fill='#130f24')
        return (tens(canvas),)
