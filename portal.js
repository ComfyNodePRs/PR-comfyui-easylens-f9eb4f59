// Portal Bites. The controller runs in the Lens. All distances are screen relative.
(function () {
var levels=__LEVELS__, speed=__SPEED__, start=__START__, bite=__BITE__, sounds=__SOUND__;
var c,W,H,t=0,level=start,score=0,opened=false,lastOpen=-9,age=0,last=-9;
var mx=.5,my=.5,hitX=.5,hitY=.5,tracking=false,bg=[],icons=[],pull=-1,sx,sy;
var pi=Math.PI, sin=Math.sin, cos=Math.cos;
function clamp(a,b,d){return Math.min(d,Math.max(b,a));}
function sat(x){return clamp(x,0,1);}
function smooth(x){x=sat(x);return x*x*(3-2*x);}
function world(k){for(var i=0;i<bg.length;i++)bg[i].enabled=(i===k);}
function color(col,a){c.fill(col[0],col[1],col[2],a===undefined?255:a);}
function box(x,y,w,h,r,col){color(col);c.rect(x*W,y*H,w*W,h*W,r*W);}
var ink=[18,14,38],white=[255,255,248];
function label(txt,x,y,size,col,width){
 c.noStroke();color(col);c.textAlign('center','middle');c.textSize(W*size);
 var w=c.measureText(txt);
 if(w>W*width)c.textSize(W*size*(W*width/w));
 c.text(txt,x*W,y*H);
}
function star(x,y,r,col){
 color(col);c.noStroke();
 c.push();c.translate(x,y);
 for(var i=0;i<4;i++){c.triangle(-r*.25,0,r*.25,0,0,-r);c.rotate(90);}
 c.pop();
}
function drawHud(){
 var col=levels[level].color;
 var z=.105,h=.096;
 box(.067,z,.566,h,.048,ink);
 box(.075,z+.008*W/H,.080,.08,.04,col);
 label(String(level+1),.115,z+.047*W/H,.051,ink,.069);
 label(levels[level].name,.388,z+.047*W/H,.046,white,.415);
 box(.661,z,.272,h,.048,ink);
 star(.718*W,z*H+.048*W,.031*W,col);
 label(('00'+score).slice(-3),.828,z+.047*W/H,.056,white,.162);
 var text=(t-last<.73)?(score%levels.length===0?'FULL COMBO!':'+1   PORTAL!'):(score===0?(bite?'OPEN WIDE!':'SMILE!'):'');
 if(text){
  var w=.50,ry=.78;
  box(.5-w/2-.009,ry,w+.018,.114,.055,ink);
  box(.5-w/2,ry+.009*W/H,w,.096,.048,col);
  label(text,.5,ry+.057*W/H,.052,ink,w-.04);
 }
}
script.createEvent("OnStartEvent").bind(function(){
 var face=script.portalface_1;
 for(var i=0;i<levels.length;i++){
  bg.push(script['portalbg_'+(i+1)]);
  icons.push(script.portalitems_1.getTexture('bite'+i));
 }
 world(level);
 c=script.portalcanvas_1.createOnScreenCanvas();W=c.getWidth();H=c.getHeight();
 c.imageMode('center');
 function down(){opened=true;lastOpen=t;}
 function up(){opened=false;}
 if(bite){face.onMouthOpened.add(down);face.onMouthClosed.add(up);}
 else{face.onSmileStarted.add(down);face.onSmileFinished.add(up);}
 face.onFaceLost.add(function(){tracking=false;up();lastOpen=-9;pull=-1;});
});
script.createEvent("UpdateEvent").bind(function(){
 if(!c)return;
 var dt=Math.min(.08,getDeltaTime()); t+=dt;age+=dt*speed;
 var mouth=script.portalface_1.getMouthPosition2D();
 if(mouth && mouth.x>0 && mouth.x<1 && mouth.y>0 && mouth.y<1){
  mx=mouth.x;my=mouth.y;tracking=true;
 }
 c.resetMatrix();c.background(80,60,80,0);c.noStroke();
 var col=levels[level].color, r=W/H;
 // The next piece floats up into position. Face input alone starts the catch.
 var dir=(score%2===0?1:-1),a=age*3.85;
 var x=clamp(mx+dir*(.222+.058*sin(a)),.155,.845);
 var y=clamp(my+.164*r+.04*r*cos(a),.32,.70)+.40*(1-smooth(age/.48));
 var size=.345*(.94+.06*cos(a))*smooth(age/.32);
 if(tracking && (opened || t-lastOpen<.4) && age>.83 && pull<0){pull=t;sx=x;sy=y;}
 if(pull>=0){
  var p=sat((t-pull)/.42),q=smooth(p);
  x=sx+(mx-sx)*q;y=sy+(my-sy)*q-.095*r*sin(pi*p);size*=1+.2*sin(pi*p)-.94*p*p;
  if(p>=1){
   score+=1;last=t;hitX=mx;hitY=my;age=0;pull=-1;
   level=(level+1)%levels.length;world(level);size=0;
   if(sounds)script.portalding_1.play();
  }
 }
 if(size>.003){
  c.push();c.translate(W*x,H*y);c.rotate(dir*(11*sin(a)-5));
  c.fill(255,255,255,255);c.image(icons[level],0,0,size*W,size*W);c.pop();
  for(var k=0;k<4;k++){
   var theta=k*1.57+a*.45;
   star(W*(x+.52*size*cos(theta)),H*y+W*.52*size*sin(theta),W*.024*(1+.35*sin(a*3+k)),k%2?col:white);
  }
 }
 var b=(t-last)/.7;
 if(b<1){
  var radius=(1-(1-b)*(1-b))*.67*W;
  c.noFill();c.strokeWeight((1-b)*.022*W+1);c.stroke(255,255,255,230*(1-b));c.circle(hitX*W,hitY*H,2*radius);c.noStroke();
  for(var j=0;j<20;j++){
   var f=j*2*pi/20+.24*b,rr=radius*(.52+(j%4)*.185);
   var xx=hitX*W+rr*cos(f),yy=hitY*H+rr*sin(f)+.20*W*b*b;
   star(xx,yy,W*(.022+(j%3)*.013)*(1-b),j%2===0?col:white);
  }
 }
 drawHud();
});
})();
