// Pop Pals. The two sides share the rim and the same artwork.
(function(){
var cfg=__DATA__,C,scene,cam,dock,puppet,body,geo;
var happyEyes=[],beam,interior,pals=[],eyes=[],brows=[],blush=[],hands=[],feet=[],fx=[];
var dark,rose,ivory,lip,grin,tongue,mouth,smile;
var pi=Math.PI,sn=Math.sin,cs=Math.cos,abs=Math.abs;
var age=0,ready=false,frame=0,idx=0,switched=0,spark=-8;
var target=null,pose=null,joy=0,open=0,brow=0,happy=0,gap=0,arch=0;
var swing=0,vel=0,follow=0,drift=0,spd=0,blinkAt=1.7,blinkT=-1,seen=-1;
var drv=cfg.driver,guide,points,aperture=0,stretchM=0,lids=[1,1],lastFace=-8;
function norm(a){return Math.max(0,Math.min(1,a));}
function lengths(i,j,aspect){
 var u=points[i],v=points[j],a=u.x-v.x,b=(u.y-v.y)/aspect;
 return Math.sqrt(a*a+b*b);
}
function readPoints(p){
 if(!p||p.length<68)return;
 points=p;lastFace=age;
 var ar=cam.aspect||.5625,w=Math.max(.001,lengths(36,45,ar));
 var h=(lengths(61,67,ar)+lengths(62,66,ar)+lengths(63,65,ar))/3;
 aperture=norm((h/w-.012)*3.5*drv.gain);
 stretchM=norm((lengths(48,54,ar)/w-.582)*3.34);
 for(var i=0;i<2;i++){
  var a=36+i*6;
  var ratio=(lengths(a+1,a+5,ar)+lengths(a+2,a+4,ar))*.5/Math.max(.001,lengths(a,a+3,ar));
  lids[i]=.075+.925*norm((ratio-.053)*6.37);
 }
}
function guides(){
 if(!guide)return;
 var c=guide,W=c.getWidth(),H=c.getHeight();
 c.resetMatrix();c.background(0,0,0,0);c.noStroke();
 if(!points||age-lastFace>.3)return;
 var mint=[83,255,236],pink=[255,130,184],lemon=[255,222,119];
 function ink(a){c.fill(a[0],a[1],a[2],255);}
 function path(start,end,col,loop){
  var j;
  c.stroke(col[0],col[1],col[2],235);c.strokeWeight(W*.0028);
  for(j=start;j<=end;j++){
   var p=points[j],q=points[j===end?start:j+1];
   if(loop||j<end)c.line(W*p.x,H*p.y,W*q.x,H*q.y);
  }
  c.noStroke();
  var r=W*.005;
  for(j=start;j<=end;j++){
   var v=points[j];
   c.fill(16,12,32,255);c.rect(W*v.x-r*1.54,H*v.y-r*1.54,r*3.08,r*3.08,r*1.54);
   ink(col);c.rect(W*v.x-r,H*v.y-r,r*2,r*2,r);
  }
 }
 path(17,21,lemon,false);path(22,26,lemon,false);
 path(36,41,mint,true);path(42,47,mint,true);
 path(48,59,pink,true);path(60,67,pink,true);
 var labels=['BROWS','EYES','JAW'],palette=[lemon,mint,pink],levels=[.46+.52*arch,(lids[0]+lids[1])*.5,aperture];
 c.textAlign('center','middle');c.textSize(W*.033);
 for(var k=0;k<3;k++){
  var x=(.10+.279*k)*W,y=.087*H;
  c.fill(16,14,36,238);c.rect(x,y,.244*W,.103*W,.032*W);
  ink(palette[k]);c.text(labels[k],x+.122*W,y+.039*W);
  c.fill(75,67,102,255);c.rect(x+.038*W,y+.068*W,.168*W,.011*W,.005*W);
  ink(palette[k]);c.rect(x+.038*W,y+.068*W,.168*W*Math.max(.04,levels[k]),.011*W,.005*W);
 }
}

function V(x,y,z){return new vec3(x,y,z);}
function node(p,x,y,z){
 var o=new C.Object3D();p.add(o);o.position=V(x,y,z);return o;
}
function mat(r,g,b,lit){
 var m=lit?new C.PBRMaterial():new C.UnlitMaterial();
 m.color=new vec4(r,g,b,1);
 if(lit){m.metallic=.015;m.roughness=.38;}
 return m;
}
function mesh(parent,g,m,x,y,z){
 var o=new C.Mesh(g,m);parent.add(o);o.position=V(x,y,z);return o;
}
function blob(p,m,x,y,z,w,h,d){
 var o=mesh(p,geo,m,x,y,z);o.scale=V(w,h,d);return o;
}
function byte(s,i){return parseInt(s.substr(2*i,2),16);}
function shell(d){
 var p=[],uv=[],tri=[],r=d.r,n=d.n;
 function index(i,j,back){return (back&&i<r?1+r*n:0)+(i===0?0:1+(i-1)*n+j%n);}
 for(var b=0;b<2;b++){
  for(var i=0;i<=r;i++){
   var rho=sn(.5*pi*i/r);
   for(var j=0;j<(i===0?1:n);j++){
    var a=j*pi*2/n,f=.5*byte(d.e,j)*rho;
    var x=d.cx-64+cs(a)*f,y=64-d.cy+sn(a)*f;
    if(!(b&&i===r)){
     p.push(x/60,y/60,byte(d.z,i*n+j)*(b?-1:1)/255);
     uv.push(.5+x/129,.5+y/129);
    }
    if(i>0){
     var k=index(i,j,b),l=index(i,j+1,b),m=index(i-1,j,b);
     if(b)tri.push(l,k,m);else tri.push(m,k,l);
     if(i>1){
      var v=index(i-1,j+1,b);
      if(b)tri.push(v,l,m);else tri.push(m,l,v);
     }
    }
   }
  }
 }
 return new C.BufferGeometry().setPositions(p).setIndices(tri).setUVs(uv).build();
}
function happyMouth(isTongue){
 var p=[],tri=[];
 for(var i=0;i<=24;i++){
  var u=i/12-1,x=isTongue?u*.71:u;
  var base=-1+1.705*x*x;
  var upper=isTongue?-.24+.09*x*x:.39+.319*x*x;
  p.push(x,base,.095*(1-x*x)+(isTongue?.062:0),x,upper,.095*(1-x*x)+(isTongue?.062:0));
  var a=i*2;
  if(i)tri.push(a-2,a,a-1,a-1,a,a+1);
 }
 return new C.BufferGeometry().setPositions(p).setIndices(tri).build();
}
function heartGeo(){
 var p=[0,0,.44],tri=[];
 for(var j=0;j<40;j++){
  var t=-2*pi*j/40;
  p.push(sn(t)*sn(t)*sn(t),(13*cs(t)-5*cs(2*t)-2*cs(3*t)-cs(4*t))/16,0);
  tri.push(0,j+1,(j+1)%40+1);
 }
 return new C.BufferGeometry().setPositions(p).setIndices(tri).build();
}
function point(o,a,dz){o.position=V(a[0],a[1],a[2]+dz);}
function choose(k){
 idx=k;switched=age;
 for(var j=0;j<pals.length;j++)pals[j].enabled=j===idx;
 var d=cfg.pals[idx],s=d.s;
 for(var i=0;i<2;i++){
  var sign=i*2-1;
  point(happyEyes[i],d.eyes[i],s*.056);
  point(eyes[i],d.eyes[i],s*.037);point(brows[i],d.brows[i],s*.045);
  point(blush[i],d.cheeks[i],s*.043);blush[i].enabled=d.blush;
  blush[i].scale=V(s*.155,s*.073,s*.056);blush[i].rotation=V(-9,sign*19,sign*7);
  hands[i].position=V(sign*.687,-s*.51,.174);
  feet[i].position=V(sign*.252,-s*.95,.382);
 }
 point(mouth,d.mouth,.054*s);
}
function build(){
 geo=new C.SphereGeometry(1,20,14);
 dark=mat(.018,.008,.045);rose=mat(1,.118,.245);ivory=mat(1,.984,.95);
 var paw=mat(1,.886,.95,true),toe=mat(.94,.164,.336,true);
 for(var k=0;k<cfg.pals.length;k++){
  var m=mat(1,1,1,false);m.texture=script.skin_1.getTextureByName('pal'+k);
  pals.push(mesh(body,shell(cfg.pals[k]),m,0,0,0));
 }
 for(var i=0;i<2;i++){
  var dir=i*2-1,eye=node(body,0,0,0);
  blob(eye,dark,0,0,0,.151,.181,.083);
  blob(eye,ivory,-.043,.063,.076,.057,.057,.027);
  blob(eye,ivory,.047,-.042,.08,.022,.022,.014);
  eyes.push(eye);
  var squint=[];
  for(var u=-5;u<=5;u++)squint.push(V(u*.023,.047-u*u*.0039,.033));
  happyEyes.push(mesh(body,new C.TubeGeometry(squint,.03,12,8,false,true),dark,0,0,0));
  brows.push(blob(body,dark,0,0,0,.09,.03,.025));
  blush.push(blob(body,rose,0,0,0,.1,.05,.06));
  var hand=node(body,0,0,0);
  blob(hand,paw,.046*dir,.012,.021,.154,.17,.155);
  blob(hand,paw,-.058*dir,.072,.081,.083,.09,.088);
  hands.push(hand);
  feet.push(blob(body,toe,0,0,.14,.202,.146,.217));
 }
 mouth=node(body,0,0,0);
 var curve=[];
 for(var j=-6;j<=6;j++)curve.push(V(.021*j,.0031*j*j-.061,-.009));
 smile=mesh(mouth,new C.TubeGeometry(curve,.026,14,8,false,true),dark,0,0,0);
 grin=node(mouth,0,0,0);
 lip=blob(grin,dark,0,0,0,1,1,.32);
 tongue=blob(grin,rose,0,-.46,.254,.70,.403,.168);
 beam=node(grin,0,0,.22);
 mesh(beam,happyMouth(false),dark,0,0,0);
 mesh(beam,happyMouth(true),rose,0,0,.01);
 if(cfg.hearts){
  var heart=heartGeo(),candy=[mat(1,.06,.24),mat(1,.355,.68),mat(1,.72,.075)];
  for(var a=0;a<11;a++){var f=mesh(dock,heart,candy[a%3],0,0,0);f.enabled=false;fx.push(f);}
 }
 choose(0);switched=0;
}
function bounce(){
 if(age-spark<.4)return;
 spark=age;vel+=2.9;
 if(cfg.chime)script.cheer_1.play();
}
function next(){if(ready&&pals.length>1&&age-switched>.44){choose((idx+1)%pals.length);vel+=1.8;}}
script.createEvent("OnStartEvent").bind(function(){
 C=script.theatre_1;scene=new C.Scene();cam=new C.PerspectiveCamera(50,1,2000);
 cam.z=50;scene.add(cam);scene.add(new C.AmbientLight(V(1,.96,1),.92));
 var sun=new C.DirectionalLight(V(1,.96,.93),1.61);sun.rotation=V(-38,-28,0);scene.add(sun);
 dock=node(scene,0,-11.18,0);dock.rotation=V(-12.6,0,0);
 puppet=node(dock,0,0,0);body=node(puppet,0,0,0);
 script.motion_1.onHeadRotationUpdated.add(function(q){target=q;seen=age;});
 script.motion_1.onHeadCenterPosition2DUpdated.add(function(p){follow=Math.max(-1,Math.min(1,(p.x-.5)*4));});
 if(drv.live||drv.debug)script.motion_1.onAllLandmarks2DUpdated.add(readPoints);
 if(drv.debug)guide=script.reader_1.createOnScreenCanvas();
 var e=script.emotion_1;
 e.onSmileStarted.add(function(){joy=1;bounce();});e.onSmileFinished.add(function(){joy=0;});
 e.onMouthOpened.add(function(){open=1;});e.onMouthClosed.add(function(){open=0;});
 e.onBrowsRaised.add(function(){brow=1;if(cfg.mode==='Brows up')next();});
 e.onBrowsLowered.add(function(){brow=-.47;});e.onBrowsNormal.add(function(){brow=0;});
 e.onFaceLost.add(function(){open=0;brow=0;joy=0;follow=0;});
 script.swap_1.onTap.add(function(){if(cfg.mode==='Tap')next();else bounce();});
});
script.createEvent("UpdateEvent").bind(function(){
 var dt=Math.max(.001,Math.min(.066,getDeltaTime()));age+=dt;
 if(!dock)return;
 if(!ready){if(++frame<2)return;build();ready=true;}
 if(cfg.mode==='Timer'&&age-switched>=2.16)next();
 var d=cfg.pals[idx],s=d.s,f=Math.min(1,dt*17),spt=age-spark;
 if(age-seen>.5)target=quat.quatIdentity();
 if(target){pose=pose?quat.slerp(pose,target,Math.min(1,dt*24)):target;puppet.quaternion=pose;}
 var live=drv.live&&age-lastFace<.23;
 var smiles=live?Math.max(joy*.86,stretchM):joy;
 happy+=(smiles-happy)*f;gap+=((live?aperture:open)-gap)*f;arch+=(brow-arch)*f;
 if(age>=blinkAt){blinkT=age;blinkAt=age+2.07+sn(age*6)*.68;}
 var blink=1-.93*Math.max(0,1-abs(age-blinkT-.077)/.072);
 var h=age-switched,pop=1+Math.exp(-9*h)*(-.89*cs(13*h)+.2*sn(13*h));
 var scale=7.61*cfg.size*pop*Math.min(1,(cam.aspect||.5625)/.545);
 guides();
 var jolt=cfg.spring*sn(age*4.8);
 vel+=(-96*swing-9*vel)*dt;swing+=vel*dt;
 spd+=(46*(follow-drift)-9*spd)*dt;drift+=spd*dt;
 dock.x=1.8*drift;dock.y=-11.05+cfg.spring*(.31*sn(age*3.56)+swing*3.1);
 var stretch=.019*jolt+.235*swing*cfg.spring;
 body.scale=V(scale*(1-stretch),scale*(1+stretch),scale);
 for(var i=0;i<2;i++){
  var sign=i*2-1;
  if(live&&drv.blink)blink=lids[i];
  happyEyes[i].enabled=blink<.46&&happy>.51;
  happyEyes[i].scale=V(s*d.big,s*d.big,s);
  eyes[i].enabled=!happyEyes[i].enabled;
  eyes[i].scale=V(s*d.big,s*d.big*blink*(1-.07*happy+.12*gap),s*d.big);
  brows[i].y=d.brows[i][1]+s*(.087*arch+.03*gap);
  brows[i].scale=V(.094*s,.031*s,.044*s);brows[i].rotation=V(0,sign*17,-sign*(7+arch*15));
  hands[i].x=sign*(s*.92+.098);hands[i].y=-s*.42+.19*happy+.041*jolt*sign;
  hands[i].z=.298+.033*sn(3*age);hands[i].rotation=V(0,0,sign*(-28+58*happy+17*jolt));
  feet[i].y=-.704-.056*sn(age*5.8+pi*i)*cfg.spring;feet[i].rotation=V(0,sign*15,sign*(21+8*jolt));
 }
 mouth.scale=V(s,s,s);
 var lift=Math.max(happy*.39,gap*2);
 smile.enabled=lift<.21;grin.enabled=!smile.enabled;
 grin.y=-.043*lift;
 grin.scale=V(.127+.13*happy,.046+.049*happy+.194*gap-.053*gap*happy,.227);
 beam.enabled=happy>.43;
 lip.enabled=!beam.enabled;
 tongue.enabled=!beam.enabled&&gap>.34;
 for(var a=0;a<fx.length;a++){
  var q=(spt-(a%4)*.071)/1.16,o=fx[a];
  o.enabled=q>0&&q<1;
  if(!o.enabled)continue;
  var direction=a%2===0?1:-1,mag=(.38+(a%3)*.19)*sn(pi*Math.sqrt(q));
  o.position=V(direction*(3.4+(a%5)*.77+q*(3.8+cs(a*11))),-1+(13+sn(a*8)*3)*q+5*sn(q*pi),3.7+cs(a)*1.92);
  o.scale=V(mag,mag,mag);o.rotation=V(-6,12*cs(q*6+a),direction*(13+18*sn(q*7+a)));
 }
});
})();
