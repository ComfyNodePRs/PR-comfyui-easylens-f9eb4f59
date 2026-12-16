// SIGNAL. Face-aligned, in centimetres. Positive Z points away from the wearer.
(function(){
var cfg=__DATA__,D=cfg.driver,A=cfg.music,F=cfg.fit;
var C,scene,cam,anchor,visor,clock=0,frame=0,seen=-5,ready=false,raised=false,manual=false,amount=0;
var bars=[],cups=[],lights=[],yaw=[],pi=Math.PI,cs=Math.cos,sn=Math.sin;
var orange,hot,black,steel,graphite,glass,white;
function V(x,y,z){return new vec3(x,y,z);}
function node(parent,x,y,z){
 var n=new C.Object3D();parent.add(n);n.position=V(x,y,z);return n;
}
function paint(r,g,b,lit){
 var m=lit?new C.PBRMaterial():new C.UnlitMaterial();
 m.color=new vec4(r,g,b,1);
 if(lit){m.metallic=.36;m.roughness=.31;}
 m.doubleSided=true;return m;
}
function mesh(p,geo,m,x,y,z){
 var o=new C.Mesh(geo,m);p.add(o);o.position=V(x,y,z);return o;
}
function line(p,path,r,m,n){
 return mesh(p,new C.TubeGeometry(path,r,n,7,false,true),m,0,0,0);
}
function cylinder(p,r,len,z,m){
 var e=mesh(p,new C.CylinderGeometry(r,r,len,48),m,0,0,z);e.rotation=V(90,0,0);return e;
}
function ring(p,r,thick,z,m){
 var o=mesh(p,new C.TorusGeometry(r,thick,8,48),m,0,0,z);o.rotation=V(90,0,0);return o;
}
function shape(pos,ind,uv){
 var g=new C.BufferGeometry().setPositions(pos).setIndices(ind);
 if(uv)g.setUVs(uv);
 return g.build();
}
function val(s,k){return parseInt(s.substr(2*k,2),16)/255;}
function relief(){
 var pos=[0,0,val(D.z,0)*3.78],ind=[],uv=[.5,.5];
 for(var i=1;i<=D.r;i++){
  for(var j=0;j<D.n;j++){
   var a=2*pi*j/D.n,d=i/D.r,x=d*cs(a),y=d*sn(a),sz=.5*val(D.rim,j);
   pos.push(3.78*x,3.78*y,3.78*val(D.z,i*D.n+j));
   uv.push(.5+sz*x,.5-sz*y);
   var b=1+(i-1)*D.n,ix=b+j,nx=b+(j+1)%D.n;
   if(i===1)ind.push(0,ix,nx);
   else ind.push(ix-D.n,ix,nx,ix-D.n,nx,nx-D.n);
  }
 }
 return shape(pos,ind,uv);
}
// Tracked, depth-only head. Cross sections are chin-relative, in cm.
// [height, half width, front, back, squareness]. Positive z faces the scene camera.
function headDepth(){
 if(F.mode==='Off')return;
 var rows=[
 [-1.38,.02,8.55,8.5,1],[-1.15,2.33,9.12,6.81,.86],[.14,3.93,9.24,3.5,.85],
 [1.85,5.69,9.18,-1,.83],[3.3,6.63,9.05,-4.6,.80],[5,7.15,8.89,-7.8,.82],
 [6.8,7.6,8.9,-9.12,.82],[8.5,7.82,8.79,-9.85,.83],[10,7.95,8.94,-10.2,.86],
 [11.6,8.07,9.42,-10.42,.86],[13.53,8.24,9.45,-10.38,.9],[15.5,8.27,9.24,-9.95,.91],
 [17.72,7.92,8.56,-9.21,.94],[19.5,7.05,7.29,-8.15,.98],[21.2,5.55,5.44,-6.34,1],
 [22.54,3.63,3.52,-4.23,1],[23.12,1.72,1.41,-2.12,1],[23.33,.02,-.35,-.39,1]];
 var p=[],tri=[],n=36;
 for(var i=0;i<rows.length;i++){
  var d=rows[i],mid=(d[2]+d[3])*.5,length=(d[2]-d[3])*.5;
  for(var j=0;j<n;j++){
   var a=2*pi*j/n,dx=sn(a),dz=cs(a);
   var x=d[1]*dx,front=dz>0;
   // A broader, flatter frontal arc at the temples than at the back of the skull.
   var z=mid+length*(front?Math.pow(dz,d[4]):dz);
   if(front&&d[0]<12)z+=1.11*Math.exp(-x*x/1.88-(d[0]-6.9)*(d[0]-6.9)/5.7);
   p.push(x,d[0]-1.17*Math.max(0,(d[0]-16)/7.33),z);
   var k=i*n+j,next=i*n+(j+1)%n;
   if(i>0)tri.push(k-n,next-n,k,next-n,next,k);
  }
 }
 var debug=F.mode==='Inspect mesh';
 var mat=debug?paint(.115,.24,.29,true):new C.OcclusionMaterial();
 var occ=mesh(anchor,shape(p,tri),mat,0,0,0);
 if(debug){
  var grid=paint(.23,.95,.95);
  function at(k){return V(p[k*3]*1.004,p[k*3+1],p[k*3+2]*1.004);}
  for(var row=2;row<rows.length-1;row+=2){
   var path=[];
   for(var k=0;k<=n;k++)path.push(at(row*n+(k%n)));
   line(anchor,path,.024,grid,n);
  }
  for(var c=0;c<n;c+=3){
   var seam=[];
   for(var rr=0;rr<rows.length;rr++)seam.push(at(rr*n+c));
   line(anchor,seam,.021,grid,24);
  }
 }
 return occ;
}
function cupsAndBand(){
 var tex=paint(1,1,1,false);
 tex.texture=script.decal_1.getTextureByName('driver');
 var geo=relief();
 // Keep the innermost point of the cushion at the ear, including when changing its size.
 for(var j=-1;j<=1;j+=2){
  var pivot=node(anchor,j*(7.26+2.61*cfg.size),F.y,F.z);
  pivot.rotation=V(0,F.yaw*j,0);pivot.scale=V(cfg.size,cfg.size,cfg.size);
  cylinder(pivot,4.48,1.96,-1.02,black);ring(pivot,3.75,.97,-1.72,graphite);
  cylinder(pivot,4.55,.4,-.33,steel);cylinder(pivot,4.43,1.22,.41,graphite);
  ring(pivot,4.37,.13,.64,orange);
  ring(pivot,4.09,.218,1.,black);
  lights.push(ring(pivot,3.87,.106,1.2,hot));
  var cap=mesh(pivot,geo,tex,0,0,1.21);
  cups.push(cap);
  // A visible fork links the headband and ear shells.
  var x=(7.26+2.61*cfg.size)*j;
  line(anchor,[V(j*9.59,12.37,F.z+.2),V(x,F.y+4.12,F.z+.05),V(x,F.y+2,F.z)],.51,steel,9);
 }
 var path=[],a1=[],a2=[];
 for(var k=0;k<=36;k++){
  var a=pi*k/36, x=9.83*cs(a),y=10.2+(F.top-10.2)*sn(a),z=F.z+.97*sn(a);
  path.push(V(x,y,z));a1.push(V(x,y,z+1.09));a2.push(V(x*1.045,y+.48*sn(a),z+.95));
 }
 line(anchor,path,1.13,graphite,48);line(anchor,a1,.245,steel,48);line(anchor,a2,.155,orange,48);
}
function screen(){
 visor=node(anchor,0,9.27,0);
 var pos=[],ind=[],u=[],l=[],a=[],b=[],base=[];
 for(var i=0;i<=44;i++){
  var q=(i/44-.5)*2.51,x=8.85*sn(q),z=4+7.15*cs(q);
  var top=2.28-.32*sn(q)*sn(q),bottom=-2.17+.52*Math.exp(-q*q*46)+.28*sn(q)*sn(q);
  pos.push(x,top,z,x,bottom,z);
  u.push(V(x,top,z));l.push(V(x,bottom,z));
  a.push(V(x,top+.02,z+.22));b.push(V(x,bottom,z+.13));
  if(i<44){var k=i*2;ind.push(k,k+1,k+2,k+1,k+3,k+2);}
 }
 mesh(visor,shape(pos,ind),glass,0,0,0);
 line(visor,u,.22,steel,42);line(visor,l,.16,graphite,42);
 line(visor,a,.074,hot,42);line(visor,b,.07,orange,42);
 for(var s=-1;s<=1;s+=2){
  line(visor,[V(s*8.87,-.1,.2),V(s*8.91,0,4.1),V(s*8.41,.08,6.29)],.42,graphite,14);
  line(visor,[V(s*9.24,-.1,.2),V(s*9.32,0,4.1),V(s*8.78,.08,6.29)],.092,orange,14);
  line(visor,[V(s*8.4,-1.93,6.22),V(s*8.38,.15,6.20),V(s*8.4,2,6.22)],.16,steel,6);
 }
 var box=new C.BoxGeometry(.321,1,.13);
 for(var j=0;j<40;j++){
  var ang=(j/39-.5)*2.265;
  var slot=node(visor,9*sn(ang),.09,7.16*cs(ang)+4.21);
  slot.rotation=V(0,ang*180/pi,0);
  var bar=mesh(slot,box,Math.abs(j-19.5)<7?white:(j%5===0?hot:orange),0,0,0);
  var peak=mesh(slot,box,white,0,1.7,0);
  peak.scale=V(.97,.115,1);
  bars.push({obj:bar,peak:peak,h:.2,top:.1});
 }
}
function build(){
 var ice=cfg.finish==='Ice',uv=cfg.finish==='Ultraviolet';
 orange=ice?paint(.01,.70,1):uv?paint(.68,.08,1):paint(1,.22,.012);
 hot=ice?paint(.19,1,.98):uv?paint(1,.2,.58):paint(1,.57,.06);
 white=paint(1,.97,.85);black=paint(.012,.012,.019,true);
 steel=paint(.53,.58,.62,true);graphite=paint(.047,.052,.07,true);
 glass=paint(.012,.019,.036);
 headDepth();cupsAndBand();screen();
}
script.createEvent("OnStartEvent").bind(function(){
 C=script.stage_1;
 scene=new C.Scene();cam=new C.PerspectiveCamera(60,1,2000);
 cam.faceAligned=true;scene.add(cam);
 scene.add(new C.AmbientLight(V(1,.94,.91),.91));
 var sun=new C.DirectionalLight(V(1,.96,.88),1.45);sun.rotation=V(-38,23,0);scene.add(sun);
 anchor=node(scene,0,0,0);anchor.scale=V(F.w,1,1);anchor.enabled=false;
 script.pose_1.onHeadCenterPosition3DUpdated.add(function(p){anchor.worldPosition=p;seen=clock;});
 script.pose_1.onHeadRotationUpdated.add(function(q){anchor.worldQuaternion=q;});
 script.switch_1.onTap.add(function(){if(cfg.visor==='Tap'||clock>1.75){manual=true;raised=!raised;}});
 raised=cfg.visor==='Tap';amount=(cfg.visor==='Always down'?0:1);
 script.mix_1.play();
});
function sample(t,i){
 var u=t*A.fps,f=Math.floor(u)%A.frames,k=f*A.bands+i,k2=((f+1)%A.frames)*A.bands+i;
 var v=parseInt(A.values.charAt(k),16),w=parseInt(A.values.charAt(k2),16);
 return (v+(w-v)*(u-Math.floor(u)))/15;
}
script.createEvent("UpdateEvent").bind(function(){
 var dt=Math.min(.1,getDeltaTime());clock+=dt;
 if(!anchor)return;
 if(!ready){if(++frame<2)return;build();ready=true;}
 anchor.enabled=clock-seen<.32;
 var t=script.mix_1.getPosition();
 if(!(t>0))t=clock;
 var slide=raised?1:0;
 if(!manual && cfg.visor==='Deploy'){
  var f=Math.min(1,Math.max(0,(clock-.52)/.68));
  slide=1-f*f*(3-2*f);amount=slide;
 }else amount+=(slide-amount)*Math.min(1,dt*9);
 visor.rotation=V(-35*amount,0,0);visor.z=1.84*amount;
 var low=0;
 for(var i=0;i<5;i++)low+=sample(t,i)*.2;
 for(var j=0;j<bars.length;j++){
  var band=Math.round(Math.abs(j-19.5)*23/19.5),bar=bars[j],h=.135+sample(t,band)*2.66;
  bar.h=h;bar.obj.scale=V(1,h,1);
  bar.top=Math.max(bar.top-4.0*dt,h*.5+.21);bar.peak.y=bar.top;
 }
 for(var a=0;a<2;a++){
  cups[a].z=1.21+low*.16;cups[a].scale=V(1,1,.63+low*.38);
  var k=1+.048*low;lights[a].scale=V(k,k,1);
 }
});
})();
