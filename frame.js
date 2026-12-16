// Frame Break. Camera sees 100 vertical units at Z = 0.
(function(){
var cfg=__DATA__,C,scene,cam,R,W,live,skin,amber,edge,shine;
var pi=Math.PI,sin=Math.sin,cos=Math.cos,sqrt=Math.sqrt,pow=Math.pow,abs=Math.abs;
var chunks=[],worlds=[],dust=[],age=0,active=false,at=0,until=.24,index=-1,built=false,request=false;
var die=1321325;
function rand(){die=(die*16807)%2147483647;return die/2147483647;}
function V(x,y,z){return new vec3(x,y,z);}
function sat(x){return Math.max(0,Math.min(1,x));}
function ramp(x,a,b){return sat((x-a)/(b-a));}
function ease(x,a,b){var v=ramp(x,a,b);return v*v*(3-2*v);}
function rgb(a){var m=new C.UnlitMaterial();m.doubleSided=true;m.color=new vec4(a[0],a[1],a[2],1);return m;}
function textured(t){var m=rgb([1,1,1]);m.texture=t;return m;}
function mesh(root,g,m){var o=new C.Mesh(g,m);root.add(o);return o;}
function group(root){var o=new C.Object3D();root.add(o);return o;}
function geo(p,i,uv){var b=new C.BufferGeometry().setPositions(p).setIndices(i);if(uv)b.setUVs(uv);return b.build();}
var alphabet='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_';
function unpack(s,i){return alphabet.indexOf(s.charAt(i))*64+alphabet.indexOf(s.charAt(i+1));}
function shatter(data,part){
 var flat=[],uv=[],tris=[],x=0,y=0,n=data.length/4;
 for(var i=0;i<n;i++){
  var a=unpack(data,i*4)/4095,b=1-unpack(data,i*4+2)/4095;
  x+=a;y+=b;uv.push(a,b);
 }
 x/=n;y/=n;
 var cx=(x-.5)*W,cy=(y-.5)*100,dx=cx,dy=cy-100*(.5-cfg.pattern.origin);
 var r=sqrt(dx*dx+dy*dy);
 if(r<2){dx=-1;dy=2;r=2.236;}
 var wall=[],rim=[],outline=[],quads=[];
 for(var j=0;j<n;j++){
  var u=(uv[2*j]-x)*W,v=(uv[2*j+1]-y)*100;
  flat.push(u,v,0);
  if(j>1)tris.push(0,j,j-1);
  var k=2*j,h=((j+1)%n)*2;
  wall.push(u,v,-.06,u*.972,v*.972,-.89);
  rim.push(u,v,.031,u*.979,v*.979,.031);
  quads.push(k,k+1,h,k+1,h+1,h);
 }
 var pivot=group(scene);
 mesh(pivot,geo(flat,tris,uv),skin);
 var side=mesh(pivot,geo(wall,quads,null),part%4===0?shine:edge);
 var lip=mesh(pivot,geo(rim,quads,null),part%3===1?edge:shine);
 pivot.enabled=false;
 chunks.push({o:pivot,lip:lip,side:side,x:cx,y:cy,dx:dx/r,dy:dy/r,
  lag:.061*(r/54)+rand()*.016,spin:(rand()-.5)*232,tilt:82+rand()*126,
  pull:42+rand()*33,z:28+rand()*43,twist:rand()-.5});
}
function tide(d,p,phase){
 var X=p[0],Y=p[1],Z=p[2],g=d.flex;
 if(d.motion==='Butterfly'){
  // Wings rotate around the body, with a small lag toward the tips.
  var a=(.38+.66*sin(phase-abs(X)*.76+Y*.38))*g;
  return [X*cos(a),Y+.033*abs(X)*sin(phase),Z+abs(X)*sin(a)];
 }
 var q=sat((.22-X)/.72),f=q*q*(1.25-.25*q)*g;
 if(d.motion==='Whale'){
  var v=sin(phase-q*2.05);
  var flipper=sat((-Y-.026)*7)*sat(1-abs(X-.06)*4.5);
  return [X+.023*f*v*v,Y+.145*f*v+flipper*.033*cos(phase)*g,Z+.05*f*cos(phase)+flipper*.05*sin(phase)*g];
 }
 var b=sin(phase-2.28*q);
 return [X+.059*f*b*b,Y+.033*f*cos(phase-1.25*q),Z+.251*f*b];
}
function loadActor(d,slot){
 var rest=[],uv=[],tri=[],frames=[];
 for(var j=0;j<d.v.length;j+=6){
  var u=unpack(d.v,j)/1023,v=unpack(d.v,j+2)/1023,z=unpack(d.v,j+4)/4095;
  rest.push([u-.5,(.5-v)*d.ratio,z]);uv.push(u,1-v);
 }
 for(var i=0;i<d.t.length;i+=2)tri.push(unpack(d.t,i));
 var actor={rest:rest,uv:uv,tri:tri,frames:frames,d:d,previous:-1};
 var obj=mesh(scene,pose(actor,0),textured(script.ratlas_1.getTextureByName('slot'+slot)));
 obj.enabled=false;actor.o=obj;return actor;
}
function pose(body,id){
 if(body.frames[id])return body.frames[id];
 var p=[],phase=id*2*pi/20;
 for(var i=0;i<body.rest.length;i++){
  var q=tide(body.d,body.rest[i],phase);p.push(q[0],q[1],q[2]);
 }
 body.frames[id]=geo(p,body.tri,body.uv);return body.frames[id];
}
function world(a){
 var s=a.stage,n=s.n,m=s.m,p=[],uv=[],i=[];
 for(var y=0;y<m;y++)for(var x=0;x<n;x++){
  var j=y*n+x,d=parseInt(s.z.substr(j*2,2),16)/255,z=-78+39*d*s.parallax;
  var u=x/(n-1),v=1-y/(m-1);
  p.push((u-.5)*(100-z)*R*1.17,(v-.5)*(100-z)*1.17,z);uv.push(u,v);
  if(x<n-1&&y<m-1)i.push(j,j+n,j+1,j+n,j+n+1,j+1);
 }
 var stage=mesh(scene,geo(p,i,uv),textured(script.ratlas_1.getTextureByName('slot'+(a.slot+1))));
 stage.enabled=false;
 worlds.push({body:loadActor(a.actor,a.slot),bg:stage});
}
function makeDust(){
 var diamond=geo([0,1,0,-.16,.12,0,-.82,0,0,-.16,-.12,0,0,-1,0,.16,-.12,0,.82,0,0,.16,.12,0,0,0,.12],[8,0,1,8,1,2,8,2,3,8,3,4,8,4,5,8,5,6,8,6,7,8,7,0],null);
 for(var i=0;i<34;i++){
  var b=mesh(scene,diamond,[shine,amber,shine,edge][i%4]);b.enabled=false;
  dust.push({o:b,angle:rand()*pi*2,speed:.44+.6*rand(),delay:rand()*.33,r:.26+rand()*.79});
 }
}
function build(){
 R=cam.aspect;W=100*R;
 skin=textured(live);
 amber=rgb([1,.63,.12]);shine=rgb([1,.975,.913]);
 edge=rgb(cfg.pattern.rim==='Gold'?[1,.52,.071]:(cfg.pattern.rim==='Rose'?[1,.23,.52]:[.12,1,.92]));
 for(var i=0;i<cfg.pattern.parts.length;i++)shatter(cfg.pattern.parts[i],i);
 for(var j=0;j<cfg.worlds.length;j++)world(cfg.worlds[j]);
 makeDust();built=true;
}
function begin(){
 at=age;active=true;request=false;index=(index+1)%worlds.length;
 if(cfg.audio)script.rsfx_1.play();
}
function movePart(h,u){
 var l=h.lag,p=sat((u-l)/.208),back=sat((.76-u-l)/.20);
 var t=Math.min(p,back),o=h.o;
 o.enabled=t<.997;
 if(!o.enabled)return;
 var crack=ease(t,0,.26);
 var f=pow(ramp(t,.23,1),1.71);
 var off=(.33*crack+f*h.pull)*cfg.impact;
 var turn=h.twist*f;
 o.position=V(h.x+(h.dx-h.dy*turn)*off,h.y+(h.dy+h.dx*turn)*off-7*f*f,h.z*f);
 o.rotation=V(-h.dy*f*h.tilt,h.dx*f*h.tilt,h.spin*f+.44*h.twist*crack);
 var s=1-.028*crack;
 o.scale=V(s,s,s);h.lip.enabled=t>.024;h.side.enabled=t>.02;
}
function play(u){
 var w=worlds[index],b=w.body,o=b.o,m=b.d.motion;
 var fly=m==='Butterfly',fish=m==='Koi';
 var freq=fly?2.15:fish?1.51:.78;
 var poseId=Math.floor((age-at)*freq*20)%20;
 if(poseId!==b.previous){o.geometry=pose(b,poseId);b.previous=poseId;}
 var early=ease(u,.012,.435),late=pow(ramp(u,.57,1),2.27);
 var scale=fly?.17+.61*early+.18*u+2.32*late:.16+.613*early+.385*u+.88*late;
 var x=fly?-.045+.145*sin(u*7)-.027*late:-.168+.40*u+1.98*late;
 var y=fly?-.18+.33*u+.045*sin(10*u)-.12*late:-.071+.15*sin(u*3.13)+.235*late;
 var z=-24+38*ease(u,.095,.60)+26*late;
 var k=(100-z)*R*scale;
 o.enabled=u<.998;
 if(fly)scale*=1-ease(u,.883,.999);
 o.position=V(x*(100-z)*R,y*(100-z),z);
 o.scale=V(k,k,k);
 o.rotation=V(fly?-18+13*sin(u*7):6*cos(u*6),fly?13*sin(u*8):-19+16*sin(4*u),fly?18*cos(8*u)+62*late:-4+11*sin(u*6.28)+27*late);
 w.bg.enabled=true;
 w.bg.position=V((.46-u)*W*.185,-3+6*u,16*u);
 for(var i=0;i<chunks.length;i++)movePart(chunks[i],u);
 for(var j=0;j<dust.length;j++){
  var e=dust[j],a=e.angle,f=(u-e.delay)*1.79,mul=sin(pi*sat(f))*e.r;
  e.o.enabled=mul>.05;
  if(e.o.enabled){
   var r=(5+f*57)*e.speed;
   e.o.position=V(r*cos(a),4+r*sin(a),-2+f*52);
   e.o.rotation=V(0,0,174*f+a*40);
   e.o.scale=V(mul,mul,mul);
  }
 }
 if(u>=1){
  active=false;until=age+.63;w.bg.enabled=false;o.enabled=false;
  for(var m1=0;m1<chunks.length;m1++)chunks[m1].o.enabled=false;
  for(var m2=0;m2<dust.length;m2++)dust[m2].o.enabled=false;
 }
}
function trigger(){if(!active&&age>=until-.17)request=true;}
script.createEvent('OnStartEvent').bind(function(){
 C=script.rscene_1;scene=new C.Scene();cam=new C.PerspectiveCamera(53.130102,1,500);cam.z=100;scene.add(cam);
 script.rtouch_1.onTap.add(trigger);
 var e=script.rface_1;
 if(cfg.trigger==='Mouth opens')e.onMouthOpened.add(trigger);
 if(cfg.trigger==='Brows up')e.onBrowsRaised.add(trigger);
});
script.createEvent('UpdateEvent').bind(function(){
 age+=Math.min(.08,getDeltaTime());
 if(!scene||age<.068)return;
 if(!built){live=script.rfeed_1.getLiveTexture();if(!live)return;build();}
 if(!active&&age>=until&&(cfg.trigger==='Auto'||request))begin();
 if(active)play((age-at)/cfg.duration);
});
})();
