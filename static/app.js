import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const $ = id => document.getElementById(id);
const state = {snapshot:null, selected:null, meshById:new Map(), lastRenderedEvent:0};
const el = {
  viewport:$("viewport"), status:$("serverStatus"), clock:$("utcClock"), cycle:$("cycleStat"),
  agentCount:$("agentStat"), eventCount:$("eventStat"), phase:$("phaseStat"),
  events:$("eventList"), agents:$("agentList"), pause:$("pauseButton"),
  tick:$("tickButton"), simState:$("simulationState"), chat:$("chatMessages"),
  name:$("selectedName"), role:$("selectedRole"), avatar:$("selectedAvatar"),
  input:$("chatInput"), form:$("chatForm"), dialog:$("addDialog"), toast:$("toast")
};
let toastTimer;
function notify(message) {
  el.toast.textContent = message;
  el.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.remove("show"), 3800);
}
function safeText(node, value) { node.textContent = String(value ?? ""); }
async function api(path, payload) {
  const headers={"Content-Type":"application/json"};
  const adminToken=sessionStorage.getItem("nexora-admin-token");
  if(adminToken) headers["X-Admin-Token"]=adminToken;
  const response=await fetch(path,{method:"POST",headers,body:JSON.stringify(payload)});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || "Request failed");
  return data;
}
function parseHex(hex) {
  return /^#[0-9a-fA-F]{6}$/.test(hex) ? hex : "#81d9c8";
}
function renderState(data) {
  state.snapshot=data;
  safeText(el.cycle,String(data.tick).padStart(4,"0"));
  safeText(el.agentCount,String(data.agents.length).padStart(2,"0"));
  safeText(el.eventCount,String(data.events.length).padStart(2,"0"));
  safeText(el.phase,data.phase);
  safeText(el.status,"● ONLINE");
  safeText(el.simState,data.paused?"Simulation paused":"Simulation active");
  safeText(el.pause,data.paused?"▶ Resume simulation":"Ⅱ Pause simulation");
  const list=data.events.slice(0,14);
  el.events.replaceChildren(...list.map(event=>{
    const item=document.createElement("div");
    item.className="event-item "+(/^(world|milestone|conversation)$/.test(event.kind)?event.kind:"");
    const dot=document.createElement("span"); dot.className="event-dot";
    const p=document.createElement("p"); safeText(p,event.text);
    const meta=document.createElement("small"); safeText(meta,"CYCLE "+String(event.tick).padStart(4,"0")+" · "+event.kind.toUpperCase());
    item.append(dot,p,meta);
    return item;
  }));
  el.agents.replaceChildren(...data.agents.map(agent=>{
    const button=document.createElement("button");
    button.className="agent-card"+(agent.id===state.selected?" selected":"");
    button.type="button";
    const avatar=document.createElement("span"); avatar.className="agent-avatar";
    avatar.style.color=parseHex(agent.color);
    safeText(avatar,agent.name.charAt(0).toUpperCase());
    const info=document.createElement("span"); info.className="agent-info";
    const title=document.createElement("strong"); safeText(title,agent.name);
    const role=document.createElement("small"); safeText(role,agent.role+" · "+agent.place);
    const energy=document.createElement("span"); energy.className="agent-energy";
    safeText(energy,agent.energy+"% energy");
    info.append(title,role,energy);
    button.append(avatar,info);
    button.addEventListener("click",()=>selectAgent(agent.id));
    return button;
  }));
  for(const agent of data.agents) {
    const mesh=state.meshById.get(agent.id);
    if(mesh) {
      mesh.userData.target.set(agent.x,0.3,agent.z);
      mesh.userData.color=parseHex(agent.color);
    }
  }
  if(state.selected===null && data.agents.length) selectAgent(data.agents[0].id);
  else if(state.selected !==null && !data.agents.some(a=>a.id===state.selected)) {
    state.selected=null;
    el.chat.replaceChildren();
  } else if(state.selected!==null) updateSelected();
}
function updateSelected() {
  const agent=state.snapshot?.agents.find(a=>a.id===state.selected);
  if(!agent) return;
  safeText(el.name,agent.name);
  safeText(el.role,agent.role+" · "+agent.place);
  safeText(el.avatar,agent.name[0].toUpperCase());
  el.avatar.style.color=parseHex(agent.color);
}
function selectAgent(id) {
  if(state.selected===id && el.chat.childElementCount) return;
  state.selected=id;
  updateSelected();
  for(const card of el.agents.children) card.classList.remove("selected");
  const agent=state.snapshot?.agents.find(a=>a.id===id);
  if(!agent) return;
  const index=state.snapshot.agents.findIndex(a=>a.id===id);
  if(el.agents.children[index]) el.agents.children[index].classList.add("selected");
  drawChat();
}
function drawChat() {
  const messages=(state.snapshot?.messages||[]).filter(m=>m.agent_id===state.selected).slice().reverse();
  if(!messages.length) {
    const empty=document.createElement("div"); empty.className="chat-empty";
    safeText(empty,"Say hello to "+(state.snapshot?.agents.find(a=>a.id===state.selected)?.name||"a citizen")+".");
    el.chat.replaceChildren(empty);
    return;
  }
  el.chat.replaceChildren(...messages.map(message=>{
    const bubble=document.createElement("div");
    bubble.className="bubble"+(message.author==="Visitor"?" visitor":"");
    const author=document.createElement("small"); safeText(author,message.author);
    const line=document.createElement("div"); safeText(line,message.text);
    bubble.append(author,line);
    return bubble;
  }));
  el.chat.scrollTop=el.chat.scrollHeight;
}
async function refresh() {
  try {
    const response=await fetch("/api/state",{cache:"no-store"});
    if(!response.ok) throw new Error("HTTP "+response.status);
    const data=await response.json();
    renderState(data);
    if(state.selected!==null) drawChat();
  } catch(error) {
    safeText(el.status,"● DISCONNECTED");
    notify("Cannot reach NEXORA API: "+error.message);
  }
}
el.pause.addEventListener("click",async()=>{
  try { await api("/api/control",{action:state.snapshot?.paused?"resume":"pause"});await refresh(); }
  catch(error){notify(error.message);}
});
el.tick.addEventListener("click",async()=>{
  try{await api("/api/control",{action:"tick"});await refresh();}
  catch(error){notify(error.message);}
});
el.form.addEventListener("submit",async event=>{
  event.preventDefault();
  if(state.selected===null){notify("Select a citizen first.");return;}
  const message=el.input.value.trim();
  if(!message)return;
  el.input.value="";
  try {
    await api("/api/chat",{agent_id:state.selected,message});
    await refresh();
  }catch(error){el.input.value=message;notify(error.message);}
});
$("addButton").addEventListener("click",()=>el.dialog.showModal());
$("cancelDialog").addEventListener("click",()=>el.dialog.close());
$("addForm").addEventListener("submit",async event=>{
  event.preventDefault();
  const data=new FormData(event.currentTarget);
  try {
    const result=await api("/api/agents",{
      name:data.get("name"),role:data.get("role"),bio:data.get("bio")
    });
    el.dialog.close();
    event.currentTarget.reset();
    await refresh();
    selectAgent(result.id);
    notify(result.name+" joined NEXORA.");
  }catch(error){notify(error.message);}
});
function initClock(){
  const update=()=>safeText(el.clock,new Date().toISOString().slice(11,19)+" UTC");
  update();setInterval(update,1000);
}

/* The 3D world is a visual representation of simulated positions, not a physics engine. */
const scene=new THREE.Scene();
scene.background=new THREE.Color("#0d1b28");
scene.fog=new THREE.FogExp2("#102637",0.026);
const camera=new THREE.PerspectiveCamera(47,1,0.1,190);
camera.position.set(25,23,30);
const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false});
renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.8));
renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.shadowMap.enabled=true;
renderer.shadowMap.type=THREE.PCFSoftShadowMap;
el.viewport.prepend(renderer.domElement);
el.viewport.querySelector(".viewport-loading")?.remove();
const controls=new OrbitControls(camera,renderer.domElement);
controls.target.set(0,2,0);
controls.enableDamping=true;
controls.dampingFactor=.07;
controls.maxPolarAngle=Math.PI/2.15;
controls.minDistance=10;
controls.maxDistance=62;
controls.update();
scene.add(new THREE.HemisphereLight("#b5e8ec","#233a45",2.1));
const sun=new THREE.DirectionalLight("#aff9df",2.6);
sun.position.set(16,28,17);sun.castShadow=true;
sun.shadow.mapSize.set(1024,1024);
sun.shadow.camera.left=-31;sun.shadow.camera.right=31;
sun.shadow.camera.top=31;sun.shadow.camera.bottom=-31;
scene.add(sun);
const ground=new THREE.Mesh(new THREE.CircleGeometry(29,80),new THREE.MeshStandardMaterial({color:"#153d42",roughness:.9,metalness:.05}));
ground.rotation.x=-Math.PI/2;ground.position.y=-.12;ground.receiveShadow=true;scene.add(ground);
const outer=new THREE.Mesh(new THREE.RingGeometry(29,29.1,100),new THREE.MeshBasicMaterial({color:"#5bc0aa",transparent:true,opacity:.35,side:THREE.DoubleSide}));
outer.rotation.x=-Math.PI/2;outer.position.y=-.09;scene.add(outer);
const grid=new THREE.GridHelper(55,28,"#376870","#244b55");
grid.position.y=-.08;grid.material.transparent=true;grid.material.opacity=.24;scene.add(grid);
function box(x,y,z,w,h,d,color,emissive="#000000"){
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({
    color,roughness:.5,metalness:.18,emissive,emissiveIntensity:.32
  }));
  mesh.position.set(x,y,z);mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh);return mesh;
}
function cylinder(x,y,z,r1,r2,h,color) {
  const obj=new THREE.Mesh(new THREE.CylinderGeometry(r1,r2,h,8),new THREE.MeshStandardMaterial({color,roughness:.55,metalness:.22}));
  obj.position.set(x,y,z);obj.castShadow=true;scene.add(obj);return obj;
}
function makeBuilding(x,z,w,h,d,color,topColor){
  box(x,h/2,z,w,h,d,color);
  box(x,h+.15,z,w+.4,.3,d+.4,topColor);
  for(let level=1;level<h;level+=1.25){
    for(let col=-w/2+.5;col<w/2-.25;col+=.85){
      box(x+col,level,z+d/2+.03,.34,.45,.07,"#6fd6d1","#258884");
    }
  }
}
makeBuilding(-12,-11,5,8,5,"#284c5b","#52a6a2");
makeBuilding(11,-11,5,5.5,5,"#284457","#69aaa3");
makeBuilding(-13,11,6,4,5,"#3a4b5e","#b2a6d1");
makeBuilding(12,11,6,7,5,"#2f4957","#77b9c7");
makeBuilding(0,-14,4,3.5,4,"#355e60","#72cdbd");
const plaza=new THREE.Mesh(new THREE.CylinderGeometry(6.2,6.2,.28,48),new THREE.MeshStandardMaterial({color:"#3f7476",metalness:.25,roughness:.4}));
plaza.position.y=.02;plaza.receiveShadow=true;scene.add(plaza);
const centerRing=new THREE.Mesh(new THREE.TorusGeometry(3.5,.075,10,50),new THREE.MeshBasicMaterial({color:"#76f1d5"}));
centerRing.rotation.x=Math.PI/2;centerRing.position.y=.2;scene.add(centerRing);
cylinder(0,1.1,0,.85,1.3,2,"#5b9395");
const crystal=new THREE.Mesh(new THREE.OctahedronGeometry(1.45),new THREE.MeshStandardMaterial({
  color:"#a2fff0",emissive:"#40bba8",emissiveIntensity:.55,transparent:true,opacity:.82,metalness:.4
}));
crystal.position.y=3.3;scene.add(crystal);
function tree(x,z,scale=1){
  cylinder(x,.9*scale,z,.16*scale,.2*scale,1.8*scale,"#547a68");
  const canopy=new THREE.Mesh(new THREE.IcosahedronGeometry(1.12*scale,1),new THREE.MeshStandardMaterial({
    color:"#318675",emissive:"#1e665a",emissiveIntensity:.13,flatShading:true
  }));
  canopy.position.set(x,2.35*scale,z);scene.add(canopy);
}
const rnd=(seed)=>((Math.sin(seed*75.47+14.02)*9328.2)%1+1)%1;
for(let i=0;i<42;i++){
  const angle=rnd(i*3+1)*Math.PI*2;
  const radius=18+rnd(i*7+13)*9;
  const x=Math.cos(angle)*radius,z=Math.sin(angle)*radius;
  if(Math.abs(x)<14&&Math.abs(z)<14)continue;
  tree(x,z,.65+rnd(i+30)*.65);
}
for(const [x,z] of [[-7,7],[7,7],[-7,-7],[7,-7]]){
  box(x,.12,z,2,.2,2,"#436e71");
  cylinder(x,1.1,z,.08,.13,1.9,"#719c9c");
  const globe=new THREE.Mesh(new THREE.SphereGeometry(.3,12,12),new THREE.MeshBasicMaterial({color:"#a6f9d9"}));
  globe.position.set(x,2.1,z);scene.add(globe);
}
const agentsGroup=new THREE.Group();scene.add(agentsGroup);
function makeNameplate(name,color){
  const canvas=document.createElement("canvas");canvas.width=320;canvas.height=64;
  const ctx=canvas.getContext("2d");
  ctx.fillStyle="rgba(10,28,37,.87)";ctx.beginPath();ctx.roundRect(8,8,304,46,12);ctx.fill();
  ctx.font="bold 26px sans-serif";ctx.fillStyle=color;ctx.textAlign="center";ctx.fillText(name.slice(0,24),160,40);
  const texture=new THREE.CanvasTexture(canvas);
  const material=new THREE.SpriteMaterial({map:texture,transparent:true,depthWrite:false});
  const sprite=new THREE.Sprite(material);sprite.scale.set(3.8,.76,1);
  sprite.userData.canvas=canvas;sprite.userData.ctx=ctx;
  return sprite;
}
function redrawLabel(sprite,name,color){
  if(sprite.userData.label===name && sprite.userData.color===color)return;
  sprite.userData.label=name;sprite.userData.color=color;
  const ctx=sprite.userData.ctx;
  ctx.clearRect(0,0,320,64);
  ctx.fillStyle="rgba(10,28,37,.87)";ctx.beginPath();ctx.roundRect(8,8,304,46,12);ctx.fill();
  ctx.font="bold 26px sans-serif";ctx.fillStyle=color;ctx.textAlign="center";ctx.fillText(name.slice(0,24),160,40);
  sprite.material.map.needsUpdate=true;
}
function makeCitizen(agent){
  const group=new THREE.Group();
  const color=parseHex(agent.color);
  const body=new THREE.Mesh(new THREE.CapsuleGeometry(.36,.63,6,10),new THREE.MeshStandardMaterial({
    color,emissive:color,emissiveIntensity:.14,roughness:.35,metalness:.2
  }));
  body.position.y=1.08;body.castShadow=true;group.add(body);
  const head=new THREE.Mesh(new THREE.SphereGeometry(.4,16,12),new THREE.MeshStandardMaterial({
    color:"#c4eee7",emissive:color,emissiveIntensity:.16
  }));
  head.position.y=1.93;head.castShadow=true;group.add(head);
  const ring=new THREE.Mesh(new THREE.TorusGeometry(.58,.038,8,24),new THREE.MeshBasicMaterial({color}));
  ring.rotation.x=Math.PI/2;ring.position.y=.11;group.add(ring);
  const label=makeNameplate(agent.name,color);label.position.y=2.95;group.add(label);
  group.position.set(agent.x,.3,agent.z);
  group.userData={id:agent.id,target:new THREE.Vector3(agent.x,.3,agent.z),nameplate:label,color,ring};
  agentsGroup.add(group);
  state.meshById.set(agent.id,group);
  return group;
}
const picker=new THREE.Raycaster(),pointer=new THREE.Vector2();
renderer.domElement.addEventListener("click",event=>{
  const bounds=renderer.domElement.getBoundingClientRect();
  pointer.x=(event.clientX-bounds.left)/bounds.width*2-1;
  pointer.y=-((event.clientY-bounds.top)/bounds.height*2-1);
  picker.setFromCamera(pointer,camera);
  const hits=picker.intersectObjects(agentsGroup.children,true);
  if(!hits.length)return;
  let current=hits[0].object;
  while(current&&!current.userData.id)current=current.parent;
  if(current?.userData.id)selectAgent(current.userData.id);
});
function reconcileCitizens(){
  const agents=state.snapshot?.agents||[];
  const ids=new Set(agents.map(a=>a.id));
  for(const [id,obj] of state.meshById){
    if(!ids.has(id)){agentsGroup.remove(obj);state.meshById.delete(id);}
  }
  for(const agent of agents){
    const obj=state.meshById.get(agent.id)||makeCitizen(agent);
    obj.userData.target.set(agent.x,.3,agent.z);
    redrawLabel(obj.userData.nameplate,agent.name,parseHex(agent.color));
  }
}
const resizeObserver=new ResizeObserver(()=>{
  const w=el.viewport.clientWidth,h=el.viewport.clientHeight;
  if(w<1||h<1)return;
  renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();
});
resizeObserver.observe(el.viewport);
const clock=new THREE.Clock();
function animate(){
  requestAnimationFrame(animate);
  const t=clock.getElapsedTime();
  crystal.rotation.y=t*.3;crystal.position.y=3.35+Math.sin(t*.8)*.15;
  centerRing.rotation.z=t*.08;
  for(const obj of state.meshById.values()){
    obj.position.lerp(obj.userData.target,.025);
    obj.children[0].position.y=1.08+Math.sin(t*2+obj.userData.id)*.04;
    obj.userData.ring.rotation.z=t*.3;
    obj.userData.ring.material.opacity=obj.userData.id===state.selected?1:.5;
    obj.userData.ring.material.transparent=true;
  }
  controls.update();renderer.render(scene,camera);
}
initClock();animate();
async function refreshAll(){
  await refresh();
  reconcileCitizens();
}
await refreshAll();
setInterval(refreshAll,5000);
