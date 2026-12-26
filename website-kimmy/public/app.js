(() => {
"use strict";
const $ = id => document.getElementById(id);
const D2R = Math.PI / 180;

// ---------- Arm geometry (mm, from the CAD, v7.2) ----------
const L1 = 200, L2 = 170, TOOL = 220;          // shoulder->elbow, elbow->wrist, wrist->grip centre
const SH_Z = 215;
const LIM = { yaw:[-170,170], shoulder:[-35,100], elbow:[-140,38], wrist:[-100,100], roll:[-170,170], grip:[-6,55] };   // grip: 55 is wide open
const HAND = { x:334.7, y:15, drawn:38.5 };     // finger pivots, and the grip angle the CAD file is drawn at
const GRIP_R = [[0,0],[6,4.8],[12,10.7],[18,16.7],[24,22.7],[30,28.6],[36,34.4],[42,39.2],[48,42.3],[55,45]];   // grip angle -> radius that just fits between two fingers and thumb
const OPEN_MM = 90, WIDE = 55, REST = 45;
const LENS = { pos:[323.25,-6,514.1], dir:[Math.cos(30*D2R),0,-Math.sin(30*D2R)], up:[Math.sin(30*D2R),0,Math.cos(30*D2R)] };   // raised pod: 52 mm higher, tilted 30 deg
const CAM_VFOV = 70;                            // about 100 deg diagonal at 4:3; check against the real lens

// ---------- Scene: a sunny room, a dining table, someone in a wheelchair and the arm ----------
const canvas = $("c");
const renderer = new THREE.WebGLRenderer({ canvas, antialias:true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputEncoding = THREE.sRGBEncoding;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.86;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false;          // two views are drawn per frame; one shadow pass is enough
renderer.setClearColor(0xcfd6d8);
const scene = new THREE.Scene();
THREE.Object3D.DefaultUp.set(0,0,1);
const view = new THREE.PerspectiveCamera(40, 1, 10, 9000);
view.up.set(0,0,1);
view.position.set(1240, 800, 770);
const orbit = new THREE.OrbitControls(view, canvas);
orbit.target.set(70,-150,185);
orbit.enableDamping = true; orbit.minDistance = 350; orbit.maxDistance = 2100; orbit.maxPolarAngle = 100*D2R; orbit.enablePan = false;
orbit.update();

const col = hex => new THREE.Color(hex).convertSRGBToLinear();
const std = (hex, rough=0.6, extra={}) => new THREE.MeshStandardMaterial(Object.assign({ color:col(hex), roughness:rough }, extra));
function paint(w, h, draw, rx=1, ry=1) {        // a small painted texture
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.encoding = THREE.sRGBEncoding; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = 4; return t;
}
let seed = 7; const rnd = () => (seed = (seed*16807) % 2147483647) / 2147483647;
function wood(base, dark, planks) {
  return (g, w, h) => {
    const ph = h/planks;
    for (let i=0;i<planks;i++) {
      g.fillStyle = base; g.fillRect(0, i*ph, w, ph);
      g.fillStyle = `rgba(${dark},${0.03 + rnd()*0.12})`; g.fillRect(0, i*ph, w, ph);
      for (let k=0;k<26;k++) {
        const y0 = i*ph + rnd()*ph, a = 2 + rnd()*5, f = rnd()*6;
        g.strokeStyle = `rgba(${dark},${0.04 + rnd()*0.10})`; g.lineWidth = 0.6 + rnd()*2; g.beginPath();
        for (let x=0;x<=w;x+=16) { const y = Math.min((i+1)*ph-1, Math.max(i*ph+1, y0 + Math.sin(x/w*Math.PI*2 + f)*a)); x ? g.lineTo(x,y) : g.moveTo(x,y); }
        g.stroke();
      }
      g.fillStyle = `rgba(${dark},.45)`; g.fillRect(0, i*ph, w, 1.5);
    }
  };
}
function mesh(geo, mat, x=0, y=0, z=0, parent=scene, cast=true) {
  const m = new THREE.Mesh(geo, mat); m.position.set(x,y,z); m.castShadow = cast; m.receiveShadow = true; parent.add(m); return m;
}
const box = (w,d,h) => new THREE.BoxGeometry(w,d,h);
const cyl = (rt,rb,h,n=32) => { const g = new THREE.CylinderGeometry(rt,rb,h,n); g.rotateX(Math.PI/2); return g; };   // standing up (z)
const lathe = (pts, n=48) => { const g = new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), n); g.rotateX(Math.PI/2); return g; };

const FLOOR = -850;
const room = new THREE.Group(); scene.add(room);
{
  const X0 = -1900, X1 = 2100, Y0 = -2000, Y1 = 2000, H = 2450, cx = (X0+X1)/2, cy = (Y0+Y1)/2;
  const floorT = paint(1024, 1024, wood("#c9a27a", "92,58,30", 8), 2, 2);
  const fl = mesh(new THREE.PlaneGeometry(X1-X0, Y1-Y0), new THREE.MeshStandardMaterial({ map:floorT, roughness:0.55 }), cx, cy, FLOOR, room, false);
  mesh(new THREE.CircleGeometry(1080, 64), new THREE.MeshStandardMaterial({ map:paint(512,512,(g,w,h) => {
    g.fillStyle = "#8fa39b"; g.fillRect(0,0,w,h); for (let i=0;i<9000;i++) { g.fillStyle = rnd()<.5 ? "rgba(255,255,255,.10)" : "rgba(20,40,40,.10)"; g.fillRect(rnd()*w, rnd()*h, 2, 2); }
    g.strokeStyle = "#e9e4d6"; g.lineWidth = 10; g.beginPath(); g.arc(w/2,h/2,w*.44,0,7); g.stroke(); }), roughness:1 }), 100, -150, FLOOR+3, room, false);
  const wallM = std(0xe9e2d3, 0.95), accentM = std(0xb9c8bd, 0.95), white = std(0xf6f4ee, 0.5);
  const wall = (w, m, x, y, rz) => { const g = new THREE.PlaneGeometry(w, H); g.rotateX(Math.PI/2); const o = mesh(g, m, x, y, FLOOR+H/2, room, false); o.rotation.z = rz; return o; };   // seen from inside only
  wall(X1-X0, accentM, cx, Y0, Math.PI);  // behind the person
  wall(Y1-Y0, wallM, X0, cy, Math.PI/2);
  wall(X1-X0, wallM, cx, Y1, 0);
  wall(Y1-Y0, wallM, X1, cy, -Math.PI/2);
  const cg = new THREE.PlaneGeometry(X1-X0, Y1-Y0); cg.rotateX(Math.PI); mesh(cg, std(0xf7f5ef, 1), cx, cy, FLOOR+H, room, false);
  mesh(box(X1-X0, 16, 90), white, cx, Y0+8, FLOOR+45, room, false); mesh(box(16, Y1-Y0, 90), white, X0+8, cy, FLOOR+45, room, false);
  // window with a garden view, on the wall to the person's right
  const gardenT = paint(512, 512, (g,w,h) => {
    const s = g.createLinearGradient(0,0,0,h*.62); s.addColorStop(0,"#9fc9ea"); s.addColorStop(1,"#eef6f8"); g.fillStyle = s; g.fillRect(0,0,w,h);
    g.fillStyle = "rgba(255,255,255,.8)"; for (const [x,y,r] of [[120,90,34],[160,80,44],[205,95,30],[380,140,26],[410,130,34]]) { g.beginPath(); g.ellipse(x,y,r*1.5,r*.7,0,0,7); g.fill(); }
    for (let i=0;i<240;i++) { const x = rnd()*w, y = h*(.50+rnd()*.17), r = 14+rnd()*34; g.fillStyle = `rgb(${70+rnd()*50|0},${115+rnd()*55|0},${60+rnd()*35|0})`; g.beginPath(); g.arc(x,y,r,0,7); g.fill(); }
    const l = g.createLinearGradient(0,h*.66,0,h); l.addColorStop(0,"#8fb866"); l.addColorStop(1,"#6b9a4c"); g.fillStyle = l; g.fillRect(0,h*.68,w,h);
  });
  const win = new THREE.Group(); win.position.set(X0+4, -520, FLOOR+1480); win.rotation.z = Math.PI/2; room.add(win);
  const wg = new THREE.PlaneGeometry(1500, 1150); wg.rotateX(Math.PI/2);
  const pane = new THREE.Mesh(wg, new THREE.MeshBasicMaterial({ map:gardenT, toneMapped:false })); win.add(pane);
  for (const x of [-750,0,750]) mesh(box(46,40,1200), white, x, -20, 0, win, false);
  for (const z of [-585,0,585]) mesh(box(1546,40,z?46:26), white, 0, -20, z, win, false);
  mesh(box(1640,140,30), white, 0, -70, -610, win, false);
  const curtainM = std(0xd9c7a6, 1, { side:THREE.DoubleSide });
  for (const s of [-1,1]) { const cgeo = new THREE.PlaneGeometry(420, 1950, 48, 1); cgeo.rotateX(Math.PI/2); const p = cgeo.attributes.position; for (let i=0;i<p.count;i++) p.setY(i, Math.sin(p.getX(i)/18)*22); cgeo.computeVertexNormals(); mesh(cgeo, curtainM, s*940, -80, -230, win, false); }
  // picture, sideboard, lamp and plant behind the person
  const art = paint(256, 192, (g,w,h) => { const s = g.createLinearGradient(0,0,0,h); s.addColorStop(0,"#f3d9b0"); s.addColorStop(.5,"#e8a87c"); s.addColorStop(.52,"#4d7f8f"); s.addColorStop(1,"#2d5767"); g.fillStyle = s; g.fillRect(0,0,w,h); g.fillStyle = "#fff3da"; g.beginPath(); g.arc(170,70,18,0,7); g.fill(); g.fillStyle = "#31505a"; g.beginPath(); g.moveTo(0,96); g.lineTo(60,58); g.lineTo(120,96); g.fill(); g.fillStyle = "#fff"; g.beginPath(); g.moveTo(150,128); g.lineTo(172,96); g.lineTo(178,128); g.fill(); });
  mesh(box(720,30,560), std(0x5b4433,0.5), 760, Y0+18, FLOOR+1540, room, false);
  const ag = new THREE.PlaneGeometry(640,480); ag.rotateX(Math.PI/2); const am = mesh(ag, new THREE.MeshStandardMaterial({ map:art, roughness:.8 }), 760, Y0+35, FLOOR+1540, room, false); am.rotation.z = Math.PI;
  const sideT = new THREE.MeshStandardMaterial({ map:paint(512,256,wood("#a97f58","70,42,20",3)), roughness:.5 });
  mesh(box(1500,420,700), sideT, 700, Y0+230, FLOOR+430, room);
  for (const x of [330,700,1070]) { mesh(box(355,8,600), std(0xb08a63,.5), x, Y0+443, FLOOR+430, room, false); mesh(box(90,14,12), std(0x3d3a36,.35,{metalness:.6}), x, Y0+452, FLOOR+650, room, false); }
  mesh(cyl(70,95,40), std(0xe9e4da,.4), 1180, Y0+230, FLOOR+800, room); mesh(cyl(10,10,260), std(0xb59a6a,.3,{metalness:.7}), 1180, Y0+230, FLOOR+940, room);
  mesh(cyl(120,175,230), std(0xfff1d6,.9,{ emissive:col(0xffd9a0), emissiveIntensity:.55, side:THREE.DoubleSide }), 1180, Y0+230, FLOOR+1160, room);
  // books and a family photo
  [[0x7a3b3b,210],[0x35566b,235],[0xc9a24e,190],[0x4f6b4b,225],[0x8a7a9b,205]].forEach(([c,h],i) => mesh(box(38,150,h), std(c,.8), 180+i*42, Y0+230, FLOOR+780+h/2, room));
  mesh(box(190,20,240), std(0xe7ddc8,.5), 560, Y0+240, FLOOR+900, room);
  // plant in the corner
  const pot = new THREE.Group(); pot.position.set(X0+330, Y0+330, FLOOR); room.add(pot);
  mesh(lathe([[0,0],[130,0],[180,330],[165,330],[150,300],[0,300]]), std(0xd8d2c4,.6), 0,0,0, pot);
  const leafM = std(0x4c7a45,.7,{ side:THREE.DoubleSide }), lg = new THREE.PlaneGeometry(150, 620, 4, 10); { const p = lg.attributes.position; for (let i=0;i<p.count;i++) { const u = p.getY(i)/620+.5; p.setX(i, p.getX(i)*Math.sin(Math.PI*Math.min(1,u*.93+.05))); p.setZ(i, -u*u*230 - Math.abs(p.getX(i))*.25); p.setY(i, u*620); } lg.rotateX(Math.PI/2); lg.computeVertexNormals(); }
  for (let i=0;i<13;i++) { const l = mesh(lg, leafM, 0,0,300+(i%4)*110, pot); l.rotation.order = "ZXY"; l.rotation.z = i*2.4; l.rotation.x = -.15-.1*(i%4); l.scale.setScalar(.75+.25*((i*7)%5)/4); }
}
scene.add(new THREE.HemisphereLight(0xf4f7ff, 0xa58763, 0.30));
const sun = new THREE.DirectionalLight(0xfff0da, 2.1); sun.position.set(-300, 1150, 1750); sun.target.position.set(120,-60,0); scene.add(sun, sun.target);
sun.castShadow = true; sun.shadow.mapSize.set(2048,2048); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 3; sun.shadow.radius = 4;
Object.assign(sun.shadow.camera, { left:-950, right:950, top:1000, bottom:-1000, near:200, far:4200 });
const fill = new THREE.DirectionalLight(0xdfeaff, 0.45); fill.position.set(1500,300,700); scene.add(fill);
{ // soft reflections taken from the room itself
  const pm = new THREE.PMREMGenerator(renderer), hold = renderer.toneMapping; renderer.toneMapping = THREE.NoToneMapping;
  const pivot = new THREE.Scene(); pivot.add(room); room.position.set(0,0,-400); pivot.add(new THREE.HemisphereLight(0xffffff, 0xcbb79c, 1.0));
  scene.environment = pm.fromScene(pivot, 0.03, 10, 6000).texture; room.position.set(0,0,0); scene.add(room); renderer.toneMapping = hold; pm.dispose();
}

// Dining table. The person sits at the near long side.
const TABLE = { x0:-520, x1:620, y0:-360, y1:520 };
{
  const w = TABLE.x1-TABLE.x0, d = TABLE.y1-TABLE.y0, x = (TABLE.x0+TABLE.x1)/2, y = (TABLE.y0+TABLE.y1)/2;
  const topM = new THREE.MeshStandardMaterial({ map:paint(1024, 1024, wood("#b98a5c", "82,48,22", 6)), roughness:0.42 }), edge = std(0x9a6d44,.5);
  mesh(box(w,d,32), [edge,edge,edge,edge,topM,edge], x, y, -16);
  mesh(box(w-120,d-120,60), edge, x, y, -62);
  for (const [a,b] of [[TABLE.x0+45,TABLE.y0+45],[TABLE.x1-45,TABLE.y0+45],[TABLE.x0+45,TABLE.y1-45],[TABLE.x1-45,TABLE.y1-45]]) mesh(box(60,60,-FLOOR-32), edge, a, b, (FLOOR-32)/2);
}

// ---------- The person ----------
// Where the mouth is when they sit back. Kimmy never comes closer than KEEP; they lean in for the last bit themselves.
const MARKER = new THREE.Vector3(165.9, -455.8, 382), KEEP = 60, TO_PERSON = Math.atan2(MARKER.y, MARKER.x)/D2R;
const person = { mesh:null, pts:[], talkUntil:0, lean:0, leanTo:0, open:0, yaw:0, nod:0, smile:0, blinkAt:2, chewUntil:0 };
{ // wheelchair
  const g = new THREE.Group(); g.position.set(MARKER.x, MARKER.y, 0); g.rotation.z = (TO_PERSON+180)*D2R; scene.add(g);   // +x = the way the person faces
  const dark = std(0x23262b,.75), metal = std(0x9aa0a8,.3,{metalness:.8}), tyre = std(0x1a1b1d,.9);
  const F = FLOOR;
  mesh(box(470,470,70), dark, 20, 0, -395, g);                    // seat
  const back = mesh(box(55,440,560), dark, -262, 0, -90, g); back.rotation.y = -.1;
  for (const s of [-1,1]) {
    mesh(box(330,55,30), dark, 0, s*285, -165, g); mesh(box(26,26,230), metal, -110, s*285, -290, g); mesh(box(26,26,230), metal, 110, s*285, -290, g);
    const wheel = new THREE.Group(); wheel.position.set(-140, s*325, F+300); g.add(wheel);
    const t = mesh(new THREE.TorusGeometry(278,20,12,56), tyre, 0,0,0, wheel); t.rotation.x = Math.PI/2; const r = mesh(new THREE.TorusGeometry(235,8,8,48), metal, 0, s*28, 0, wheel); r.rotation.x = Math.PI/2;
    for (let i=0;i<10;i++) { const sp = mesh(new THREE.CylinderGeometry(2.4,2.4,520,6), metal, 0,0,0, wheel, false); sp.rotation.order = "YXZ"; sp.rotation.y = i*Math.PI/10; sp.rotation.x = 0; sp.geometry = SPOKE(); }
    const c = mesh(new THREE.TorusGeometry(68,18,10,28), tyre, 330, s*235, F+86, g); c.rotation.x = Math.PI/2;
    mesh(box(24,24,420), metal, 250, s*215, -520, g);
    const h = mesh(new THREE.CylinderGeometry(14,14,120,14), dark, -330, s*195, 160, g); h.rotation.z = Math.PI/2; mesh(box(22,22,340), metal, -285, s*195, 20, g);
  }
  mesh(box(150,330,16), metal, 420, 0, F+110, g);
}
function SPOKE() { const g = new THREE.CylinderGeometry(2.2,2.2,520,6); g.rotateX(Math.PI/2); return g; }
async function loadPerson() {
  const [m, bin] = await Promise.all([fetch("assets/person.json").then(r => r.json()), fetch("assets/person.bin").then(r => { if (!r.ok) throw new Error("person"); return r.arrayBuffer(); })]);
  const TL = new THREE.TextureLoader(), tex = (u, c) => new Promise(res => TL.load(u, t => { t.flipY = false; if (c) t.encoding = THREE.sRGBEncoding; t.anisotropy = 4; res(t); }, undefined, () => res(null)));
  const [bt, bn, ht, hn, op] = await Promise.all([tex("assets/person-body.jpg",1), tex("assets/person-bodyn.jpg"), tex("assets/person-head.jpg",1), tex("assets/person-headn.jpg"), tex("assets/person-hair.webp",1)]);
  const f = (o, n, k) => { const a = new Int16Array(bin, o, n), r = new Float32Array(n); for (let i=0;i<n;i++) r[i] = a[i]*k; return r; };
  const g = new THREE.BufferGeometry(), pos = f(m.pos, m.nv*3, m.q);
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.BufferAttribute(new Int8Array(bin, m.nor, m.nv*3), 3, true));
  g.setAttribute("uv", new THREE.BufferAttribute(f(m.uv, m.nv*2, 1/8192), 2));
  g.setIndex(new THREE.BufferAttribute(new Uint16Array(bin, m.idx, m.ni), 1));
  g.morphTargetsRelative = true;
  g.morphAttributes.position = m.morphs.map(([n, o, o2]) => {
    const ix = new Uint16Array(bin, o, n), d = new Int16Array(bin, o2, n*3), a = new Float32Array(m.nv*3);
    for (let i=0;i<n;i++) for (let k=0;k<3;k++) a[ix[i]*3+k] = d[i*3+k]*m.q;
    return new THREE.BufferAttribute(a, 3);
  });
  const mk = (map, n, o={}) => new THREE.MeshStandardMaterial(Object.assign({ map, normalMap:n, roughness:.62, morphTargets:true, envMapIntensity:.8 }, o));
  const mats = [mk(bt,bn,{roughness:.85}), mk(ht,hn,{roughness:.55}), mk(op,null,{ alphaTest:.35, side:THREE.DoubleSide, roughness:.8 })];
  m.groups.forEach(([s,n],i) => g.addGroup(s, n, i));
  const o = new THREE.Mesh(g, mats); o.castShadow = o.receiveShadow = true; o.frustumCulled = false; scene.add(o); person.mesh = o;
  const PDX = MARKER.x - m.mouth[0], PDY = MARKER.y - m.mouth[1]; o.position.set(PDX, PDY, 0);
  for (let i=0;i<m.nv;i+=6) if (pos[i*3+2] > -20) person.pts.push([pos[i*3]+PDX, pos[i*3+1]+PDY, pos[i*3+2]]);   // for keeping clear of them
}
function personSays(text) { person.talkUntil = Math.max(person.talkUntil, performance.now() + Math.min(2600, 350 + text.length*48)); }   // typed or tapped words
function personTalking() { person.talkUntil = Math.max(person.talkUntil, performance.now() + 650); }                                     // words arriving from the mic
function movePerson(now, dt) {
  const o = person.mesh; if (!o) return;
  const t = now/1000, talk = now < person.talkUntil, ease = (k, to, r) => person[k] += (to - person[k]) * Math.min(1, dt*r);
  const w = o.morphTargetInfluences, syl = Math.max(0, Math.sin(t*23) * .55 + Math.sin(t*14.3+1) * .45 + .25), mix = Math.sin(t*6.1)*.5+.5;
  const chew = now < person.chewUntil ? .16 + .16*Math.sin(t*9) : 0;
  const a = talk ? syl*(.35+.65*mix)*.85 : Math.max(person.open, chew);
  ease("aa", a, 26); ease("oo", talk ? syl*(1-mix)*.8 : 0, 22); ease("ee", talk ? Math.max(0, Math.sin(t*9.7+2))*.5 : 0, 20);
  ease("lean", person.leanTo, 2.6); ease("smile", talk ? .25 : person.leanTo ? .1 : speaking ? .7 : .4, 3);
  const p = tcpWorld(), rel = Math.atan2(p.y-(MARKER.y-90), p.x-(MARKER.x+33))/D2R - (TO_PERSON+180);   // looks at the hand
  const wr = ((rel+540)%360)-180; ease("yaw", Math.max(-1, Math.min(1, wr/45))*(1-person.lean), 2);
  ease("nod", Math.max(-.6, Math.min(1, (330-p.z)/260))*(1-person.lean) + (talk ? .18*Math.sin(t*3.1) : 0), 2.5);
  if (t > person.blinkAt + .16) person.blinkAt = t + 1.8 + Math.random()*3.2;
  const b = t > person.blinkAt ? Math.sin((t-person.blinkAt)/.16*Math.PI) : 0;
  w[0] = person.aa*1.35; w[1] = person.oo*1.25; w[2] = person.ee; w[3] = Math.max(0,b); w[4] = person.smile; w[5] = person.lean*.72 + .015*Math.sin(t*1.4); w[6] = person.yaw; w[7] = person.nod;
}
Object.assign(person, { aa:0, oo:0, ee:0 });

// ---------- Things on the table ----------
// Each object's own +x points away from the arm. pitch = how steeply the hand comes in, grip = where it holds (mm from the
// object's middle), tip = the end the person drinks or bites, give = what "bring it to me" means.
const label = (w,h,draw) => paint(w,h,draw);
function cupMesh() {
  const g = new THREE.Group(), red = std(0xc4302b,.28);
  mesh(lathe([[0,3],[29,3],[30,0],[31,3],[36,108],[34,110],[32.5,107],[28,8],[0,8]]), red, 0,0,0, g);
  mesh(new THREE.CircleGeometry(32,40), std(0xf08a12,.15), 0,0,92, g, false);           // orange juice
  const path = new THREE.CurvePath(); const V = (x,z) => new THREE.Vector3(x,0,z);
  path.add(new THREE.LineCurve3(V(-20,14), V(8,110))); path.add(new THREE.QuadraticBezierCurve3(V(8,110), V(14,124), V(24,126))); path.add(new THREE.LineCurve3(V(24,126), V(46,128)));
  mesh(new THREE.TubeGeometry(path, 40, 3.4, 10), new THREE.MeshStandardMaterial({ roughness:.4, map:label(64,64,(x,w,h) => { x.fillStyle="#fff"; x.fillRect(0,0,w,h); x.fillStyle="#3fb8ac"; for (let i=0;i<4;i++) x.fillRect(i*16,0,7,h); }) }), 0,0,0, g);
  return g;
}
function bottleMesh() {
  const g = new THREE.Group(), pet = new THREE.MeshStandardMaterial({ color:col(0xbfe0f5), roughness:.08, transparent:true, opacity:.42, side:THREE.DoubleSide });
  const w = mesh(lathe([[0,4],[27,4],[28,20],[27,60],[28,120],[26,140],[14,166],[0,166]]), new THREE.MeshStandardMaterial({ color:col(0x8cc8ee), roughness:.05, transparent:true, opacity:.55 }), 0,0,0, g); w.renderOrder = 1;
  const p = mesh(lathe([[0,2],[28,0],[30,6],[29,34],[30,38],[29,44],[30,100],[29.5,128],[27,142],[14,170],[12.5,184]]), pet, 0,0,0, g); p.renderOrder = 2;
  const l = mesh(new THREE.CylinderGeometry(30.6,30.6,46,40,1,true), new THREE.MeshStandardMaterial({ roughness:.5, map:label(512,128,(x,W,H) => { x.fillStyle="#1f63c4"; x.fillRect(0,0,W,H); x.fillStyle="#fff"; x.font="bold 58px system-ui,sans-serif"; x.textAlign="center"; x.fillText("water",W*.25,84); x.fillText("water",W*.75,84); x.fillStyle="#9fd0ff"; x.fillRect(0,106,W,10); }) }), 0,0,112, g); l.rotation.x = Math.PI/2;
  mesh(cyl(14.5,14.5,18), std(0x1f63c4,.4), 0,0,193, g);
  const sp = new THREE.CurvePath(), V = (x,z) => new THREE.Vector3(x,0,z); sp.add(new THREE.QuadraticBezierCurve3(V(2,200), V(6,212), V(18,213))); sp.add(new THREE.LineCurve3(V(18,213), V(46,214)));
  mesh(new THREE.TubeGeometry(sp, 20, 3.6, 10), std(0xf4f6f8,.4), 0,0,0, g);
  return g;
}
function pillMesh() {
  const g = new THREE.Group(), side = new THREE.MeshStandardMaterial({ roughness:.6, map:label(256,384,(x,W,H) => { x.fillStyle="#2f9a55"; x.fillRect(0,0,W,H); x.fillStyle="#f4f8f3"; x.fillRect(0,H*.3,W,H*.42); x.fillStyle="#2f9a55"; x.font="bold 46px system-ui,sans-serif"; x.textAlign="center"; x.fillText("tablets",W/2,H*.48); x.fillRect(W/2-9,H*.54,18,50); x.fillRect(W/2-25,H*.54+16,50,18); }) });
  const b = mesh(new THREE.BoxGeometry(50,95,50), [side,side,std(0x2f9a55),std(0x2f9a55),side,side], 0,0,47.5, g); b.rotation.x = Math.PI/2; return g;
}
function appleMesh() {
  const g = new THREE.Group(), pts = []; for (let i=0;i<=28;i++) { const a = -Math.PI/2 + Math.PI*i/28, r = 36*Math.cos(a)*(1+.10*Math.sin(a)); pts.push([Math.max(0,r), 35+33*Math.sin(a) - (i>22 ? (i-22)*(i-22)*.36 : 0) + (i<4 ? (4-i)*1.1 : 0)]); }
  const skin = label(256,128,(x,W,H) => { x.fillStyle="#b3202a"; x.fillRect(0,0,W,H); for (let i=0;i<700;i++) { x.strokeStyle = rnd()<.55 ? "rgba(232,176,66,.20)" : "rgba(120,8,20,.22)"; const a = rnd()*W, b = rnd()*H; x.beginPath(); x.moveTo(a,b); x.lineTo(a+rnd()*4-2,b+14+rnd()*24); x.stroke(); } const q = x.createLinearGradient(0,0,0,H*.3); q.addColorStop(0,"rgba(200,190,70,.9)"); q.addColorStop(1,"rgba(200,190,70,0)"); x.fillStyle = q; x.fillRect(0,0,W,H*.3); });
  mesh(lathe(pts), new THREE.MeshStandardMaterial({ map:skin, roughness:.28 }), 0,0,0, g);
  const s = mesh(cyl(1.6,2.2,20,8), std(0x5a3d22,.9), 1,0,66, g); s.rotation.y = .25;
  const l = mesh(new THREE.SphereGeometry(11,14,8), std(0x5c9440,.6), 11,3,71, g); l.scale.set(1,.5,.12); l.rotation.y = -.3; return g;
}
function plateMesh(r) { const g = new THREE.Group(); mesh(lathe([[0,4],[r*.62,4],[r*.7,5],[r,12],[r,14],[r*.7,8],[r*.6,7],[0,7]]), std(0xf4f1ea,.22), 0,0,0, g); return g; }
function bananaMesh() {      // peeled at the far end, held at the near end
  const g = new THREE.Group(), R = 150, at = u => { const a = (u-.5)*1.12; return new THREE.Vector3(Math.sin(a)*R, (Math.cos(a)-1)*R+18, 0); };
  const tube = (u0,u1,rad,mat,sides=14) => { const n = 22, p = [], ix = [], uv = []; for (let i=0;i<=n;i++) { const u = u0+(u1-u0)*i/n, c = at(u), t = at(u+.001).sub(at(u-.001)).normalize(), s = new THREE.Vector3(-t.y,t.x,0), r = rad(i/n); for (let k=0;k<=sides;k++) { const a = k/sides*2*Math.PI, f = 1+.05*Math.cos(5*a); p.push(c.x+s.x*Math.cos(a)*r*f, c.y+s.y*Math.cos(a)*r*f, Math.sin(a)*r*f); uv.push(i/n, k/sides); if (i<n&&k<sides) { const A=i*(sides+1)+k, B=A+sides+1; ix.push(A,B,A+1,B,B+1,A+1); } } }
    const q = new THREE.BufferGeometry(); q.setAttribute("position", new THREE.Float32BufferAttribute(p,3)); q.setAttribute("uv", new THREE.Float32BufferAttribute(uv,2)); q.setIndex(ix); q.computeVertexNormals(); return mesh(q, mat, 0,0,18, g); };
  const skinT = label(256,64,(x,W,H) => { x.fillStyle="#f0c62f"; x.fillRect(0,0,W,H); x.fillStyle="#6b5320"; x.fillRect(0,0,9,H); const q = x.createLinearGradient(0,0,60,0); q.addColorStop(0,"rgba(120,140,40,.8)"); q.addColorStop(1,"rgba(120,140,40,0)"); x.fillStyle=q; x.fillRect(9,0,60,H); for (let i=0;i<60;i++) { x.fillStyle="rgba(96,64,22,.35)"; x.fillRect(40+rnd()*W,rnd()*H,1+rnd()*4,1); } });
  const skin = new THREE.MeshStandardMaterial({ map:skinT, roughness:.5, side:THREE.DoubleSide });
  tube(0,.62, u => u<.16 ? 5+u*30 : u<.4 ? 9.8+(u-.16)*31 : 17.3, skin);
  tube(.55,1, u => u>.75 ? 14.5*Math.sqrt(Math.max(0,1-Math.pow((u-.75)/.25,2)))+.2 : 14.5, std(0xf6ebc6,.7));
  for (let k=0;k<4;k++) { // peel folded back
    const a = k*Math.PI/2+.5, n = 8, p = [], ix = [], uv = [], c = at(.60), t = at(.601).sub(at(.599)).normalize(), s = new THREE.Vector3(-t.y,t.x,0);
    for (let i=0;i<=n;i++) { const u = i/n, along = 16*Math.sin(u*2.2)-34*u*u, out = 16.5+17*Math.sin(u*1.9), wd = 10*(1-u*.85); for (const e of [-1,1]) { const aa = a+e*wd/out, z = Math.max(-16, Math.sin(aa)*out); p.push(c.x+t.x*along+s.x*Math.cos(aa)*out, c.y+t.y*along+s.y*Math.cos(aa)*out, z); uv.push(.5+u*.3, e*.5+.5); } if (i<n) { const A=i*2; ix.push(A,A+1,A+2,A+1,A+3,A+2); } }
    const q = new THREE.BufferGeometry(); q.setAttribute("position", new THREE.Float32BufferAttribute(p,3)); q.setAttribute("uv", new THREE.Float32BufferAttribute(uv,2)); q.setIndex(ix); q.computeVertexNormals(); mesh(q, skin, 0,0,18, g); }
  return g;
}
function bowlMesh() {
  const g = new THREE.Group(), o = []; mesh(lathe([[0,6],[24,6],[25,0],[31,0],[32,6],[70,60],[66,62],[28,11],[0,11]]), std(0x3f7f9a,.25), 0,0,0, g);
  mesh(new THREE.TorusGeometry(68,2.4,8,56), std(0xf3efe4,.3), 0,0,61, g);
  const T = label(64,64,(x,W,H) => { x.fillStyle="#c81f2e"; x.fillRect(0,0,W,H); x.fillStyle="#f0cf7a"; for (let i=0;i<34;i++) x.fillRect((i*23)%W, (i*37)%H, 2, 3); }), bm = new THREE.MeshStandardMaterial({ map:T, roughness:.35 }), leaf = std(0x4f8a3a,.7,{side:THREE.DoubleSide});
  const bg = lathe([[0,-17],[5,-15],[12,-4],[14.5,5],[12,12],[5,14],[0,13]], 18), cg = new THREE.ConeGeometry(9,5,5,1,true); cg.rotateX(Math.PI/2);
  for (const [x,y,z,a,b] of [[-26,-12,36,.9,.3],[2,-30,36,.5,-1.2],[28,-10,37,-.8,.2],[18,22,37,.4,1.1],[-14,24,36,1.3,.6],[0,0,42,-.5,.4],[-34,12,45,1.1,0],[36,14,47,-1.2,.3],[8,-18,54,.3,-.6],[-8,10,56,-.4,.8]]) { const s = new THREE.Group(); s.position.set(x,y,z); s.rotation.set(a,b,a*b); g.add(s); mesh(bg, bm, 0,0,0, s); mesh(cg, leaf, 0,0,14, s, false); }
  return g;
}
function glassesMesh() {      // a glasses case
  const g = new THREE.Group(), s = new THREE.Shape(), w = 29, h = 40, r = 13; s.moveTo(-w+r,0); s.lineTo(w-r,0); s.quadraticCurveTo(w,0,w,r); s.lineTo(w,h-r); s.quadraticCurveTo(w,h,w-r,h); s.lineTo(-w+r,h); s.quadraticCurveTo(-w,h,-w,h-r); s.lineTo(-w,r); s.quadraticCurveTo(-w,0,-w+r,0);
  const e = new THREE.ExtrudeGeometry(s, { depth:146, bevelEnabled:true, bevelSize:3, bevelThickness:4, bevelSegments:3, curveSegments:8 }); e.translate(0,3,-73); e.rotateX(Math.PI/2); e.rotateZ(Math.PI/2);
  mesh(e, std(0x34495e,.7), 0,0,0, g); mesh(box(148,60,1.6), std(0x1f2b38,.6), 0,0,25, g, false); mesh(box(10,2,12), std(0xc9a24e,.3,{metalness:.8}), 0,33,25, g, false);
  const f = std(0xe9dcc0,.6); for (const x of [-20,20]) { const t = mesh(new THREE.TorusGeometry(13,1.8,8,28), f, x,0,46.5, g, false); } mesh(box(14,3,1.6), f, 0,0,46.5, g, false); return g;
}
const polar = (r, deg) => [r*Math.cos(deg*D2R), r*Math.sin(deg*D2R)];
const OBJECTS = [
  { key:"red cup", words:["red cup","cup","glass","drink","juice","mug","copo","caneca","sumo","copinho","beker","bekertje","glas","glaasje","kopje","mok","sap"], width:69, h:150, pitch:0, roll:0, grip:[0,68], tip:[46,128], give:"mouth", eat:"sip", home:polar(485,-3), mesh:cupMesh() },
  { key:"green box", words:["green box","pill box","box","pills","tablets","medicine","caixa verde","caixa","comprimidos","medicamentos","doos","pillen","medicijnen"], width:50, hold:57, h:95, pitch:0, roll:0, grip:[0,62], tip:[25,50], give:"hand", home:polar(470,-25), mesh:pillMesh() },
  { key:"banana", words:["banana","bananas","banaan","bananen","banaantje"], width:34, h:46, pitch:42, roll:0, grip:[-44,42], tip:[82,30], give:"mouth", eat:"bite", home:polar(445,20), lift:8, plate:112, mesh:bananaMesh() },
  { key:"apple", words:["apple","apples","appel","appels","appeltje","maca","macas"], back:10, width:71, h:74, pitch:25, roll:0, grip:[0,44], tip:[36,38], give:"mouth", eat:"bite", home:polar(455,43), mesh:appleMesh() },
  { key:"bowl", words:["bowl","strawberries","strawberry","fruit","kom","schaaltje","schaal","aardbeien","tigela","taca","morangos","fruta"], width:9, open:34, h:75, pitch:55, roll:90, grip:[-58,46], tip:[70,66], give:"mouth", eat:"bite", home:polar(460,66), mesh:bowlMesh() },
  { key:"glasses", words:["glasses","reading glasses","glasses case","spectacles","bril","leesbril","brillenkoker","oculos","caixa dos oculos"], width:64, h:46, pitch:42, roll:0, grip:[-20,42], tip:[77,24], give:"hand", home:polar(450,132), mesh:glassesMesh() },
  { key:"blue bottle", back:3, words:["blue bottle","bottle","water","garrafa azul","garrafa","agua","blauwe fles","fles","flesje"], width:60, h:214, pitch:0, roll:0, grip:[0,106], tip:[46,214], give:"mouth", eat:"sip", home:polar(495,157), mesh:bottleMesh() },
];
function setDown(o) { scene.add(o.mesh); o.mesh.position.set(o.place[0], o.place[1], o.lift || 0); o.mesh.rotation.set(0, 0, Math.atan2(o.place[1], o.place[0])); }
for (const o of OBJECTS) {
  o.place = o.home.slice(); o.seen = false; setDown(o);
  if (o.plate) { const p = plateMesh(o.plate); p.position.set(o.home[0], o.home[1], 0); scene.add(p); }
}

// ---------- Arm joints ----------
const P = { yaw:[0,0,0], shoulder:[0,0,SH_Z], elbow:[0,0,415], wrist:[170,0,415], roll:[0,0,415] };
function joint(parent, parentP, myP) {
  const j = new THREE.Group();
  j.position.set(myP[0]-parentP[0], myP[1]-parentP[1], myP[2]-parentP[2]);
  const inner = new THREE.Group(); inner.position.set(-myP[0], -myP[1], -myP[2]); j.add(inner);
  parent.add(j); j.userData.inner = inner; return j;
}
const armRoot = new THREE.Group(); scene.add(armRoot);
const baseInner = armRoot;
const J = {};
J.yaw = joint(armRoot, [0,0,0], P.yaw);
J.shoulder = joint(J.yaw, P.yaw, P.shoulder);
J.elbow = joint(J.shoulder, P.shoulder, P.elbow);
J.wrist = joint(J.elbow, P.elbow, P.wrist);
J.roll = joint(J.wrist, P.wrist, P.roll);      // roll axis is +X at z 415
J.fingers = joint(J.roll, P.roll, [HAND.x, HAND.y, 415]);     // two fingers on one side, the thumb between them on the other
J.thumb = joint(J.roll, P.roll, [HAND.x, -HAND.y, 415]);

const lensObj = new THREE.Object3D(); J.roll.userData.inner.add(lensObj);
lensObj.position.set(...LENS.pos);
const tcpObj = new THREE.Object3D(); J.roll.userData.inner.add(tcpObj); tcpObj.position.set(P.wrist[0]+TOOL,0,415);
const holdObj = new THREE.Object3D(); J.roll.userData.inner.add(holdObj); holdObj.position.set(P.wrist[0]+TOOL,0,415);

const eyeCam = new THREE.PerspectiveCamera(CAM_VFOV, 4/3, 8, 4000);
scene.add(eyeCam);

const q = { yaw:0, shoulder:0, elbow:0, wrist:0, roll:0, grip:REST };
let ringMat = null;                                // the light on the base: glows while he talks, red when stopped
function applyPose() {
  J.yaw.rotation.z = q.yaw*D2R;
  J.shoulder.rotation.y = q.shoulder*D2R;
  J.elbow.rotation.y = q.elbow*D2R;
  J.wrist.rotation.y = q.wrist*D2R;
  J.roll.rotation.x = q.roll*D2R;
  J.fingers.rotation.z = (q.grip - HAND.drawn)*D2R; J.thumb.rotation.z = -J.fingers.rotation.z;
  // wrist camera pose
  scene.updateMatrixWorld(true);
  const m = J.roll.userData.inner.matrixWorld;
  const p = new THREE.Vector3(...LENS.pos).applyMatrix4(m);
  const n = new THREE.Matrix3().getNormalMatrix(m);
  const dir = new THREE.Vector3(...LENS.dir).applyMatrix3(n).normalize();
  const up = new THREE.Vector3(...LENS.up).applyMatrix3(n).normalize();
  eyeCam.position.copy(p); eyeCam.up.copy(up); eyeCam.lookAt(p.clone().add(dir));
}

// ---------- Load meshes ----------
async function loadArm() {
  const [meta, bin] = await Promise.all([fetch("assets/arm-meta.json").then(r => r.json()), fetch("assets/arm.bin").then(r => r.arrayBuffer())]);
  const target = { base:baseInner, yaw:J.yaw.userData.inner, shoulder:J.shoulder.userData.inner, elbow:J.elbow.userData.inner,
                   wrist:J.wrist.userData.inner, roll:J.roll.userData.inner, fingers:J.fingers.userData.inner, thumb:J.thumb.userData.inner };
  const mats = {};
  for (const part of meta) {
    const pos16 = new Int16Array(bin, part.o, part.nv*3);
    const pos = new Float32Array(part.nv*3); for (let i=0;i<pos.length;i++) pos[i] = pos16[i]/10;
    const idx = new Uint16Array(bin, part.o + part.nv*6, part.nf*3);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos,3));
    g.setIndex(new THREE.BufferAttribute(new Uint16Array(idx),1));
    g.computeVertexNormals();
    const k = part.c.join(",");
    if (!mats[k]) { const c = new THREE.Color(); c.setRGB(part.c[0], part.c[1], part.c[2]); mats[k] = new THREE.MeshStandardMaterial({ color:c, roughness:0.55, metalness:0.1 }); }
    const part3d = new THREE.Mesh(g, mats[k]); part3d.castShadow = part3d.receiveShadow = true;
    if (part.n === "Light ring") { ringMat = part3d.material = new THREE.MeshStandardMaterial({ color:0x0b3b35, emissive:0x2fe0c8, emissiveIntensity:.5, roughness:.4 }); }
    target[part.g].add(part3d);
  }
}

// ---------- Inverse kinematics (side grip, tool pitch in degrees below level) ----------
function ik(x, y, z, pitch=0) {
  const yaw = Math.atan2(y, x)/D2R;
  const r = Math.hypot(x, y);
  const ph = pitch*D2R;
  const wx = r - TOOL*Math.cos(ph), wz = z + TOOL*Math.sin(ph);
  const dx = wx, dz = wz - SH_Z, Dd = Math.hypot(dx, dz);
  if (Dd > L1+L2-1 || Dd < Math.abs(L1-L2)+1) return null;
  const beta = Math.acos((L1*L1 + Dd*Dd - L2*L2)/(2*L1*Dd));
  const a1 = Math.atan2(dx, dz) - beta;                 // upper arm angle from vertical
  const ex = L1*Math.sin(a1), ez = L1*Math.cos(a1);
  const a2 = Math.atan2(wx-ex, (wz-SH_Z)-ez);          // forearm angle from vertical
  const wrap = a => ((a + 540) % 360) - 180;
  const s = a1/D2R, e = wrap((a2 - a1)/D2R - 90);
  const sol = { yaw, shoulder:s, elbow:e, wrist:wrap(pitch - s - e) };
  for (const k of ["yaw","shoulder","elbow","wrist"]) if (sol[k] < LIM[k][0] || sol[k] > LIM[k][1]) return null;
  return sol;
}
function ikAny(x, y, z, prefer=0) {
  for (const d of [0, 5, -5, 10, -10, 15, -15, 20, -20, 30, -30]) { const s = ik(x, y, z, prefer + d); if (s) return s; }
  return null;
}
function tcpWorld() { return new THREE.Vector3().setFromMatrixPosition(tcpObj.matrixWorld); }

// ---------- Motion ----------
let queue = [], current = null, stopped = false, holding = null;
const VMAX = 40, VSLOW = 10, VGRIP = 90;            // deg/s
function inSlowZone() { return tcpWorld().distanceTo(MARKER) < 190; }
function moveJ(target, label, opt) { queue.push(Object.assign({ type:"J", target, label }, opt)); }
function moveL(points, label) { queue.push({ type:"L", points, label }); }  // list of {q}
function call(fn) { queue.push({ type:"F", fn }); }
function wait(s) { queue.push({ type:"W", s }); }
const busy = () => !!current || queue.length > 0;

function startStep(step) {
  current = step; step.t = 0;
  if (step.type === "J") {
    step.from = Object.assign({}, q);
    let dur = 0.2;
    for (const k in step.target) {
      const v = k === "grip" ? VGRIP : (inSlowZone() || step.slow ? VSLOW : VMAX);
      dur = Math.max(dur, Math.abs(step.target[k] - q[k]) / v);
    }
    step.dur = dur;
  } else if (step.type === "L") step.i = 0;
  if (step.label) setStatus(step.label);
}
function tick(dt) {
  if (stopped) return;
  if (!current) { if (queue.length) startStep(queue.shift()); else return; }
  const s = current;
  if (s.type === "F") {      // what it plans goes in front of whatever was already waiting
    const rest = queue; queue = []; current = null; s.fn(); if (!stopped) queue = queue.concat(rest); return;
  }
  if (s.type === "W") { s.t += dt; if (s.t >= s.s) current = null; return; }
  if (s.type === "J") {
    if (s.until && s.until()) { current = null; return; }
    s.t += dt;
    const u = Math.min(1, s.t / s.dur), e = u*u*(3-2*u);
    for (const k in s.target) q[k] = s.from[k] + (s.target[k] - s.from[k]) * e;
    if (u >= 1) current = null;
    return;
  }
  if (s.type === "L") {
    // walk through IK points, speed-limited per joint
    let budget = dt;
    while (budget > 0 && s.i < s.points.length) {
      const tgt = s.points[s.i];
      let need = 0; const v = inSlowZone() ? VSLOW : VMAX*0.6;
      for (const k in tgt) need = Math.max(need, Math.abs(tgt[k]-q[k]) / v);
      if (need <= budget) { Object.assign(q, tgt); budget -= need; s.i++; }
      else { const f = budget/need; for (const k in tgt) q[k] += (tgt[k]-q[k])*f; budget = 0; }
    }
    if (s.i >= s.points.length) current = null;
  }
}
function linePoints(from, to, pitch, n=24) {
  const pts = [];
  for (let i=1;i<=n;i++) {
    const p = from.clone().lerp(to, i/n);
    const sol = ik(p.x, p.y, p.z, pitch); if (!sol) return null;
    pts.push(sol);
  }
  return pts;
}
function doStop(reason) {
  stopped = true; queue = []; current = null; person.leanTo = 0; person.open = 0;
  setStatus(T("stoppedWord"));
  sys(reason || "Stopped.");
  stopBtn.textContent = T("go");
}
function resume() { stopped = false; stopBtn.textContent = T("stop"); setStatus(T("idle")); }

function gripFor(width) {                                  // grip angle at which the pads touch something this wide
  const r = Math.max(0, width/2 - .5), i = Math.max(1, GRIP_R.findIndex(p => p[1] >= r)), a = GRIP_R[i-1], b = GRIP_R[i];
  return r >= OPEN_MM/2 ? WIDE : a[0] + (b[0]-a[0])*(r-a[1])/(b[1]-a[1]);
}
const at = (r, z, yaw) => new THREE.Vector3(r*Math.cos(yaw*D2R), r*Math.sin(yaw*D2R), z);
// Pulled in close and high: the hand turns on the spot like this, clear of the table and of the person.
const _tuck = {};
function tuck(pitch=0) {
  if (!_tuck[pitch]) search: for (const r of [265,285,305,325]) for (const z of [410,430,390,370,350,330]) { const s = ik(r, 0, z, pitch); if (s) { _tuck[pitch] = { shoulder:s.shoulder, elbow:s.elbow, wrist:s.wrist }; break search; } }
  return Object.assign({}, _tuck[pitch]);
}
const READY = Object.assign({ yaw:0, roll:0 }, tuck(25));         // camera looks down over the table
const pitchNow = () => q.shoulder + q.elbow + q.wrist;
const roundTo = v => Math.round(v);

// How close any part of the hand, forearm or held object would be to the person (mm), for joint angles p
function gapToPerson(p) {
  if (!person.pts.length) return 1e9;
  const a1 = p.shoulder*D2R, a2 = (p.shoulder+p.elbow+90)*D2R, a3 = (p.shoulder+p.elbow+p.wrist)*D2R, cy = Math.cos(p.yaw*D2R), sy = Math.sin(p.yaw*D2R);
  const e = [L1*Math.sin(a1), SH_Z+L1*Math.cos(a1)], w = [e[0]+L2*Math.sin(a2), e[1]+L2*Math.cos(a2)], fx = Math.cos(a3), fz = -Math.sin(a3);
  const P = []; const add = (r, z, s, rad) => P.push([r*cy - s*sy, r*sy + s*cy, z, rad]);
  add(e[0], e[1], 0, 62); add((e[0]+w[0])/2, (e[1]+w[1])/2, 0, 55); add(w[0], w[1], 0, 45);
  const hand = (l, s, n, rad) => { const c = Math.cos(p.roll*D2R), d = Math.sin(p.roll*D2R), S = s*c, N = s*d + n; add(w[0]+l*fx+N*fz*-1, w[1]+l*fz+N*fx, S, rad); };
  for (const l of [100,140,175,210,234]) for (const s of [-60,0,60]) for (const n of [-24,18]) hand(l, s, n, 14);
  hand(125, 0, 95, 20);                                  // camera pod
  if (holding) { const o = holding, bx = w[0]+TOOL*fx, bz = w[1]+TOOL*fz; add(bx + o.tip[0]-o.grip[0], bz + o.tip[1]-o.grip[1], 0, 0); add(bx, bz + (o.lift ? 0 : -o.grip[1]), 0, 0); }
  let best = 1e9;
  for (const [x,y,z,r] of P) for (const v of person.pts) { const d = Math.hypot(x-v[0], y-v[1], z-v[2]) - r; if (d < best) best = d; }
  return best;
}
function pathClear(to, from=q) {
  for (let i=1;i<=12;i++) { const p = Object.assign({}, from); for (const k in to) p[k] = from[k] + (to[k]-from[k])*i/12; if (gapToPerson(p) < KEEP-2) return false; }
  return true;
}

// ---------- Tasks ----------
let refused = false;                                     // true when the last command could not be done
const no = s => { refused = true; return s; };
const TOO_CLOSE = "That would bring me too close to you, so I'll stay where I am.";
function findObj(text) {
  const t = plain(text); let best = null, bestLen = 0;
  for (const o of OBJECTS) for (const w of o.words) if (w.length > bestLen && new RegExp("\\b" + w + "\\b").test(t)) { best = o; bestLen = w.length; }
  return best;
}
const bearing = o => Math.atan2(o.place[1], o.place[0])/D2R;
function whereIs(o) { const b = bearing(o); return Math.abs(b) <= 20 ? "in front of me" : b > 100 || b < -100 ? "behind me" : b > 0 ? "on my left" : "on my right"; }
// Kimmy only knows what his wrist camera has seen.
const _v = new THREE.Vector3();
function lookNow() {
  for (const o of OBJECTS) {
    if (o === holding) { o.seen = true; continue; }
    o.mesh.getWorldPosition(_v); _v.z += o.h/2; const d = _v.distanceTo(eyeCam.position); _v.project(eyeCam);
    o.inView = Math.abs(_v.x) < .86 && Math.abs(_v.y) < .92 && _v.z < 1 && d < 800; if (o.inView) o.seen = true;
  }
}
function toTuck(pitch, yaw, label) {                     // pull in first, then turn: never swings a stretched arm
  moveJ(Object.assign({}, tuck(pitchNow() > -20 && holding ? holding.pitch : pitch)), label);
  moveJ(Object.assign({ yaw }, tuck(pitch)), label);
}
function gripPlan(o) {
  const yaw = bearing(o), r = Math.hypot(o.place[0], o.place[1]) + o.grip[0], z = o.grip[1], c = Math.cos(o.pitch*D2R), s = Math.sin(o.pitch*D2R);
  const grasp = at(r, z, yaw), pre = at(r-75*c, z+75*s, yaw), up = at(r-10, z+110, yaw);
  const inL = linePoints(pre, grasp, o.pitch, 14), upL = linePoints(grasp, up, o.pitch, 14), dn = linePoints(up, grasp, o.pitch, 14), out = linePoints(grasp, pre, o.pitch, 14), sPre = ik(pre.x, pre.y, pre.z, o.pitch), sUp = ik(up.x, up.y, up.z, o.pitch);
  return inL && upL && dn && out && sPre && sUp ? { yaw, inL, upL, dn, out, sPre, sUp } : null;
}
const openFor = o => gripFor(o.open || OPEN_MM + 2);
function taskFetch(o) {
  if (holding === o) return no(`I'm already holding the ${o.key}.`);
  if (holding) { const h = holding; taskPutBack(); call(() => { const r = taskFetch(o); if (!r.startsWith("Getting")) bot(tr(r, lang)); }); return `I'll put the ${h.key} back first. Getting the ${o.key} next.`; }
  if (!o.seen) { search(o, () => { const r = taskFetch(o); if (!r.startsWith("Getting")) bot(tr(r, lang)); }); return `I can't see the ${o.key} from here. I'll turn around and look.`; }
  const g = gripPlan(o); if (!g) return no(`I can't reach the ${o.key} from here.`);
  toTuck(o.pitch, g.yaw, `Turning to the ${o.key}`);
  moveJ({ grip:openFor(o), roll:o.roll }, `Opening`);
  moveJ(g.sPre, `Going to the ${o.key}`);
  moveL(g.inL, `Reaching in`);
  moveJ({ grip:gripFor(o.hold || o.width) }, `Gripping`);
  call(() => { J.roll.userData.inner.attach(o.mesh); holding = o; });
  moveL(g.upL, `Lifting`);
  moveJ(tuck(o.pitch), `Holding it close`);
  call(() => setStatus("Holding the " + o.key));
  return `Getting the ${o.key}.`;
}
function search(o, then) {
  toTuck(25, 0, "Looking for the " + o.key);
  moveJ({ yaw:158 }, "Looking for the " + o.key, { until:() => o.inView, slow:false });
  call(() => { if (o.seen) { setStatus("Found it"); bot(tr(`Found the ${o.key}. It's ${whereIs(o)}.`, lang)); if (then) then(); } else { bot(tr(`I looked all around the table, but I can't find the ${o.key}.`, lang)); toTuck(25, 0, "Turning back"); } });
}
const seenList = () => OBJECTS.filter(o => o.seen && o !== holding);
const listOf = a => a.map(o => "the " + o.key).join(", ").replace(/, ([^,]*)$/, " and $1");
function taskAround() {                                   // "turn around and look": the whole table, camera view big
  if (!bigCam) toggleView();
  const p = holding ? holding.pitch : 25;
  toTuck(p, 0, "Looking around"); moveJ({ yaw:158 }, "Looking behind me");
  call(() => { const b = OBJECTS.filter(o => o !== holding && whereIs(o) === "behind me" && o.seen); bot(tr(b.length ? `Behind me I see ${listOf(b)}.` : "There is nothing behind me.", lang)); });
  wait(4); moveJ({ yaw:0 }, "Turning back"); call(() => { if (bigCam) toggleView(); setStatus(T("idle")); });
  return "I'll turn around and look.";
}
function taskSee() { const s = seenList(); return s.length ? `I can see ${listOf(s)}. I haven't seen the rest of the table yet.`.replace(s.length + (holding ? 1 : 0) === OBJECTS.length ? / I haven't.*$/ : /$^/, "") : "I don't see anything on the table yet."; }
function taskWhere(o) {
  if (holding === o) return `I'm holding the ${o.key}.`;
  if (o.seen) return `The ${o.key} is ${whereIs(o)}.`;
  search(o, () => { wait(1.5); toTuck(25, 0, "Turning back"); call(() => setStatus(T("idle"))); }); return `I can't see the ${o.key} from here. I'll turn around and look.`;
}
function offerPlan(o) {                                   // where the hand must be to hold the object's end KEEP away from the person
  const c = Math.cos(o.pitch*D2R), rP = Math.hypot(MARKER.x, MARKER.y), hand = o.give === "hand";
  const r = (hand ? 395 : rP - KEEP - (o.back || 0)) - (o.tip[0]-o.grip[0]), z0 = MARKER.z - (o.tip[1]-o.grip[1]) - (o.key === "bowl" ? 45 : 0);
  for (const z of hand ? [200,220,240,260,280,300] : [z0]) for (const [back, rise] of [[70,0],[45,25],[30,50],[40,80],[25,70],[25,100],[12,40],[12,70],[0,30]]) {     // comes in level if it can, else a little from above
    const near = at(r, z, TO_PERSON), far = at(r-back, z+rise, TO_PERSON), inL = linePoints(far, near, o.pitch, 30), out = linePoints(near, far, o.pitch, 20), sFar = ik(far.x, far.y, far.z, o.pitch);
    if (inL && out && sFar && [sFar, ...inL].every(x => gapToPerson(Object.assign({}, q, { roll:o.roll }, x)) >= KEEP-1)) return { inL, out, sFar, z, back };
  }
  return null;
}
function taskMouth() {
  if (!holding) return no(`I'm not holding anything. Ask me to fetch something first.`);
  const o = holding, g = offerPlan(o); if (!g) return no(`I can't hold the ${o.key} out to you from here.`);
  if (o.offered) return `The ${o.key} is right in front of you.`;
  toTuck(o.pitch, TO_PERSON, `Bringing it toward you`);
  moveJ(g.sFar, `Bringing it toward you`);
  moveL(g.inL, o.give === "hand" ? "Within your reach" : "Slow zone: approaching");
  call(() => { o.offered = g; setStatus(o.give === "hand" ? `Holding the ${o.key} within your reach.` : `Holding it ${KEEP/10} cm from your mouth. Lean in when you like.`); if (o.give === "mouth") enjoy(o); });
  return o.give === "hand" ? `Bringing the ${o.key} to you. I'll keep it within your reach.` : `Bringing the ${o.key} to you. I'll go slowly and keep 6 cm away.`;
}
function enjoy(o) {                                       // the person closes the last gap; the arm stays still
  wait(.5); call(() => { person.leanTo = 1; person.open = o.eat === "sip" ? .12 : .75; }); wait(1.5);
  call(() => { person.open = o.eat === "sip" ? .1 : .2; }); wait(o.eat === "sip" ? 1.4 : .5);
  call(() => { person.leanTo = 0; person.open = 0; if (o.eat === "bite") person.chewUntil = performance.now() + 2800; });
}
function backOff() { person.leanTo = 0; person.open = 0; if (holding && holding.offered) { moveL(holding.offered.out, "Moving away from you"); holding.offered = null; } }
function taskPutBack() {
  if (!holding) return no(`I'm not holding anything.`);
  const o = holding, g = gripPlan(o); if (!g) return no(`I can't reach its place.`);
  backOff();
  toTuck(o.pitch, g.yaw, `Taking it back`);
  moveJ(g.sUp, `Taking it back`);
  moveL(g.dn, `Setting it down`);
  moveJ({ grip:openFor(o) }, `Letting go`);
  call(() => { setDown(o); holding = null; });
  moveL(g.out, `Backing off`);
  goReady();
  return `Putting the ${o.key} back.`;
}
function goReady() { toTuck(25, 0, "Going home"); moveJ({ roll:0, grip:REST }, "Going home"); call(() => setStatus(T("idle"))); }
function taskLook(o) {
  if (!o) { toTuck(holding ? holding.pitch : 25, 0, "Looking at the table"); call(() => { if (!bigCam) toggleView(); setStatus("Looking"); }); return "Looking at the table." + (noCam ? "" : " The camera view is now big."); }
  if (holding === o) return `I'm holding the ${o.key}.`;
  if (holding) return no(`My hand is full. Say "put it back" first.`);
  if (!o.seen) { search(o, () => taskLook(o)); return `I can't see the ${o.key} from here. I'll turn around and look.`; }
  const yaw = bearing(o), t = at(Math.hypot(...o.place)-185, o.h+175, yaw), s = ikAny(t.x, t.y, t.z, 25);
  if (!s || !pathClear(s, Object.assign({}, q, tuck(25), { yaw }))) return no(`I can't get a good view of that.`);
  toTuck(25, yaw, `Looking at the ${o.key}`); moveJ(s, `Looking at the ${o.key}`);
  call(() => { setStatus("Looking"); if (!bigCam) toggleView(); });
  return `Looking at the ${o.key}.` + (noCam ? "" : " The camera view is now big.");
}
function taskTurn(deg) {
  const t = Math.max(LIM.yaw[0], Math.min(LIM.yaw[1], q.yaw + deg));
  if (!pathClear({ yaw:t })) return no(TOO_CLOSE);
  if (holding) holding.offered = null;
  moveJ({ yaw:t }, `Turning`);
  return "Turning.";
}
function taskShift(dx, dy, dz) {
  const p = tcpWorld(), low = holding ? holding.grip[1] : 42;
  // shift in the arm's own frame: forward = away from base along yaw
  const c = Math.cos(q.yaw*D2R), s = Math.sin(q.yaw*D2R);
  const to = new THREE.Vector3(p.x + dx*c - dy*s, p.y + dx*s + dy*c, Math.max(low, p.z + dz));
  const pts = linePoints(p, to, pitchNow(), 16);
  if (!pts) return no(`That's outside what I can reach.`);
  if (pts.some(x => gapToPerson(Object.assign({}, q, x)) < KEEP-2)) return no(TOO_CLOSE);
  if (holding) holding.offered = null;
  moveL(pts, `Moving`);
  return `Moving.`;
}
function taskHome() {
  if (holding) return no(`I'm holding the ${holding.key}. Say "put it back" first.`);
  goReady(); return `Going home.`;
}
function taskGrip(open) {
  if (open && holding) {      // never drops things: sets them down in their own place
    return taskPutBack();
  }
  if (!open && holding) return `I'm holding the ${holding.key}.`;
  moveJ({ grip: open ? WIDE : 0 }, open ? "Opening" : "Closing"); return open ? "Opening the gripper." : "Closing the gripper.";
}

// ---------- Language ----------
// Strong stop words stop anywhere; "para" (pt) and "wait" are everyday words too, so only in a short sentence or first.
const STOP_RE = /\b(stop|halt|freeze|pare|parar|stopp|wacht)\b/i;
function plain(s) { return (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z' ]/g, " ").replace(/\s+/g, " ").trim(); }
// His name, also the way speech recognition tends to spell it; the odd ones only after a greeting.
const WAKE_RE = /\b(?:(?:hey|hi|he|ok|okay|hallo|hoi|ol[aá]|oi)[\s,]+(?:kim\w*|quim\w*|quinh?[oa]|kin[oy]|kiwi|kemi|chimi|jimm?[yi]e?|timm?[yi]e?)|\w{0,4}kimm?(?:y|i|ie|ey|e|im|mie)?|quimm?[iy]|hoichemie|o\s?la\s?[qk]u?im\w*)\b[\s,!.?]*/i;
function isStop(text) {
  if (STOP_RE.test(text)) return true;
  const w = plain(text.replace(WAKE_RE, " ")).replace(/\bpara (?=(mim|que|onde|quem|quando|si|nos|ela|ele)\b)/g, " ").split(" ").filter(Boolean);      // "para mim" is "for me"
  return w.length > 0 && (/^(para|wait)$/.test(w[0]) || (w.length <= 3 && w.some(x => x === "para" || x === "wait")));
}
const HINTS = {
  nl: "appel banaan kom aardbeien bril achter kijk waar zie staat zet rond honger dorst pak haal geef breng de het een mijn mij alsjeblieft kun je wil graag beker glas fles dank bedankt hoe gaat wie ben jij ik wat terug klaar doos is in van en niet welke wanneer waarom vandaag morgen weer voor je dat vertel hou voel".split(" "),
  pt: "maca tigela morangos oculos agua atras olha onde ves mesa fome sede volta mim traz traga trazer buscar me o um uma meu minha por favor copo garrafa obrigado obrigada podes pode quero como estas esta a quem es eu que caixa lugar acabei de do da dos das no na em e os as qual quais quando porque quanto nao sim hoje amanha tempo faz para com voce tu sinto conta gosto foi sao tem".split(" "),
  en: "apple bowl strawberries glasses behind look where see around hungry thirsty put turn there get bring me the a my please can you could cup glass bottle thanks thank how are who what is i want your name box back of in and to do does did was tell when why which weather today tomorrow not it that feel about".split(" "),
};
let lang = "en";
function guessLang(text) {
  const w = new Set(plain(text).split(" "));
  const sc = {}; for (const k in HINTS) sc[k] = HINTS[k].filter(x => w.has(x)).length;
  const best = Object.keys(sc).sort((a, b) => sc[b] - sc[a])[0];
  return sc[best] - sc[lang] >= (w.size > 4 ? 2 : 1) ? best : lang;       // in a longer sentence one small word that two languages share proves nothing
}
const { LINES, tr, clipId, SPLIT } = KIMMY_SPEECH;
// Asking for something on the table. Whatever these rules miss goes to the AI, which can only talk, so they must know many ways to ask.
const TAKE = /\b(fetch|get|grab|pick|take|go for|pak|pakken|pegar|pega|pegas|pegue|apanha\w*|apanhe|agarr\w*)\b/;                               // he gets it and brings it; "pick up" and "grab" without "me": he only picks it up
const GIVE = /\b(pass|give|hand|bring|reach|deliver|send|want|need|i'd (like|love)|would (like|love)|fancy|(can|could|may|let) (i|me) have|(how|what) about|to me|haal|halen|geef|geven|aangeven|breng|brengen|aanreiken|reik|wil|mag|nodig|graag|lust|gepakt|gehaald|gebracht|naar mij|traz\w*|trag\w*|trouxe\w*|buscar|busca|quer|quero|queria|passa|passe|passar|preciso|precisava|gostava|gostaria|leva|leve|levar|entreg\w*|alcanc\w*|dar|da me|de me|pode ser)\b/;
const REFUSE = /\b(do not|don't|never|no longer) (\w+ )?(want|need|get|fetch|bring|grab|take|pick|give|like|touch)\b|\bno more\b|\b(niet|geen)\b|\b(nao|nunca) (me |lhe |o |a )?(quero|queria|preciso|trag\w*|busques?|apanhes?|pegues?|agarres?|des|de|mexas?|gosto)\b/;
const ABOUT = /^((what|how)(?! about)|which|who|when|is|does|did you know|do you (know|like)|are (?!you)|tell|explain|wat|welke|hoeveel|hoe|wie|wanneer|vertel|is|zijn|weet je|hou je|qual|quais|quantos?|quantas?|como|quem|quando|o que|que cor|conta|fala|sabes|sabe|gostas?)\b|\b(take a look|to know|talk about|speak about|weten|praten over|falar (de|da|do|sobre)|saber)\b/;      // a question about it, not a request for it
const NUDGE = /\bwhy (don't|do not|didn't) you\b|\b(waarom|kun je|kan je|wil je)\b.*\bniet\b|\bnog (steeds )?(niet|geen)\b|\bporque (e que )?nao\b/;                    // "why don't you get it?": that is asking, too
const SMALL = new Set("a an the my some that this one and or yes yeah please now then ok okay so just well um uh er red blue green yellow kimmy ja de het een mijn die dat dan maar even en alsjeblieft graag nu rode blauwe groene sim o os as um uma meu minha esse essa aquele aquela e entao agora por favor se faz vermelho azul verde de com".split(" "));
const IT = new RegExp("^((yes|yeah|sure|ok|okay|please|well|so|then|now|and|just|go|can you|could you|will you|would you|why don't you|you can|i said|ja|dan|nu|kun je|kan je|wil je|ga|sim|entao|vai|va|agora|pode|podes|por favor) )*"
  + "((get|fetch|bring|grab|take|give|pick|do) (me |to me )?(it|that|this|them|one)( up)?|go( and)? (get|fetch) (it|that|them|one)|go ahead( and)? (get|bring|do) it"
  + "|(pak|haal|breng|geef|doe|pakken|halen)( me)?( (hem|het|die|dat|ze))?|(hem|het|die|dat|ze) (maar |even |nu )*(pakken|halen|brengen|geven|doen)|doe (het|dat)"
  + "|(traz|traga|trazer|tras|pega|pegue|pegar|apanha|apanhe|apanhar|agarra|busca|buscar|ir buscar|faz|faca|fazer|da|passa)( (me|lo|la|mo|ma|o|a|isso|ele|ela|esse|essa|la))*|vai la|va la)"
  + "( (to me|for me|now|then|please|maar|even|nu|dan|graag|voor me|voor mij|naar mij|alsjeblieft|agora|entao|la|ca|por favor|para mim))*$");
// His dictionary: speech recognition sometimes misses the words that he needs most. A long word that is one letter off one of his things is that thing;
// the rest are slips that turned up in tests. All on the device, and what he made of it is shown in the chat.
const SLIPS = [[/^(bak|pakt|pakte)(?= )/i, "pak"], [/^(zet het)( maar)? (toe|toen|door|through|terecht)(?=[.,!?]|$)/i, "$1$2 terug"], [/^(pune|punha|ponha|p[oô]r|one) no (lugar|garfo)\b/i, "põe no lugar"]];
const REAL = new Set(["battle", "banaal", "canela"]);     // words of their own
function oneOff(a, b) {                                  // the same but for one letter: changed, missing or extra
  if (a[0] !== b[0] || Math.abs(a.length - b.length) > 1) return false;
  let i = 0, j = 0; while (i < a.length && a[i] === b[i]) i++; while (j < Math.min(a.length, b.length) - i && a.at(-1 - j) === b.at(-1 - j)) j++;
  return Math.max(a.length, b.length) - i - j === 1;
}
function mend(t) {
  const known = OBJECTS.flatMap(o => o.words).filter(w => w.length > 5 && !w.includes(" "));
  t = t.replace(/[\p{L}]{5,}/gu, w => { const p = plain(w); return known.includes(p) || REAL.has(p) || findObj(p) ? w : known.find(k => oneOff(p, k)) || w; });
  return SLIPS.reduce((x, [re, to]) => x.replace(re, to), t);
}
let topic = null;                                        // the one thing on the table that was named last: "it"
function named(t) {                                      // everything on the table that is in this text
  t = plain(t); return OBJECTS.filter(o => o.words.some(w => new RegExp("\\b" + w + "\\b").test(t)));
}
function mention(t) { const n = named(t); if (n.length === 1) topic = { o:n[0], at:Date.now() }; else if (n.length > 1) topic = null; }
const theTopic = () => topic && Date.now() - topic.at < 60000 ? topic.o : null;
function localParse(text) {
  const t = plain(text);
  const num = (text.match(/-?\d+(\.\d+)?/) || [])[0];   // plain() drops digits, so read numbers from the raw text
  const n = num ? parseFloat(num) : null;
  const o = findObj(t);
  const behind = /\b(behind you|behind|turn around|turn round|look around|look round|achter je|achter|omdraaien|draai je om|draai om|kijk rond|kijk om|atras|vira te|vire se|a tua volta|a sua volta|olha a volta)\b/.test(t);
  const refuse = REFUSE.test(t) && !NUDGE.test(t), take = !refuse && TAKE.test(t), give = !refuse && GIVE.test(t), WANT = { test:() => take || give };
  const bring = x => x === holding ? [{ do:"mouth" }] : [{ do:"fetch", object:x.key }, { do:"mouth" }];
  if (!o && IT.test(t)) { const x = theTopic(); if (x) return bring(x); if (!holding) return [{ do:"which" }]; }
  if (behind && !o && !WANT.test(t)) return [{ do:"look_around" }];
  if (/\b(what (do|can) you see|what is on the table|what's on the table|what else is there|wat zie je|wat staat er|wat ligt er|o que ves|o que ve|que e que (tu |voce )?(ves|ve)|o que ha na mesa|o que esta na mesa)\b/.test(t)) return [{ do:"see" }];
  if (o && !WANT.test(t) && (behind || /\b(where|find|waar|zoek|vind|onde|procura|encontra)\b/.test(t))) return [{ do:"find", object:o.key }];
  if (/\b(put|place|set)\b.*\b(back|down)\b|\bput it back\b|\bdevolve|terug|\bno lugar\b|\bpousa\b|\bacabei\b|\bklaar\b|\bi'?m done\b/.test(t) || (holding && /\b(thanks|thank you|obrigad[oa]|bedankt|dank je)\b/.test(t) && !/\b(fine|good|well|great|goed|prima|bem)\b/.test(t))) return [{ do:"put_back" }];
  if (o && !refuse && !ABOUT.test(t)) {
    const other = named(text).reduce((x, k) => k.words.reduce((y, w) => y.replace(new RegExp("\\b" + w + "\\b", "g"), " "), x), t).split(" ").filter(w => w && !SMALL.has(w));
    if (give || !other.length || take && !/\b(pick|grab|lift|hold)\b/.test(t)) return bring(o);      // "the banana, please" and "get the banana" are asking for it, too
    if (take) return /\b(me|my|mouth|drink|eat)\b/.test(t) ? bring(o) : [{ do:"fetch", object:o.key }];      // "pick up the banana": only that
  }
  if (o && (refuse || ABOUT.test(t))) return /\btake a look\b|^(look|show)\b/.test(t) ? [{ do:"look", object:o.key }] : null;
  if (/\b(mouth|drink|to me|my face|bring)\b/.test(t) && (holding || !/\bdrink\b/.test(t))) return [{ do:"mouth" }];
  if (/\b(look|see|show|watch|camera)\b/.test(t)) return [{ do:"look", object:o ? o.key : null }];
  if (/\bhome\b|\brest\b|\bpark\b/.test(t)) return [{ do:"home" }];
  if (/\bopen\b/.test(t)) return [{ do:"open" }];
  if (/\b(close|grip|squeeze)\b/.test(t) && !o) return [{ do:"close" }];
  if (/\b(turn|rotate)\b/.test(t) && /\bleft\b/.test(t)) return [{ do:"turn", deg: n ?? 20 }];
  if (/\b(turn|rotate)\b/.test(t) && /\bright\b/.test(t)) return [{ do:"turn", deg: -(n ?? 20) }];
  const moveTalk = /\b(move|go|lift|raise|lower|higher)\b/.test(t) || /^(up|down|forward|further|back|backward)\b/.test(t) || n !== null;
  if (!moveTalk) return null;
  if (/\bup\b/.test(t)) return [{ do:"move", dz: n ?? 40 }];
  if (/\bdown\b/.test(t)) return [{ do:"move", dz: -(n ?? 40) }];
  if (/\b(forward|further|closer to the table)\b/.test(t)) return [{ do:"move", dx: n ?? 40 }];
  if (/\b(back|backward|nearer)\b/.test(t)) return [{ do:"move", dx: -(n ?? 40) }];
  return null;
}
const ALLOWED = new Set(["fetch","mouth","put_back","look","open","close","home","turn","move","call","look_around","see","find"]);
function runCommands(cmds) {
  refused = false;
  const move = cmds.some(c => c && !["call","see"].includes(c.do));
  if (move && busy()) {                                  // finish the current job first
    if (cmds.some(c => c && c.do === "put_back") && holding && holding.offered && person.leanTo) { /* they are drinking: wait for them */ }
    call(() => { const r = doCommands(cmds); if (refused || r.some(x => !/^(Getting|Bringing|Putting)/.test(x))) bot(tr(r.join(" "), lang)); });
    return ["Sure, right after this."];
  }
  return doCommands(cmds);
}
function doCommands(cmds) {
  const replies = []; let fetching = null;
  for (const c of cmds) {
    if (!c || !ALLOWED.has(c.do)) continue;
    const o = c.object ? OBJECTS.find(x => x.key === c.object) || findObj(String(c.object)) : null;
    if (c.do === "fetch") { if (o && o === holding) { fetching = null; continue; } replies.push(o ? taskFetch(o) : no("Which object?")); if (o && !refused) fetching = o; }
    if (c.do === "mouth") {
      if (fetching) {   // the fetch above is still queued: plan the approach once the object is in the gripper
        const f = fetching; call(() => { if (holding === f) { const r = taskMouth(); if (!r.startsWith("Bringing")) bot(tr(r, lang)); } });
        if (f.seen) replies.push(`Bringing the ${f.key} to you. ` + (f.give === "hand" ? "I'll keep it within your reach." : "I'll go slowly and keep 6 cm away."));
      } else if (!refused) replies.push(taskMouth());
    }
    if (c.do === "put_back") replies.push(taskPutBack());
    if (c.do === "look") replies.push(taskLook(o));
    if (c.do === "look_around") replies.push(taskAround());
    if (c.do === "see") replies.push(taskSee());
    if (c.do === "find") replies.push(o ? taskWhere(o) : taskSee());
    if (c.do === "open") replies.push(taskGrip(true));
    if (c.do === "close") replies.push(taskGrip(false));
    if (c.do === "home") replies.push(taskHome());
    if (c.do === "turn") replies.push(taskTurn(Math.max(-90, Math.min(90, Number(c.deg) || 0))));
    if (c.do === "move") replies.push(taskShift(clampMM(c.dx), clampMM(c.dy), clampMM(c.dz)));
    if (c.do === "call") { const who = c.who === "carer" ? "carer" : "family"; sys(T("call")); replies.push(who === "carer" ? "I'm calling a carer for you." : "I'm ringing Ana for you now."); }
  }
  return replies;
}
function clampMM(v) { v = Number(v) || 0; return Math.max(-150, Math.min(150, v)); }

// ---------- Chat ----------
// Three ways to answer, in this order: clear commands (fixed word rules), simple chat (fixed word rules), and, when the
// site's chat service is switched on and the visitor said yes to it, an AI for everything else. On robotonic.eu that is Claude, which
// only picks from the recorded lines in speech.js and the checked arm commands. In the free app (app/) it is an open model that
// writes its own short answers ("open") and can look up the weather; it can't move the arm.
const CHAT = [
  // safety first
  [/\b(kill myself|suicide|suicidal|end my life|want to die|don't want to live|hurt myself|zelfmoord|dood wil|wil dood|wil niet meer leven|niet meer leven|mezelf pijn|suicidio|matar me|quero morrer|nao quero viver|fazer me mal)\b/, "crisis"],
  [/\b(emergency|ambulance|heart attack|can't breathe|112|999|911|noodgeval|hartaanval|krijg geen lucht|emergencia|ambulancia|ataque cardiaco|nao consigo respirar)\b/, "emergency"],
  [/\b(in pain|hurts|pijn|dores|doi me|dor)\b/, "pain"],
  [/\b(how many pills|which pills|dose|dosage|hoeveel pillen|welke pillen|quantos comprimidos|que comprimidos)\b/, "medicine"],
  [/\b(are you (a )?(real|human|person|alive)|ben je (een )?(mens|echt)|es (um )?humano|es uma pessoa|es real|e real|e humano)\b/, "robot"],
  [/\b(do you love me|do you like me|are you my friend|hou je van mij|gostas de mim|gosta de mim|es meu amigo)\b/, "feelings"],
  [/\b(your name|who are you|wie ben (je|jij)|hoe heet je|quem es|quem e voce|como te chamas|como se chama)\b/, "who"],
  [/\b(who made you|who built you|robotonic|wie heeft je gemaakt|quem te fez|quem o fez)\b/, "maker"],
  [/\b(buy you|how much (do you cost|are you)|for sale|price|te koop|kopen|wat kost|hoeveel kost|comprar|quanto custas?|preco)\b/, "buy"],
  [/\b(record me|recording|privacy|my data|neem je op|gegevens|gravas|gravar|privacidade|dados)\b/, "privacy"],
  [/\b(are you safe|dangerous|ben je veilig|gevaarlijk|es seguro|e seguro|perigoso)\b/, "safe"],
  [/\b(languages?|talen|linguas|idiomas)\b/, "languages"],
  [/\b(messages?|berichten|bericht|mensagens?|recados?)\b/, "message"],
  [/\b(call|phone|ring|bel|bellen|ligar|liga|telefonar)\b.*\b(daughter|son|family|ana|dochter|zoon|familie|filha|filho|familia)\b|\b(call|bel|ligar) (her|haar|ela)\b/, null, [{ do:"call", who:"family" }]],
  [/\b(nurse|carer|caregiver|verpleeg\w*|verzorg\w*|enfermeir[oa]|cuidador[a]?)\b/, null, [{ do:"call", who:"carer" }]],
  [/\b(remember|onthoud|lembra te|lembre se)\b/, "no_memory"],
  [/\b(died|passed away|funeral|i miss|in hospital|overleden|begrafenis|ik mis|ziekenhuis|morreu|faleceu|saudades|no hospital)\b/, "sad"],
  [/\b(thirsty|sip|drink|dorst|drinken|sede|beber)\b/, "thirsty"],
  [/\b(hungry|snack|honger|trek|fome)\b/, "hungry"],
  [/\b(something sweet|dessert|iets lekkers|toetje|sobremesa|algo doce)\b/, "sweet"],
  [/\b(coffee|tea|koffie|thee|cafe|cha)\b/, "coffee"],
  [/\b(read|newspaper|book|lezen|krant|boek|ler|jornal|livro)\b/, "read"],
  [/\b(slept badly|didn't sleep|slecht geslapen|dormi mal)\b/, "slept_bad"],
  [/\b(tired|moe|cansad[oa])\b/, "tired"],
  [/\b(lonely|alone|eenzaam|alleen|sozinh[oa]|solidao)\b/, ["lonely", "lonely2"]],
  [/\b(bored|verveel|aborrecid[oa])\b/, "bored"],
  [/\b(worried|anxious|scared|bezorgd|bang|preocupad[oa]|medo)\b/, "worried"],
  [/\b(sad|down|not good|not great|feel bad|verdrietig|triste|em baixo)\b/, "sad"],
  [/\b(what can you do|help me|wat kun je|o que podes|o que sabes|o que pode fazer)\b/, "what_can"],
  [/\b(joke|grap|mop|piada|anedota)\b/, ["joke", "joke2"]],
  [/\b(sing|song|zing|liedje|songs|canta|cancao|cancoes)\b/, "song"],
  [/\b(music|muziek|musica)\b/, "music"],
  [/\b(football|soccer|voetbal|futebol)\b/, "football"],
  [/\b(weather|weer|que tempo|o tempo)\b/, "weather"],
  [/\b(what time|hoe laat|que horas)\b/, "time"],
  [/\b(christmas|new year|kerst|nieuwjaar|natal|ano novo)\b/, "christmas"],
  [/\b(birthday|jarig|verjaardag|faco anos|aniversario)\b/, "birthday"],
  [/\b(what'?s up|whats up|how is it going|hoe is het)\b/, "whats_up"],
  [/\b(how are you|hoe gaat het|alles goed|como estas|como esta|tudo bem)\b/, "fine_you"],
  [/\b(good night|goodnight|sleep well|welterusten|slaap lekker|boa noite)\b/, "good_night"],
  [/\b(bye|goodbye|doei|tot ziens|adeus|tchau|ate logo)\b/, "bye"],
  [/\b(do you know (a|any) stor(y|ies)|tell me (a story|something)|vertel (me )?(een|eens) (een )?verhaal|conta (me )?uma historia)\b/, ["joke", "joke2"]],
  [/\b(i love you|ik hou van je|amo te|adoro te)\b/, "feelings"],
  [/\b(where are you from|where do you live|waar kom je vandaan|waar woon je|de onde es|onde moras)\b/, "maker"],
  [/\b(ha ?ha|funny|grappig|engracad[oa])\b/, "laugh"],
  [/\b(good (boy|robot|job)|clever|smart|knap|slim van je|goed gedaan|muito bem|que esperto)\b/, "compliment"],
  [/\b((i ?'?a?m|i feel|doing|feeling) (very |really |quite |pretty |also )?(good|fine|great|well|okay)|(met mij )?gaat (het )?(heel |wel )?goed|(goed|prima) (dank|hoor)|(estou|muito) bem)\b/, "good_to_hear"],
  [/\b(thanks|thank you|bedankt|dank je|obrigad[oa])\b/, "welcome"],
  [/^(hello|hi|hey|hallo|hoi|ola|oi|bom dia|boa tarde|goedemorgen|goedemiddag|good morning|good afternoon)( |$)/, "hello"],
  [/\b(my (wife|husband|son|daughter|grandson|granddaughter|grandchildren|children|kids|brother|sister)|mijn (vrouw|man|zoon|dochter|kleinzoon|kleindochter|kleinkinderen|kinderen|broer|zus)|(o meu|a minha|os meus) (mulher|marido|filho|filha|neto|neta|netos|filhos|irmao|irma))\b/, "family"],
  [/\b(good|great|fine|well|goed|prima|bem|otimo)\b/, "good_day"],
];
const YES_RE = /^(yes|yeah|yep|sure|please|ok|okay|yes please|go ahead|ja|graag|ja graag|goed|sim|pode ser|pode|claro|por favor|sim por favor)$/;
const NO_RE = /^(no|nope|no thanks|no thank you|not now|nee|nee dank je|nee bedankt|nao|nao obrigado|nao obrigada|agora nao)$/;
const HEAVY = ["sad", "lonely", "lonely2", "worried", "slept_bad", "pain", "crisis", "emergency"];   // never followed by a cheerful line
const kind = ids => ids.some(id => HEAVY.includes(id)) ? ids.filter(id => HEAVY.includes(id) || id === "tell_more") : ids;
// No rule fits and there is no chat service: a fitting general answer is friendlier than "I didn't get that".
const smallTalk = p => p.split(" ").length < 2 ? "sorry"
  : /^(can|could|will|would) you |^(kun|kan|wil) (je|jij) |^(podes|pode|consegues|consegue) /.test(p) ? "cant_do"
  : /^(what|who|where|when|why|which|how|is|are|do|does|did|wat|wie|waar|wanneer|waarom|welke|hoe|is|zijn|heb|heeft|o que|quem|onde|quando|porque|qual|quais|como|quanto|quantos)\b/.test(p) ? "dont_know"
  : /^(i|i'm|i've|my|we|our|yesterday|today|tomorrow|last|ik|mijn|we|wij|gisteren|vandaag|morgen|eu|o meu|a minha|os meus|as minhas|nos|ontem|hoje|amanha|fui|estive|estou|tenho|gosto|vou|falei)\b/.test(p) && p.split(" ").length > 3 ? "tell_more" : "sorry";
const pick = a => Array.isArray(a) ? a[Math.floor(Math.random() * a.length)] : a;

let busyText = false, offer = null, offerAt = 0;
function line(id) { const L = LINES[id]; offer = L.offer || null; offerAt = Date.now(); bot(L[lang]); if (offer && offer[0].object) topic = { o:OBJECTS.find(o => o.key === offer[0].object), at:Date.now() }; }
function obey(cmds) { if (cmds[0].do === "which") return line("which"); const r = runCommands(cmds); bot(tr(r.join(" "), lang)); }

let chatOn = false, chatOpen = false, asked = 0;           // chatOn: the chat service is awake; chatOpen: it writes its own answers (and may still be waking up)
let aiOk = null;                                         // did the visitor agree that an AI service gets their words? null: not asked yet
const history = [];
function mayAskAI() {
  if (aiOk !== null) return aiOk;
  for (const k of ["aiH", "aiYes", "aiNo"]) $(k).textContent = T(k);
  $("aiP").textContent = T("aiP") + T("askChat"); $("ai").showModal(); $("aiH").tabIndex = -1; $("aiH").focus();      // no button is chosen beforehand
  return new Promise(res => { $("ai").onclose = () => { aiOk = $("ai").returnValue === "yes"; res(aiOk); }; });
}
for (const [id, v] of [["aiYes", "yes"], ["aiNo", "no"]]) $(id).addEventListener("click", () => $("ai").close(v));
// Subjects where an AI that writes its own answers does better than one recorded line.
const FOR_AI = ["weather", "time", "music", "football", "joke", "song", "good_day", "christmas", "birthday", "read", "coffee", "family", "sad", "bored", "worried", "whats_up", "languages"];
async function askAI(text) {
  if (!chatOn || asked >= 40) return null;     // a visit is long over by then; protects the monthly limit
  asked++;
  let slow; if (chatOpen) slow = setTimeout(async () => { const l = lang, t = LINES.thinking[l]; if (await clip(l, t) && busyText && !stopped) speakOut(t); }, 4500);   // so a longer wait isn't silent
  try {
    const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), chatOpen ? 25000 : 9000);
    const q = {
      text:text.slice(0, 300), lang, history:history.slice(-9, -1).map(h => ({ who:h.who, text:h.text.slice(0, 200) })),
      now:new Date().toLocaleString(REC_LANG[lang], { weekday:"long", day:"numeric", month:"long", year:"numeric", hour:"2-digit", minute:"2-digit", hour12:false }), zone:Intl.DateTimeFormat().resolvedOptions().timeZone,
      holding:holding ? holding.key : null, seen:OBJECTS.filter(o => o.seen && o !== holding).map(o => o.key) };
    const r = chatAsk ? null : await fetch("/api/kimmy", { method:"POST", signal:ctl.signal, headers:{ "content-type":"application/json" }, body:JSON.stringify(q) }), own = chatAsk && await chatAsk(q, ctl.signal);
    clearTimeout(t); if (chatAsk) return own;
    if (!r.ok) return null;
    const v = await r.json();
    if (v.off) { chatOn = false; showPrivacy(); return null; }
    return v;
  } catch (e) { return null; } finally { clearTimeout(slow); }
}

async function handle(text) {
  text = (text || "").trim(); if (!text) return;
  me(text); mention(text);
  if (isStop(text)) { offer = null; doStop(T("stoppedWord")); bot(tr("Stopped.", lang)); return; }   // stop: no name needed
  text = text.replace(WAKE_RE, " ").trim();
  lang = guessLang(text);
  if (!text) return line("yes");
  if (stopped) resume();
  const p = plain(text), raw = p + " " + (text.match(/\d+/g) || []).join(" ");
  const live = offer && Date.now() - offerAt < 40000 ? offer : null; offer = null;
  if (live && (YES_RE.test(p) || /^(yes|yeah|yep|sure|please|ja|graag|sim|claro|quero)\b/.test(p) && p.split(" ").length <= 5 && !named(p).length)) return obey(live);
  if (live && NO_RE.test(p)) return line("not_now");
  if (CHAT.slice(0, 4).some(([re]) => re.test(raw))) return line(CHAT.find(([re]) => re.test(raw))[1]);
  const local = localParse(text);
  if (local) return obey(local);
  const rule = CHAT.find(([re]) => re.test(raw));
  const simple = () => !rule ? line(smallTalk(p)) : rule[2] ? obey(rule[2]) : line(pick(rule[1]));
  const own = rule && (rule[2] || p.split(" ").length <= 5 && !(chatOpen && FOR_AI.includes([rule[1]].flat()[0])));   // short and clear: no need for an AI
  if (own || !chatOn) return simple();
  if (busyText) return;
  busyText = true;
  if (!await mayAskAI()) { busyText = false; return simple(); }
  setStatus(T("thinking"));
  const v = await askAI(text); busyText = false;
  if (stopped) return;
  setStatus(T("idle"));
  const ids = v && Array.isArray(v.lines) ? kind(v.lines.filter(id => LINES[id]).slice(0, 2)) : [];
  const cmds = v && Array.isArray(v.commands) ? v.commands : [];
  if (v && ["en", "nl", "pt"].includes(v.lang)) lang = v.lang;
  if (cmds.length) return obey(cmds);
  if (v && typeof v.say === "string" && v.say) { if (v.audio) withAnswer[lang + v.say] = v.audio; const b = bot(v.say); offered(v.say); if (v.next) sayOn(v, b, lang); return; }
  if (!ids.length) return simple();
  offer = ids.map(id => LINES[id].offer).find(Boolean) || null; offerAt = Date.now();
  bot(ids.map(id => LINES[id][lang]).join(" "));
}

// The AI can't move the arm. When it asks "Shall I bring you the banana?", the visitor's own yes does it, by the fixed rules above.
function offered(t) {
  mention(t); const n = named(t);
  if (n.length === 1 && /\?\s*$/.test(t) && /\b(bring|get|fetch|hand|pass|like|want|breng|brengen|pak|pakken|geven|wil|traga|traz|quer|deseja|busque)\b/.test(plain(t))) { offer = [{ do:"fetch", object:n[0].key }, { do:"mouth" }]; offerAt = Date.now(); }
}

async function sayOn(v, bubble, l) {                    // the rest of his answer comes sentence by sentence, while he says the first
  const mine = cut, said = history.at(-1); waiting++;
  for (let p; cut === mine && (p = await v.next()) && cut === mine;) {
    if (p.audio) withAnswer[l + p.say] = p.audio;
    bubble.append(" " + p.say); said.text += " " + p.say; offered(p.say); log.scrollTop = log.scrollHeight; speakOut(p.say, l);
  }
  waiting--; chain = chain.then(talked);
}

// ---------- Page ----------
const UI = {
  en:{ talk:"Talk to Kimmy", listening:"Listening… tap to end", wake:"Say “Hey Kimmy”… tap to end", speaking:"Kimmy is talking…", send:"Send", type:"Or type: can you get me the juice?", stop:"STOP", go:"Go on", idle:"Ready", thinking:"Thinking…", stoppedWord:"Kimmy stands still.", big:"See through his camera", small:"See the room", cam:"His camera", camOn:"Show his camera", camOff:"Hide his camera", room:"The room", you:"You",
    hint:"Kimmy is an AI, not a person: a robot arm in a simulation, with a computer-made voice. Try one of these:",
    chips:["Hey Kimmy, can you get me the glass?", "Can you bring me the banana?", "Where is the water bottle?", "Turn around and look behind you", "Put it back, please", "Can you get me my glasses?", "What do you see?", "Tell me a joke", "I feel a bit lonely today", "Any messages for me?"],
    aiH:"Before Kimmy answers", aiP:"Kimmy is an AI, not a person, and his voice is made by a computer. For open questions he needs your yes.", aiYes:"Yes, that's fine", aiNo:"No, keep it simple", askH:"Before you talk", opening:"Opening the microphone…", hearing:"I hear you…", again:"I didn't catch that. Please say it again.", earsOff:"I can't listen any more this month. Typing still works.", micLost:"I lost the microphone. Tap Talk to Kimmy to try again.", askOwn:"Kimmy is an AI with a computer-made voice, not a person. This page records each sentence you say. It goes through our web host to Google, which turns it into text. We don't keep your voice. Google says it keeps it for up to 55 days, only to check for misuse.",
    askP:"Kimmy is an AI with a computer-made voice, not a person. Your browser turns your voice into text. Depending on your browser, Google or Apple may do that on their servers. We never receive or keep your voice.", askLocal:"Kimmy is an AI with a computer-made voice, not a person. Your browser turns your voice into text on this device. We never receive or keep your voice.", askChat:" The text is then sent to Claude, an AI service in the United States, so Kimmy can answer. We don't store it. Please don't share private or medical details. Under 16? Ask a parent first. You can stop at any time.", askYes:"Use the microphone", askNo:"I'd rather type",
    typeChat:"What you say or type here goes to an AI service (Claude) so Kimmy can answer. We don't store it. ", noMic:"This browser can't listen. Typing works, or open this page in Chrome, Edge or Safari.", denied:"The microphone is blocked for this page. Allow it in your browser's settings, or type instead.", noSound:"No sound? Turn the volume up, then tap here.", call:"(Simulation: the real arm would now ring someone. Nobody is being called.)", help:"Real help: call 112, or find a helpline at findahelpline.com." },
  nl:{ talk:"Praat met Kimmy", listening:"Ik luister… tik om te eindigen", wake:"Zeg “Hé Kimmy”… tik om te eindigen", speaking:"Kimmy praat…", send:"Stuur", type:"Of typ: kun je mijn sap pakken?", stop:"STOP", go:"Ga verder", idle:"Klaar", thinking:"Even denken…", stoppedWord:"Kimmy staat stil.", big:"Kijk door zijn camera", small:"Bekijk de kamer", cam:"Zijn camera", camOn:"Toon zijn camera", camOff:"Verberg zijn camera", room:"De kamer", you:"Jij",
    hint:"Kimmy is een AI, geen mens: een robotarm in een simulatie, met een computerstem. Probeer een van deze:",
    chips:["Hé Kimmy, kun je mijn glas pakken?", "Breng me de banaan", "Waar is de waterfles?", "Draai je om en kijk achter je", "Zet het maar terug", "Kun je mijn bril pakken?", "Wat zie je?", "Vertel een grap", "Ik voel me een beetje eenzaam", "Heb ik berichten?"],
    aiH:"Voordat Kimmy antwoordt", aiP:"Kimmy is een AI, geen mens, en zijn stem komt uit een computer. Voor open vragen heeft hij je toestemming nodig.", aiYes:"Ja, dat is goed", aiNo:"Nee, houd het simpel", askH:"Voordat je praat", opening:"De microfoon gaat aan…", hearing:"Ik hoor je…", again:"Dat verstond ik niet. Zeg het nog eens.", earsOff:"Ik kan deze maand niet meer luisteren. Typen werkt nog wel.", micLost:"Ik ben de microfoon kwijt. Tik op Praat met Kimmy om het opnieuw te proberen.", askOwn:"Kimmy is een AI met een computerstem, geen mens. Deze pagina neemt elke zin op die je zegt. Die gaat via onze webhost naar Google, die er tekst van maakt. Wij bewaren je stem niet. Google zegt de opname hooguit 55 dagen te bewaren, alleen om misbruik op te sporen.",
    askP:"Kimmy is een AI met een computerstem, geen mens. Je browser zet je stem om in tekst. Afhankelijk van je browser gebeurt dat bij Google of Apple. Wij ontvangen of bewaren je stem nooit.", askLocal:"Kimmy is een AI met een computerstem, geen mens. Je browser zet je stem op dit apparaat om in tekst. Wij ontvangen of bewaren je stem nooit.", askChat:" De tekst gaat daarna naar Claude, een AI-dienst in de Verenigde Staten, zodat Kimmy kan antwoorden. Wij slaan die niet op. Deel geen privé- of medische gegevens. Jonger dan 16? Vraag het eerst aan je ouders. Je kunt altijd stoppen.", askYes:"Gebruik de microfoon", askNo:"Ik typ liever",
    typeChat:"Wat je hier zegt of typt gaat naar een AI-dienst (Claude) zodat Kimmy kan antwoorden. Wij slaan het niet op. ", noMic:"Deze browser kan niet luisteren. Typen werkt, of open deze pagina in Chrome, Edge of Safari.", denied:"De microfoon is geblokkeerd voor deze pagina. Sta hem toe in je browser, of typ.", noSound:"Geen geluid? Zet het volume hoger en tik hier.", call:"(Simulatie: de echte arm zou nu iemand bellen. Er wordt niemand gebeld.)", help:"Echte hulp: bel 112, of praat met 113 (0800-0113, 113.nl)." },
  pt:{ talk:"Falar com o Kimmy", listening:"A ouvir… toque para terminar", wake:"Diga “Olá Kimmy”… toque para terminar", speaking:"O Kimmy está a falar…", send:"Enviar", type:"Ou escreva: pode trazer-me o sumo?", stop:"PARAR", go:"Continuar", idle:"Pronto", thinking:"A pensar…", stoppedWord:"O Kimmy está quieto.", big:"Ver pela câmara dele", small:"Ver a sala", cam:"A câmara dele", camOn:"Mostrar a câmara dele", camOff:"Esconder a câmara dele", room:"A sala", you:"Você",
    hint:"O Kimmy é uma IA, não uma pessoa: um braço robótico numa simulação, com voz de computador. Experimente:",
    chips:["Olá Kimmy, pode trazer-me o copo?", "Traga-me a banana, por favor", "Onde está a garrafa de água?", "Vire-se e olhe para trás", "Pode pôr no lugar", "Traga-me os óculos", "O que vê?", "Conte uma piada", "Hoje sinto-me um pouco sozinho", "Tenho mensagens?"],
    aiH:"Antes de o Kimmy responder", aiP:"O Kimmy é uma IA, não uma pessoa, e a voz dele é feita por um computador. Para perguntas abertas, precisa da sua autorização.", aiYes:"Sim, pode ser", aiNo:"Não, só o simples", askH:"Antes de falar", opening:"A ligar o microfone…", hearing:"Estou a ouvi-lo…", again:"Não percebi. Diga outra vez, por favor.", earsOff:"Este mês já não consigo ouvir mais. Pode continuar a escrever.", micLost:"Perdi o microfone. Toque em Falar com o Kimmy para tentar de novo.", askOwn:"O Kimmy é uma IA com voz de computador, não uma pessoa. Esta página grava cada frase que diz. A gravação passa pelo nosso alojamento web até à Google, que a transforma em texto. Nós não guardamos a sua voz. A Google diz que a guarda até 55 dias, só para detetar abusos.",
    askP:"O Kimmy é uma IA com voz de computador, não uma pessoa. O seu navegador transforma a voz em texto. Consoante o navegador, isso pode ser feito nos servidores da Google ou da Apple. Nós nunca recebemos nem guardamos a sua voz.", askLocal:"O Kimmy é uma IA com voz de computador, não uma pessoa. O seu navegador transforma a voz em texto neste aparelho. Nós nunca recebemos nem guardamos a sua voz.", askChat:" O texto segue depois para o Claude, um serviço de IA nos Estados Unidos, para o Kimmy poder responder. Não o guardamos. Não partilhe dados privados ou médicos. Menos de 16 anos? Peça primeiro aos seus pais. Pode parar quando quiser.", askYes:"Usar o microfone", askNo:"Prefiro escrever",
    typeChat:"O que diz ou escreve aqui segue para um serviço de IA (Claude) para o Kimmy poder responder. Não o guardamos. ", noMic:"Este navegador não consegue ouvir. Pode escrever, ou abrir esta página no Chrome, Edge ou Safari.", denied:"O microfone está bloqueado nesta página. Autorize-o no navegador, ou escreva.", noSound:"Sem som? Aumente o volume e toque aqui.", call:"(Simulação: o braço verdadeiro ligaria agora a alguém. Ninguém está a ser contactado.)", help:"Ajuda a sério: ligue 112, ou SNS 24: 808 24 24 24." },
};
const REC_LANG = { en:"en-GB", nl:"nl-NL", pt:"pt-PT" };
let hear = "en";                                         // the page's and the microphone's language
{ const n = (navigator.language || "en").slice(0, 2); if (UI[n]) hear = n; const h = location.hash.slice(1); if (UI[h]) hear = h; lang = hear; }
const T = k => UI[hear][k];

const log = $("log");
function add(cls, who, text) { const d = document.createElement("div"); d.className = "msg " + cls; if (who) { const b = document.createElement("b"); b.textContent = who + " "; d.appendChild(b); } d.appendChild(document.createTextNode(text)); log.appendChild(d); while (log.children.length > 200) log.firstChild.remove(); log.scrollTop = log.scrollHeight; return d; }
function remember(who, text) { history.push({ who, text }); if (history.length > 20) history.shift(); }
let lastHeard = -1e9;                                    // when the microphone last picked up words
function me(t) { add("me", T("you"), t); remember("me", t); if (performance.now() > person.talkUntil - 300 && performance.now() - lastHeard > 1500) personSays(t); }
function sys(t) { add("sys", "", t); }
function bot(t) {
  const b = add("bot", "Kimmy", t); remember("bot", t); speakOut(t);
  if (t === LINES.crisis[lang] || t === LINES.emergency[lang]) sys(UI[lang].help);
  return b;
}
// The arm's step names are English only: other languages see just the page's own words.
function setStatus(t) { $("status").textContent = hear === "en" || Object.values(UI[hear]).includes(t) ? t : ""; }

const stopBtn = $("stopBtn");
stopBtn.addEventListener("click", () => { if (stopped) resume(); else { offer = null; doStop(T("stoppedWord")); hush(); } });
function submit() { const v = $("say").value; $("say").value = ""; handle(v); }
$("send").addEventListener("click", submit);
$("say").addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); if (!e.repeat) submit(); } });      // or the same key press would also say yes to the question about AI
// stop as soon as the word appears while typing
$("say").addEventListener("input", e => { if (STOP_RE.test(e.target.value.replace(WAKE_RE, " ")) && !stopped && (current || queue.length)) { doStop(T("stoppedWord")); e.target.value = ""; } });

function setLang(l) {
  hear = l; lang = l; document.documentElement.lang = l;
  for (const b of document.querySelectorAll("#langs button")) b.setAttribute("aria-pressed", String(b.dataset.l === l));
  $("say").placeholder = T("type"); $("send").textContent = T("send"); $("hint").textContent = T("hint");
  stopBtn.textContent = stopped ? T("go") : T("stop"); if (!busy()) setStatus(T("idle"));
  $("askH").textContent = T("askH"); $("askYes").textContent = T("askYes"); $("askNo").textContent = T("askNo"); $("soundBtn").textContent = T("noSound");
  $("chips").replaceChildren(...T("chips").map(c => { const b = document.createElement("button"); b.className = "chip"; b.textContent = c; b.onclick = () => handle(c); return b; }));
  setTalk(convo ? "listening" : "off"); labels(); showPrivacy(); loadPack(l);
  if (convo && rec && recOn) { try { rec.abort(); } catch (e) {} }   // onend restarts it in the new language
}
for (const b of document.querySelectorAll("#langs button")) b.addEventListener("click", () => setLang(b.dataset.l));
let chatAsk = null;                                      // the free app's own way to ask, which gives the answer sentence by sentence
function setChat(v) { if (v && v.ask) chatAsk = v.ask; chatOn = !!(v && v.chat); chatOpen = !!(v && v.open); showPrivacy(); }
function showPrivacy() { $("privacyChat").textContent = chatOn ? T("typeChat") : ""; }
fetch("/api/kimmy").then(r => r.ok ? r.json() : null).then(v => { setChat(v); }).catch(() => {});

// ---------- Kimmy's voice: recorded sentences ----------
// One file per language holds all sentences; the page asks only for the bytes of the sentence it needs.
const VOICE = { en:"george", nl:"george", pt:"tugao" };   // George chosen by Ricardo on 24 Dec 2026; Tugão speaks Portuguese from Portugal
const withAnswer = {};                                         // sound that came with an answer: language + sentence -> address
let ttsOn = true, speaking = false, chain = Promise.resolve(), waiting = 0, held = false;
const packs = {}, clips = {};
function loadPack(l) { const k = VOICE[l] + "." + l; return packs[k] = packs[k] || fetch(`audio/${k}.json`).then(r => { if (!r.ok) throw 0; return r.json(); }).catch(() => ({})); }
async function clip(l, sentence) {
  if (withAnswer[l + sentence]) return withAnswer[l + sentence];
  const id = clipId(l, sentence), k = VOICE[l] + "." + l, at = (await loadPack(l))[id]; if (!at) return null;
  const key = k + id;
  return clips[key] = clips[key] || bytes(k, at[0], at[1]).then(b => URL.createObjectURL(new Blob([b], { type:"audio/mpeg" }))).catch(() => { delete clips[key]; return null; });
}
const whole = {};                                        // voice files we got in one piece
async function bytes(k, from, n) {
  if (!whole[k]) {
    const r = await fetch(`audio/${k}.mp3`, { headers:{ Range:`bytes=${from}-${from + n - 1}` } });
    if (!r.ok) throw 0;
    if (r.status === 206) return r.arrayBuffer();
    whole[k] = r.arrayBuffer();                          // a server that ignores ranges sent everything: keep it
  }
  return (await whole[k]).slice(from, from + n);
}
const player = new Audio(); player.preload = "auto";
const SILENCE = (() => { const n = 800, b = new Uint8Array(44 + n).fill(128), v = new DataView(b.buffer), s = (o, t) => [...t].forEach((c, i) => b[o + i] = c.charCodeAt(0));
  s(0, "RIFF"); v.setUint32(4, 36 + n, true); s(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true); s(36, "data"); v.setUint32(40, n, true);
  return URL.createObjectURL(new Blob([b], { type:"audio/wav" })); })();
let unlocked = false;                                    // phones only let a page make sound after a tap
function unlockAudio() { if (unlocked) return; unlocked = true; if (!speaking) { player.src = SILENCE; player.play().catch(() => { unlocked = false; }); } }
for (const ev of ["pointerup", "keydown"]) document.addEventListener(ev, unlockAudio, { capture:true });
let cut = 0;                                             // goes up when he must be quiet at once
function hush() { cut++; player.pause(); player.dispatchEvent(new Event("ended")); if (window.speechSynthesis) speechSynthesis.cancel(); }
function play(url) {
  return new Promise(res => {
    let at = -1, still = 0;
    const done = ok => { player.onended = player.onerror = null; clearInterval(t); res(ok); };
    const go = () => { player.src = url; player.play().catch(e => { if (e.name !== "AbortError") done(false); }); };
    const t = setInterval(() => {                          // a phone can refuse to start or freeze a sound without saying so: try once more, then go on
      if (player.currentTime !== at) { at = player.currentTime; still = 0; } else if (++still === 5) go(); else if (still > 10) done(false);
    }, 500);
    player.onended = () => done(true); player.onerror = () => done(false); go();
  });
}
function browserVoice(t, l) {                            // only for a sentence that has no recording
  return new Promise(res => {
    if (!window.speechSynthesis) return res(false);
    const u = new SpeechSynthesisUtterance(t), want = REC_LANG[l], vs = speechSynthesis.getVoices().filter(v => v.lang.slice(0, 2) === l);
    u.lang = want; u.voice = vs.find(v => /daniel|arthur|xander|joaquim|male/i.test(v.name)) || vs.find(v => v.lang.replace("_", "-") === want) || vs[0] || null;
    u.onend = () => res(true); u.onerror = () => res(false); speechSynthesis.speak(u); setTimeout(() => res(false), 4000 + t.length * 90);
  });
}
// An iPhone treats a page that has the microphone open like a phone call: sound goes to the quiet earpiece. So let go of the
// microphone before he talks and ask for the loud speaker, and hand the sound back before listening (listening fails in "playback").
function loud(on) { try { if (navigator.audioSession) navigator.audioSession.type = on ? "playback" : "auto"; } catch (e) {} }
const missed = [];                                         // sentences without a recording (read by the tests)
async function speakOnce(t, l) {
  const one = await clip(l, t), parts = one ? [t] : t.split(SPLIT), mine = cut;
  const urls = parts.map(s => clip(l, s));               // fetch them all at once, play in order
  for (let i = 0; i < parts.length; i++) {
    const u = await urls[i]; if (cut !== mine) return;
    if (!u) missed.push(l + "|" + parts[i]);
    const ok = u ? await play(u) : await browserVoice(parts[i], l);
    if (cut !== mine) return;
    $("soundBtn").classList.toggle("hidden", ok);
  }
}
function speakOut(t, l = lang) {
  if (!ttsOn || !t) return;
  const asked = cut; clip(l, t); waiting++;
  chain = chain.then(async () => {
    while (performance.now() < person.talkUntil || ears && ears.midSentence()) await sleep(60);      // let the person finish first
    waiting--;
    if (cut === asked) {
      speaking = held = true; const closed = pauseListening(); setTalk("speaking"); await closed;
      for (const t0 = performance.now(); micOpen && performance.now() - t0 < 1000;) await sleep(20);
      loud(true);
      try { await speakOnce(t, l); } catch (e) {}
      speaking = false;
    }
    await talked();
  });
}
async function talked() {
  if (waiting || !held) return;                            // more to say: the microphone stays closed
  held = false; if (convo) loud(false); await sleep(250); awake(8000); justTalked = true; if (!speaking) resumeListening();
}
function labels() {
  $("spk").textContent = ttsOn ? "🔊" : "🔈"; $("spk").setAttribute("aria-pressed", String(ttsOn));
  $("swap").textContent = bigCam ? T("small") : T("big"); $("pipLabel").textContent = bigCam ? T("room") : T("cam");
  for (const id of ["swap", "pipFrame", "pipLabel", "overlay"]) $(id).classList.toggle("hidden", noCam);
  const b = $("camBtn"); b.classList.toggle("hidden", bigCam); b.classList.toggle("off", noCam); b.textContent = noCam ? T("camOn") : "✕"; b.setAttribute("aria-label", noCam ? T("camOn") : T("camOff"));
}
$("spk").addEventListener("click", () => { ttsOn = !ttsOn; labels(); if (ttsOn) speakOut(LINES.voice_on[lang]); else hush(); });
$("soundBtn").addEventListener("click", () => { ttsOn = true; labels(); hush(); speakOut(LINES.voice_test[lang]); });

// What happened with the microphone and the sound, on screen when the address ends in ?trace (for a phone we can't look inside).
const TRACE = /[?&]trace\b/.test(location.search), t0 = performance.now(), traced = [];
function trace(t) { traced.push(t); if (traced.length > 400) traced.shift(); if (TRACE) add("sys", "", ((performance.now() - t0)/1000).toFixed(1) + " " + t); }
for (const ev of ["playing", "ended", "error"]) player.addEventListener(ev, e => trace("sound " + ev + (e.isTrusted ? "" : " (cut)")));

// ---------- Hands-free conversation ----------
// Tap once: Kimmy listens, answers out loud, listens again. He doesn't listen while he talks (so he can't hear himself);
// the STOP button always works, and "stop" works whenever he is listening, without saying his name.
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const sleep = ms => new Promise(r => setTimeout(r, ms));
// iPhones and iPads (every browser there is Safari inside), and browsers without speech recognition, use our own ears (ears.js).
const APPLE_TOUCH = /iP(hone|ad|od)/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
let ears = null, canHear = false;                        // canHear: our own speech-to-text is switched on
const askHear = () => fetch("/api/hear").then(r => r.ok ? r.json() : null).then(v => { canHear = !!(v && v.hear) && !!(navigator.mediaDevices && window.AudioWorkletNode); }).catch(() => {});
askHear();
const ownEars = () => canHear && (APPLE_TOUCH || !SR);
// Who is he being spoken to by? Not by voice: he never recognises whose voice it is (Ricardo's choice, 26 Dec 2026). He answers after his name,
// and for a few seconds after a tap on the button or after his own words, so a talk goes on without the name. Then only to a voice about as
// loud as the one that called him, and louder than the room. Whatever isn't for him is dropped: not shown, not kept, not sent anywhere.
let awakeUntil = 0, near = 0, wakeTimer = 0, justTalked = false;
function awake(ms) { awakeUntil = Math.max(awakeUntil, performance.now() + ms); clearTimeout(wakeTimer); wakeTimer = setTimeout(() => { if (convo && !speaking && $("talkBtn").classList.contains("listening") && !$("talkBtn").classList.contains("hearing")) setTalk("listening"); }, awakeUntil - performance.now() + 50); }
const sentences = t => t.match(/[^.?!]+[.?!]*/g) || [];
function forHim(t, v = {}) {                              // the part that is meant for him, or null
  const m = WAKE_RE.exec(t);
  if (!m) return (v.began || performance.now()) < awakeUntil && !(v.level < Math.max(near * .5, v.room * 2.2)) ? t : null;
  const before = t.slice(0, m.index).trim(), after = t.slice(m.index + m[0].length).trim();
  if (/[a-z]/i.test(after)) return before.split(" ").length > 1 ? sentences(after)[0].trim() : after;      // someone else's words in front: be careful with what follows, too
  return /[^.?!]$/.test(before) && before.includes(" ") ? sentences(before).pop().trim() : "Kimmy";         // "bring me the banana, Kimmy"
}
const moving = () => !stopped && !!(current || queue.length);
function gotIt(t, v) {                                    // a whole sentence came in
  $("say").value = "";
  if (!(moving() && isStop(t))) { t = forHim(t, v); if (t === null) { if (convo && !speaking) setTalk("listening"); return trace("not for him"); } t = mend(t); if (v && v.level) near = v.level; awake(8000); }
  lastHeard = performance.now(); micFails = 0; note(""); lang = hear; if (convo && !speaking) setTalk("thinking");
  handle(t).then(() => { if (convo && !speaking && !waiting) setTalk("listening"); });      // nothing to say out loud
}
function patience(t, v) {                                 // how long a pause ends what is being said; 0: not for him; -1: nor this, but stay sharp
  if (moving() && isStop(sentences(t).pop() || "")) { doStop(T("stoppedWord")); return 1; }                  // anyone may say stop, and it doesn't wait
  const mine = forHim(t, v); if (mine === null) return moving() ? -1 : 0;
  if (!speaking) $("say").value = mend(mine);
  return mine === "Kimmy" ? 1300 : /[.?!]$/.test(t) ? 300 : 750;
}
function makeEars() {
  return Ears({ lang:() => hear, trace, patience, live:window.kimmyLive || null,
    onVoice:t => { if (!window.kimmyLive && performance.now() > awakeUntil) return; personTalking(); setTalk("hearing"); },
    onState:s => { if (s === "listening" && justTalked) { justTalked = false; awake(8000); } if (convo && !speaking) setTalk(s); },      // the seconds to answer him start when he hears again
    onText:(t, v) => { if (convo) gotIt(t, v); },
    onFail:why => {
      if (why === "net" && ++micFails < 3) { awake(8000); if (convo && !speaking) setTalk("listening"); return note(T("again")); }
      stopTalk(); note(T(why === "denied" ? "denied" : why === "off" ? "earsOff" : "micLost"));
    } });
}
document.addEventListener("visibilitychange", () => { if (document.hidden && ears && convo) { stopTalk(); hush(); } });   // never listen in the background
let convo = false, rec = null, recOn = false, micOpen = false, micFails = 0, agreed = false, local = false;   // local: this browser can listen on the device itself
async function checkLocal() {                            // only after a tap on Talk: some Chromium builds fall over when asked
  const l = REC_LANG[hear]; local = false;
  try { if (SR && SR.available) local = await SR.available({ langs:[l], processLocally:true }) === "available"; } catch (e) {}
}
function setTalk(s) {
  const b = $("talkBtn"); b.classList.toggle("listening", convo && s !== "speaking"); b.classList.toggle("hearing", convo && s === "hearing"); b.classList.toggle("speaking", s === "speaking");
  b.textContent = s === "speaking" ? T("speaking") : !convo ? T("talk") : s === "hearing" ? T("hearing") : s === "thinking" ? T("thinking") : s === "opening" ? T("opening") : performance.now() < awakeUntil ? T("listening") : T("wake");
}
function note(t) { const n = $("talkNote"); n.textContent = t || ""; n.classList.toggle("hidden", !t); }
let recBegan = 0;                                        // when the browser's own speech recognition heard this sentence begin
function heard(text) {
  text = (text || "").trim(); if (!text) return;
  if (speaking && !isStop(text)) return;                 // he heard himself
  gotIt(text, { began:recBegan || performance.now() }); recBegan = 0;
}
function makeRec() {
  const r = new SR(); r.continuous = true; r.interimResults = true; r.maxAlternatives = 1;
  r.onresult = e => {
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const txt = e.results[i][0].transcript, final = e.results[i].isFinal;
      micFails = 0; recBegan = recBegan || performance.now();
      if (final) { heard(txt); continue; }
      const mine = forHim(txt, { began:recBegan }); if (mine !== null) { lastHeard = performance.now(); personTalking(); $("say").value = mend(mine); }
      if (isStop(txt) && moving()) { doStop(T("stoppedWord")); try { r.abort(); } catch (x) {} }
    }
  };
  r.onspeechstart = () => { if (!speaking && performance.now() < awakeUntil) personTalking(); };
  r.onerror = e => {
    if (e.error === "audio-capture" && micFails++ < 2) return;                 // the phone was still switching from speaker to microphone: onend tries again
    if (["not-allowed", "service-not-allowed", "audio-capture"].includes(e.error)) { stopTalk(); note(T("denied")); }
  };
  r.onend = () => { recOn = micOpen = false; if (convo && !speaking) setTimeout(() => { if (convo && !speaking && !recOn) listen(); }, 300); };
  return r;
}
function listen() {
  loud(false); if (ears) { setTalk("opening"); ears.open(); return; }
  try { rec.lang = REC_LANG[hear]; if ("processLocally" in rec) rec.processLocally = local; rec.start(); recOn = micOpen = true; setTalk("listening"); } catch (e) {}
}
function pauseListening() { if (ears) return ears.close(); if (rec && recOn) { try { rec.abort(); } catch (e) {} recOn = false; } }
function resumeListening() { if (convo) listen(); else setTalk("off"); }
function stopTalk() { convo = false; pauseListening(); setTalk("off"); }
function startTalk() { note(""); near = 0; justTalked = false; awake(10000); micFails = 0; convo = true; if (ownEars()) ears = ears || makeEars(); else { ears = null; rec = rec || makeRec(); } listen(); if (!ears) setTalk("listening"); }
$("talkBtn").addEventListener("click", async () => {
  if (convo) return stopTalk();
  if (APPLE_TOUCH && !canHear) await Promise.race([askHear(), sleep(2500)]);     // it may have failed while the page loaded
  if (!SR && !ownEars()) { note(T("noMic")); $("say").focus(); return; }
  if (agreed) return startTalk();
  if (!ownEars()) await Promise.race([checkLocal(), sleep(800)]);
  $("askP").textContent = (ownEars() ? T("askOwn") : local ? T("askLocal") : T("askP")) + (chatOn || chatOpen ? T("askChat") : ""); toldAI = chatOn || chatOpen; $("ask").showModal();
});
let toldAI = false;                                      // the microphone question also named the AI service
$("askYes").addEventListener("click", () => { agreed = true; if (toldAI) aiOk = true; $("ask").close(); startTalk(); });
$("askNo").addEventListener("click", () => { $("ask").close(); $("say").focus(); });

// ---------- Views ----------
let bigCam = false, noCam = false;                         // noCam: the visitor put his camera picture away
try { noCam = localStorage.getItem("kimmy-no-camera") === "1"; } catch (e) {}
$("camBtn").addEventListener("click", () => { noCam = !noCam; try { localStorage.setItem("kimmy-no-camera", noCam ? "1" : "0"); } catch (e) {} labels(); });
function toggleView() { if (noCam) return; bigCam = !bigCam; labels(); }
$("swap").addEventListener("click", toggleView);
const ov = $("overlay"), octx = ov.getContext("2d");

function layout() {
  const st = $("stage"); const w = st.clientWidth, h = st.clientHeight;
  renderer.setSize(w, h, false);
  const pw = Math.round(Math.min(w*0.42, 320)), ph = Math.round(pw*3/4);
  const pip = { x:w-pw-10, y:10, w:pw, h:ph };
  Object.assign($("pipFrame").style, { left:pip.x-2+"px", top:pip.y-2+"px", width:pw+4+"px", height:ph+4+"px" });
  Object.assign($("pipLabel").style, { left:pip.x+6+"px", top:pip.y+ph-24+"px" });
  return { w, h, pip };
}
let L = layout();
window.addEventListener("resize", () => { L = layout(); });
if (window.ResizeObserver) new ResizeObserver(() => { L = layout(); }).observe($("stage"));   // it shrinks when a notice shows

function drawBoxes(cam, rect) {
  // what a detector would box in this camera's image
  const dpr = 1;
  ov.style.left = rect.x+"px"; ov.style.top = rect.y+"px"; ov.style.width = rect.w+"px"; ov.style.height = rect.h+"px";
  if (ov.width !== rect.w || ov.height !== rect.h) { ov.width = rect.w; ov.height = rect.h; }
  octx.clearRect(0,0,rect.w,rect.h);
  octx.font = "12px system-ui, sans-serif"; octx.lineWidth = 2;
  const items = OBJECTS.filter(o => o === holding || o.inView).map(o => ({ o, box:new THREE.Box3().setFromObject(o.mesh) }));
  items.push({ o:{ key:"face" }, box:new THREE.Box3().setFromCenterAndSize(new THREE.Vector3(MARKER.x+28, MARKER.y-76, MARKER.z+55), new THREE.Vector3(165,165,250)) });
  for (const it of items) {
    const b = it.box; let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9, behind=false;
    for (let i=0;i<8;i++) {
      const v = new THREE.Vector3(i&1?b.max.x:b.min.x, i&2?b.max.y:b.min.y, i&4?b.max.z:b.min.z).project(cam);
      if (v.z > 1) behind = true;
      const sx = (v.x+1)/2*rect.w, sy = (1-v.y)/2*rect.h;
      x0=Math.min(x0,sx); y0=Math.min(y0,sy); x1=Math.max(x1,sx); y1=Math.max(y1,sy);
    }
    if (behind || x1 < 0 || y1 < 0 || x0 > rect.w || y0 > rect.h || (x1-x0) > rect.w*3) continue;
    const c = new THREE.Vector3(); b.getCenter(c);
    const dist = Math.round(c.distanceTo(eyeCam.position)/10);
    const col = it.o.key === "face" ? "#3fe0cf" : "#ffd447";
    octx.strokeStyle = col; octx.strokeRect(x0, y0, x1-x0, y1-y0);
    const label = `${it.o.key} ${dist} cm`;
    const tw = octx.measureText(label).width + 8;
    if (hear !== "en") continue;                         // the names are English
    octx.fillStyle = "rgba(0,0,0,.65)"; octx.fillRect(Math.max(0,x0), Math.max(0,y0-17), tw, 16);
    octx.fillStyle = col; octx.fillText(label, Math.max(0,x0)+4, Math.max(0,y0-17)+12);
  }
}

function render() {
  const { w, h, pip } = L;
  const tv = Math.tan(CAM_VFOV/2*D2R), th = tv*4/3;      // real camera: 4:3 image
  renderer.setScissorTest(true);
  if (bigCam) {
    // fill the stage, keeping the real lens' width; bars cover what the real 4:3 image doesn't show
    const half = Math.max(tv, th * h / w);
    eyeCam.fov = 2*Math.atan(half)/D2R; eyeCam.aspect = w/h; eyeCam.updateProjectionMatrix();
    renderer.setViewport(0,0,w,h); renderer.setScissor(0,0,w,h); renderer.render(scene, eyeCam);
    view.aspect = pip.w/pip.h; view.updateProjectionMatrix();
  } else {
    eyeCam.fov = CAM_VFOV; eyeCam.aspect = 4/3; eyeCam.updateProjectionMatrix();
    view.aspect = w/h; view.updateProjectionMatrix();
    renderer.setViewport(0,0,w,h); renderer.setScissor(0,0,w,h); renderer.render(scene, view);
  }
  if (noCam) return renderer.setScissorTest(false);
  const py = h - pip.y - pip.h;
  renderer.setViewport(pip.x, py, pip.w, pip.h); renderer.setScissor(pip.x, py, pip.w, pip.h); renderer.render(scene, bigCam ? view : eyeCam);
  renderer.setScissorTest(false);
  if (bigCam) {
    drawBoxes(eyeCam, { x:0, y:0, w, h });
    const half = Math.tan(eyeCam.fov/2*D2R), imgH = h * tv / half, bar = (h - imgH)/2;
    if (bar > 1) { octx.fillStyle = "rgba(10,12,15,.85)"; octx.fillRect(0,0,w,bar); octx.fillRect(0,h-bar,w,bar);
      octx.fillStyle = "#9aa3b0"; octx.font = "12px system-ui, sans-serif"; if (hear === "en") octx.fillText("outside the real 4:3 camera image", 10, h-bar+16); }
  } else drawBoxes(eyeCam, pip);
}


let last = performance.now(), n = 0, prev = last, slow = 16, lite = false;
let warp = 1;
function frame(now) {
  const dt = Math.min(0.05, (now - last)/1000); last = now;
  for (let i=0;i<warp;i++) tick(dt);
  applyPose();
  if (n++ % 4 === 0) lookNow();
  movePerson(now, dt);
  if (ringMat) { ringMat.emissive.setHex(stopped ? 0xff3320 : 0x2fe0c8); ringMat.emissiveIntensity = stopped ? 1.6 : speaking ? 1.1 + .9*Math.sin(now/90)*Math.sin(now/230) : .45; }
  orbit.update();
  slow += ((now - prev) - slow)*.05; prev = now;          // slower phones: fewer pixels and fewer shadow passes, same scene
  if (n === 90 && slow > 34) { lite = true; renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25)); L = layout(); }
  if (!lite || n % 3 === 0) renderer.shadowMap.needsUpdate = true;
  render();
  requestAnimationFrame(frame);
}

// ---------- Start ----------
Promise.all([loadArm(), loadPerson().catch(() => {      // no person: show where the mouth would be
  const m = mesh(new THREE.TorusGeometry(40,5,12,40), std(0x3fb8ac,.5), MARKER.x, MARKER.y, MARKER.z); m.rotation.set(Math.PI/2, TO_PERSON*D2R, 0);
})]).then(() => {
  $("loading").remove();
  Object.assign(q, READY);
  window.__kim = { q, person, arm:J, THREE, OBJECTS, gap:() => gapToPerson(q), state:() => ({ stopped, busy:busy(), speaking, holding:holding && holding.key, lang, offer }), missed, setLang, view, orbit, handle, speed:k => { warp = k; } };   // for the tests
  applyPose(); setLang(hear);
  requestAnimationFrame(frame);
}).catch(err => { $("loading").textContent = "This page couldn't load the 3D scene. " + err.message; });
})();
