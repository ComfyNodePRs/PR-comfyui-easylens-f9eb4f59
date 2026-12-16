// Doodle Drift. World units are hundredths of the visible height at z=0.
(function(){
var cfg=__DATA__,C,cam,scene,track,car,live,hud,sky,ink,mint,pink,gold,amber,white,road,rim,starGeo,slot,face,driver,needle,number,finish,banner;
var pi=Math.PI,sin=Math.sin,cos=Math.cos,abs=Math.abs,min=Math.min,max=Math.max,pow=Math.pow;
var tip;var age=0,start=0,done=-100,ready=false,W,R,L=1680,dist=118,slope=.137,eyel,eyer,roll=0,steer=0,score=0,candidates=[],bursts=[],turbo=[],playing=false,stamp=-1,miles=0,boost=-10,jets=[],quick,shadow;
function V(a,b,c){return new vec3(a,b,c);}
function cap(a,b,c){return max(b,min(a,c));}
function mat(r,g,b){var m=new C.UnlitMaterial();m.doubleSided=true;m.color=new vec4(r,g,b,1);return m;}
function paint(t){var m=mat(1,1,1);m.texture=t;return m;}
function asset(k){return paint(script.da_1.getTextureByName(k));}
function group(p,x,y,z){var o=new C.Object3D();p.add(o);o.position=V(x,y,z);return o;}
function mesh(p,g,m,x,y,z){var o=new C.Mesh(g,m);p.add(o);o.position=V(x,y,z);return o;}
function geo(p,i,u){var g=new C.BufferGeometry().setPositions(p).setIndices(i);if(u)g.setUVs(u);return g.build();}
function quad(w,h){var a=w/2,b=h/2;return geo([-a,-b,0,a,-b,0,a,b,0,-a,b,0],[0,1,2,2,3,0],[0,0,1,0,1,1,0,1]);}
function disk(w,h,r,uv){
 var p=[0,0,0],b=[],t=[],j;
 for(j=0;j<4;j++)for(var k=0;k<=7;k++){
  var f=(j+k/7)*pi*.5;p.push((j===0||j===3?1:-1)*(w*.5-r)+cos(f)*r,(j<2?1:-1)*(h*.5-r)+sin(f)*r,0);
 }
 for(j=0;j<33;j++){if(j>0)b.push(0,j,j%32+1);if(uv)t.push(uv[0]+p[j*3]*uv[2]/w,1-uv[1]+p[j*3+1]*uv[3]/h);}
 return geo(p,b,uv?t:null);
}
function pill(p,x,y,z,w,h,r,m){return mesh(p,disk(w,h,r),m,x,y,z);}
function oval(p,x,y,z,w,h,m){var o=pill(p,x,y,z,2,2,1,m);o.scale=V(w*.5,h*.5,1);return o;}
function type(s,h){return new C.TextGeometry(s,{size:h,depth:.08,font:'bold',align:'center'});}
function star(){
 var p=[0,0,.04],k=[];
 for(var i=0;i<10;i++){var a=pi*.5+pi*i/5,r=i%2?.53:1;p.push(r*cos(a),r*sin(a),0);k.push(0,i+1,(i+1)%10+1);}
 return geo(p,k);
}
var abc='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_';
function read(s,i){return abc.indexOf(s.charAt(i))*64+abc.indexOf(s.charAt(i+1));}
function body(){
 var d=cfg.kart,p=[],k=[],u=[];
 for(var i=0;i<d.v.length;i+=6){
  var x=read(d.v,i)/1023,y=read(d.v,i+2)/1023;
  p.push(x-.5,(.5-y)*d.ratio,read(d.v,i+4)/4095);u.push(x,1-y);
 }
 for(i=0;i<d.t.length;i+=2)k.push(read(d.t,i));
 return geo(p,k,u);
}
function sample(t){var f=cap(t,0,.999999)*192,q=Math.floor(f);return cfg.x[q]+(cfg.x[q+1]-cfg.x[q])*(f-q);}
function X(t){return sample(t)*W*.93;}
function hill(t){return 4.5*sin(t*18.85)+2.4*sin(t*36.9);}
function Y(t){return slope*(t*L+dist)-50+hill(t);}
function camber(t){return cap((sample(t+.045)+sample(t-.045)-2*sample(t))*-5,-2.8,2.8);}
function deck(){
 var p=[],u=[],ind=[],pos=[],uv=[],faces=[],q,t,x,y,z,j;
 // Every painted panel uses six subdivisions so the corners stay smooth.
 for(var i=-3;i<39;i++)for(j=0;j<=6;j++){
  t=(i+j/6)/36;x=X(t);y=Y(t);z=-t*L;var dy=camber(t),w=W*.505;q=p.length/3;
  p.push(x-w,y-dy,z,x+w,y+dy,z);u.push(0,j/6,1,j/6);
  if(j<6)ind.push(q,q+1,q+2,q+2,q+1,q+3);
  for(var s=-1;s<2;s+=2){
   var a=x+s*w,h=y+dy*s;var f=pos.length/3;
   pos.push(a,h,z,a,h-3.8,z);if(j<6)faces.push(f,f+1,f+4,f+1,f+5,f+4);
  }
 }
 mesh(track,geo(p,ind,u),asset('lane'),0,0,0);
 mesh(track,geo(pos,faces),ink,0,0,0);
 var b=new C.BoxGeometry(W*.018,3.9,.95),c=new C.BoxGeometry(W*.028,1.28,1.21);
 for(i=0;i<32;i++){
  t=(i+.5)/32;var side=i%2?1:-1;
  x=X(t)+side*.49*W;y=Y(t)+camber(t)*side;z=-t*L;
  mesh(track,b,ink,x,y+1.8,z);mesh(track,c,i%2?pink:mint,x,y+3.4,z);
 }
 var arch=group(track,X(1),Y(1),-L);
 mesh(arch,new C.BoxGeometry(W*1.06,5,2),ink,0,28,0);
 for(s=-1;s<=1;s+=2)mesh(arch,new C.BoxGeometry(1.75,28,1.8),mint,W*.49*s,14,0);
 for(i=0;i<22;i++)mesh(arch,quad(W*1.06/22,2.5),white,((i+.5)/22-.5)*W*1.06,28+(i%2?1:-1)*1.25,1.1);
}
function lineStar(o,r,m,x,y,z){var a=mesh(o,starGeo,m,x,y,z);a.scale=V(r,r,r);return a;}
function place(){
 var lanes=[0,0,-.68,-.68,0,.68,.68,0,0,-.68,0,.68,.68,0,0,.68,0,-.68];
 for(var i=0;i<cfg.num;i++){
  var t=(i+.96)/(cfg.num+.66),lane=lanes[i%lanes.length];
  var root=group(track,X(t)+lane*W*.289,Y(t)+5.26+lane*camber(t)*.6,-L*t);
  lineStar(root,4.20,amber,0,-.32,-.19);lineStar(root,3.92,gold,0,0,.12);lineStar(root,2.41,white,0,.08,.3);
  candidates.push({o:root,lane:lane,t:t,used:false});
 }
 for(var j=0;j<21;j++){
  var sp=mesh(scene,starGeo,[white,gold,pink,mint][j%4],0,0,0);sp.enabled=false;
  bursts.push({o:sp,t:-100});
 }
}
function hudInit(){
 hud=group(scene,0,0,64);hud.scale=V(.36,.36,.36);
 var w=W*.535,h=14.15;
 if(cfg.mirror){
  pill(hud,0,37.1,0,w+1.5,h+1.5,3.6,ink);
  pill(hud,0,37.1,.18,w+.57,h+.57,3.12,mint);
  var f=.72,x=.5,y=.32;
  if(eyel&&eyer){f=cap(abs(eyel.x-eyer.x)*4.96,.405,.97);x=cap((eyel.x+eyer.x)*.5,f/2,1-f/2);y=cap((eyel.y+eyer.y)*.5+.013,.16,.76);}
  face=mesh(hud,disk(w,h,2.89,[x,y,f,f*h*R/w]),paint(live),0,37.1,.4);
 }
 var mx=W*.384;slot=group(hud,-mx,37.1,0);
 pill(slot,0,0,0,W*.183,12.4,3.25,ink);
 lineStar(slot,2.43,gold,0,2.96,.21);number=mesh(slot,type('0',3.48),white,0,-2.08,.18);
 pill(hud,mx,37.1,0,W*.182,15.1,3.06,ink);
 var path=[];
 for(var j=0;j<=40;j++){var t=j/40;path.push(V(mx+sample(t)*W*.077,31.25+t*11.7,.25));}
 mesh(hud,new C.TubeGeometry(path,.239,64,6,false,true),white,0,0,0);
 needle=oval(hud,mx,31.25,.65,1.73,1.73,pink);
 var d=W*.66;
 pill(hud,0,26.9,0,d+1.25,1.78,.89,ink);
 finish=mesh(hud,quad(d,1.06),gold,0,26.9,.15);
 banner=group(hud,0,8,3);
 pill(banner,0,0,0,W*.82,13,4,ink);
 mesh(banner,type('FINISH!',W*.078),mint,0,.1,.35);banner.enabled=false;
 quick=group(hud,0,20.23,2);
 pill(quick,0,0,0,W*.419,7.66,3.82,ink);
 mesh(quick,type('BOOST',W*.055),gold,0,.12,.48);quick.enabled=false;
}
function init(){
 R=cam.aspect;W=100*R;
 ink=mat(.021,.012,.063);gold=mat(1,.67,.006);mint=mat(.076,1,.84);pink=mat(1,.072,.48);white=mat(1,.98,.868);amber=mat(1,.21,.008);starGeo=star();
 var width=max(W*1.35,108);sky=mesh(scene,quad(width*22,width*24),asset('backdrop'),0,cfg.night?-125:79,-2100);
 track=group(scene,0,0,0);deck();place();
 car=group(scene,0,-22,-17);
 var size=W*.338;
 shadow=oval(car,0,-.447*size*cfg.kart.ratio,-.85,size*1.064,size*.159,ink);
 for(var j=-1;j<2;j+=2){
  var plume=group(car,j*size*(cfg.night?.224:.257),size*(cfg.night?-.126:-.23),size*.168);
  var flame=geo([-.77,0,0,-.52,-2.6,1,0,-5.2,2,.52,-2.6,1,.77,0,0],[0,1,2,0,2,3,0,3,4]);
  mesh(plume,flame,cfg.night?mint:amber,0,0,0);
  var core=mesh(plume,flame,cfg.night?white:gold,0,0,.22);
  core.scale=V(.58,.76,1);jets.push(plume);
 }
 driver=mesh(car,body(),asset('car'),0,0,0);driver.scale=V(size,size,size);
 for(var i=0;i<15;i++){
  var o=mesh(scene,quad(.22+(i%3)*.12,1),i%2?mint:white,0,0,0);turbo.push(o);
 }
 hudInit();
 tip=group(hud,0,19.6,2);
 pill(tip,0,0,0,W*.65,7.05,3.48,ink);
 mesh(tip,type('TILT TO STEER',W*.033),white,0,.1,.33);
 ready=true;reset();
}
function reset(){
 start=age;score=0;miles=0;boost=-10;playing=true;done=-100;banner.enabled=false;number.geometry=type('0',3.48);
 for(var j=0;j<candidates.length;j++){candidates[j].used=false;candidates[j].o.enabled=true;}
}
function winStar(x,y){
 score++;stamp=age;if(score%2===0)boost=age;number.geometry=type(''+score,3.48);
 if(cfg.sound)script.ds_1.play();
 for(var i=0;i<11;i++){
  var s=bursts[(i+score*11)%bursts.length];s.x=x;s.y=y;s.t=age;s.a=2*pi*i/11+age;
 }
}
function play(dt){
 var rush=cap(min((age-boost)*7,(1.02+boost-age)*4),0,1);
 miles+=dt*(1+rush*.53);
 var t=cap(miles/cfg.time,0,1),x=X(t);
 var hint=cap((1.28-miles)*5,0,1);
 tip.enabled=hint>.001;if(tip.enabled)tip.scale=V(hint,hint,1);
 quick.enabled=rush>.01&&playing;
 quick.scale=V(rush,rush,1);
 for(var j=0;j<2;j++){
  jets[j].enabled=quick.enabled;
  jets[j].scale=V(rush*(1.22+.12*sin(age*47)),rush*(1.1+.35*sin(age*38+j)+.21*sin(age*87)),1.0);
 }
 if(eyel&&eyer){var slope=(eyel.y-eyer.y)/(eyel.x-eyer.x+.00001);roll=cap(slope*2.6*cfg.steer,-1,1);}
 steer+=(roll-steer)*(1-Math.exp(-dt*10));
 var Y0=hill(t);
 track.position=V(-x,-t*L*.137-Y0,100-dist+L*t);
 sky.x=-x*1.86;
 var cx=steer*W*.289,cy=Y(0)+W*.338*cfg.kart.ratio*.48+camber(t)*steer*.56;
 car.position=V(cx,cy+.28*sin(age*28),-17);car.rotation=V(-4,-steer*15,-steer*4+camber(t)*1.34);
 for(var i=0;i<candidates.length;i++){
  var p=candidates[i],delta=(p.t-t)*L;p.o.enabled=!p.used&&delta>-38&&delta<740;
  if(!p.o.enabled)continue;
  p.o.rotation=V(0,26*sin(age*4+i),18*cos(age*3.4+i));
  if(delta<11&&delta>-20&&abs(p.lane-steer)<.585){
   p.used=true;p.o.enabled=false;winStar(cx,cy+5.5);
  }
 }
 for(i=0;i<bursts.length;i++){
  var b=bursts[i],q=(age-b.t)/.5;b.o.enabled=q<1;
  if(q<1){var r=2+13*q,k=(1-q)*1.47;b.o.position=V(b.x*.91+cos(b.a)*r,b.y*.92+sin(b.a)*r+3*q,4);
   b.o.rotation=V(0,0,q*247);b.o.scale=V(k,k,k);}
 }
 for(i=0;i<turbo.length;i++){
  var m=turbo[i],u=(miles*1.94+i*.387)%1,lr=i%2?1:-1;
  m.position=V(lr*W*(.321+u*.245),-3-48*u,2);m.scale=V(1,.07+(7+9*rush)*u,1);m.rotation=V(0,0,lr*17);m.enabled=playing&&u>.13;
 }
 needle.position=V(W*.384+sample(t)*W*.077,31.25+t*11.7,.64);
 finish.scale=V(max(.002,t),1,1);finish.x=W*.33*(t-1);
 var k2=1+.18*max(0,1-(age-stamp)*4);slot.scale=V(k2,k2,1);
 if(t>=1&&playing){done=age;playing=false;banner.enabled=true;}
 if(!playing&&age-done>1.85)reset();
}
script.createEvent('OnStartEvent').bind(function(){
 C=script.dc_1;scene=new C.Scene();cam=new C.PerspectiveCamera(53.130102,1,3400);cam.z=100;scene.add(cam);
 script.df_1.onLeftEyePosition2DUpdated.add(function(p){eyel=p;});
 script.df_1.onRightEyePosition2DUpdated.add(function(p){eyer=p;});
 script.dt_1.onTap.add(function(){if(ready&&!playing)reset();});
});
script.createEvent('UpdateEvent').bind(function(){
 var dt=min(.09,getDeltaTime());age+=dt;
 if(age<.145||!scene)return;
 if(!ready){live=script.dl_1.getLiveTexture();if(!live)return;init();}
 play(dt);
});
})();
