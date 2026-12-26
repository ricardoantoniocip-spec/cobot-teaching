// Slow check, run by hand after changing the arm or the table: node test/arm-clearance.cjs OUT_DIR
// Fetches every object and prints the smallest gap (mm) to the table, controller box, base, person and other objects.
const http=require('http'),fs=require('fs'),path=require('path');const {chromium}=require('playwright');
const ROOT=path.join(__dirname,'../public'),OUT=process.argv[2]||'/tmp';
const T={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.jpg':'image/jpeg','.webp':'image/webp'};
const s=http.createServer((q,r)=>{const f=path.join(ROOT,q.url.split('?')[0]==='/'?'index.html':q.url.split('?')[0]);if(!fs.existsSync(f)||fs.statSync(f).isDirectory())return r.writeHead(404).end();r.writeHead(200,{'content-type':T[path.extname(f)]||'application/octet-stream'}).end(fs.readFileSync(f))}).listen(0);
(async()=>{const b=await chromium.launch({args:["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]});
const p=await b.newPage({viewport:{width:900,height:620}});p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto(`http://localhost:${s.address().port}/`);await p.waitForFunction(()=>window.__kim,null,{timeout:60000});
await p.screenshot({path:OUT+'/a0.png'});
await p.evaluate(()=>{const K=__kim;K.speed(+(6));document.getElementById('spk').click();
 const T=K.THREE,v=new T.Vector3();const sets={};
 for(const g of ['elbow','wrist','roll','fingers','thumb']){sets[g]=[];K.arm[g].userData.inner.children.forEach(m=>{if(!m.isMesh||!m.geometry.attributes.position||K.OBJECTS.some(o=>o.mesh===m))return;const a=m.geometry.attributes.position,st=Math.max(1,Math.floor(a.count/250));const L=[];for(let i=0;i<a.count;i+=st)L.push([a.getX(i),a.getY(i),a.getZ(i)]);sets[g].push([m,L])})}
 window.__res={};window.__tag='start';
 window.__measure=()=>{const r=__res[__tag]=__res[__tag]||{table:1e9,box:1e9,base:1e9,person:1e9,obj:{}};const st=K.state();
  for(const g in sets)for(const [m,L] of sets[g]){m.updateWorldMatrix(true,false);for(const c of L){v.set(c[0],c[1],c[2]).applyMatrix4(m.matrixWorld);const x=v.x,y=v.y,z=v.z;
   if(z<r.table){r.table=z;r.tg=g;r.tq=JSON.stringify(K.q)}
   const d=(a,b,c0,d0,h)=>Math.hypot(Math.max(a-x,0,x-b),Math.max(c0-y,0,y-d0),Math.max(z-h,0));
   const bx=Math.min(d(-122,122,80,310,55),d(11,121,310,350,35));if(bx<r.box){r.box=bx;r.bg=g;r.bq=JSON.stringify(K.q)}
   const ba=d(-140,135,-80,80,110);if(ba<r.base){r.base=ba;r.ag=g;r.aq=JSON.stringify(K.q)}
   for(const o of K.OBJECTS){if(o.key===st.holding||o.key===window.__cur)continue;const q=Math.hypot(x-o.place[0],y-o.place[1])-o.width/2;const e=z>o.h?Math.hypot(Math.max(q,0),z-o.h):q;if(e<(r.obj[o.key]??1e9))r.obj[o.key]=+e.toFixed(1)}
   for(let i=0;i<K.person.pts.length;i+=3){const u=K.person.pts[i];const e=Math.hypot(x-u[0],y-u[1],z-u[2]);if(e<r.person)r.person=e}
  }}};
 (function loop(){__measure();requestAnimationFrame(loop)})()});
const say=t=>p.evaluate(t=>{__kim.handle(t);return [...document.querySelectorAll('.bot')].pop()?.textContent},t);
const idle=()=>p.waitForFunction(()=>!__kim.state().busy,null,{timeout:200000});
await say('turn around and look behind you');await idle();
let i=0;for(const [k,w] of [['red cup','red cup'],['green box','green box'],['banana','banana'],['apple','apple'],['bowl','bowl'],['glasses','glasses'],['blue bottle','bottle']]){
 await p.evaluate(k=>{__cur=k},k);
 await p.evaluate(k=>{__tag=k+' fetch'},k);console.log(await say('get the '+w));await p.waitForTimeout(3800);await p.screenshot({path:`${OUT}/f${++i}.png`});await idle();
 console.log(' holds',await p.evaluate(()=>__kim.state().holding));
 await p.evaluate(k=>{__tag=k+' mouth'},k);console.log(await say('bring it to me'));await idle();await p.screenshot({path:`${OUT}/m${i}.png`});
 await p.evaluate(k=>{__tag=k+' back'},k);await say('put it back');await idle();}
const R=await p.evaluate(()=>__res);for(const k in R){const r=R[k];console.log(k.padEnd(18),'table',r.table.toFixed(0),r.tg,'box',r.box.toFixed(0),r.bg,'base',r.base.toFixed(0),r.ag,'person',r.person.toFixed(0),JSON.stringify(r.obj));if(r.base<8)console.log('   ',r.aq);if(r.box<8)console.log('   ',r.bq);if(r.table<4)console.log('   ',r.tq)}
process.exit()})().catch(e=>{console.log(e);process.exit(1)})
