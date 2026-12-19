"""Make complete, playable games (2D and 3D) with levels, ready for PC or phone."""

import copy
import json
import math
import os
import random
import re
import shutil
import time
import html as html_mod

PLATFORMER_LEVELS = [
    [
        ".........................",
        ".........................",
        ".........................",
        "............CCC..........",
        ".........................",
        ".........======..........",
        ".........................",
        "....CCC..................",
        ".........................",
        "...........=====.........",
        ".........................",
        "..CCC....................",
        ".......======......G.....",
        "..S...............###....",
        "#####..####...####..####.",
    ],
    [
        ".........................",
        ".........................",
        ".........................",
        ".....CCC........CCC......",
        ".........................",
        "....=====......=====.....",
        ".........................",
        ".........................",
        "..........H..............",
        ".........===...CCC.......",
        ".........................",
        "...CCC............===....",
        "..=====...............G..",
        "..S.................#####",
        "#####..####...####..#####",
    ],
    [
        ".........................",
        ".........................",
        ".........................",
        "..............CCC........",
        ".........................",
        ".............=====.......",
        ".......CCC...............",
        "......=====..............",
        ".........................",
        "..CCC.........H...CCC....",
        ".====........===.====....",
        ".........................",
        "....S.................G..",
        "....=====..........######",
        "####.....####..####..####",
    ],
]

SHOOTER_LEVELS = [
    {"name": "Warm up", "rows": 2, "cols": 6, "speed": 38, "hp": 1},
    {"name": "Faster", "rows": 3, "cols": 7, "speed": 52, "hp": 1},
    {"name": "Final wave", "rows": 3, "cols": 8, "speed": 64, "hp": 2},
]

THREE_LEVELS = [
    {
        "name": "First steps",
        "coins": [[4, -4], [-5, -6], [2, -9], [7, -2], [-3, 2], [6, 6]],
        "hazards": [{"x": 0, "z": -5, "r": 3, "speed": 0.6}],
        "goal": [10, 10],
    },
    {
        "name": "Around the ring",
        "coins": [[-8, -8], [-8, 8], [8, -8], [8, 8], [0, -10], [-12, 0], [12, 0]],
        "hazards": [{"x": 0, "z": 0, "r": 5, "speed": 0.8}, {"x": 8, "z": 8, "r": 3, "speed": -0.9}],
        "goal": [14, -12],
    },
    {
        "name": "Twin rings",
        "coins": [[-10, -10], [0, -12], [10, -10], [-14, 0], [14, 0], [-10, 10], [0, 12], [10, 10], [18, 0]],
        "hazards": [{"x": -6, "z": 0, "r": 4, "speed": 0.9}, {"x": 6, "z": 0, "r": 4, "speed": -0.9}, {"x": 0, "z": -14, "r": 3, "speed": 1.1}],
        "goal": [18, 16],
    },
]

BREAKOUT_LEVELS = [
    {"rows": 3, "cols": 7, "speed": 300, "hp": 1, "colors": ["#f472b6", "#fb923c", "#facc15"]},
    {"rows": 4, "cols": 8, "speed": 340, "hp": 1, "colors": ["#22d3ee", "#3b82f6", "#a855f7", "#f472b6"]},
    {"rows": 5, "cols": 9, "speed": 380, "hp": 2, "colors": ["#ef4444", "#f97316", "#facc15", "#22c55e", "#38bdf8"]},
]

RUNNER_LEVELS = [
    {"name": "Meadow", "speed": 300, "gap": 1.35, "goal": 30, "sky": ["#93c5fd", "#e0f2fe"], "ground": "#16a34a", "body": "#3b82f6"},
    {"name": "Sunset", "speed": 360, "gap": 1.18, "goal": 40, "sky": ["#fb923c", "#7c3aed"], "ground": "#7c3aed", "body": "#facc15"},
    {"name": "Night run", "speed": 420, "gap": 1.02, "goal": 50, "sky": ["#0f172a", "#312e81"], "ground": "#1e293b", "body": "#22d3ee"},
]

MEMORY_LEVELS = [
    {"name": "Warm up", "cols": 4, "rows": 3},
    {"name": "More cards", "cols": 4, "rows": 4},
    {"name": "Big board", "cols": 5, "rows": 4},
]

RETRO_LEVELS = [
    {"name": "Warm up", "step": 150, "goal": 6},
    {"name": "Faster", "step": 125, "goal": 9},
    {"name": "Arcade", "step": 105, "goal": 12},
]

RACER_LEVELS = [
    {"name": "Sunset", "speed": 320, "traffic": 1.15, "goal": 25, "road": "#334155", "sky": ["#fb923c", "#7c3aed"]},
    {"name": "Night", "speed": 400, "traffic": 0.95, "goal": 35, "road": "#1e293b", "sky": ["#0f172a", "#312e81"]},
    {"name": "Storm", "speed": 470, "traffic": 0.78, "goal": 45, "road": "#0b1220", "sky": ["#0f172a", "#0e7490"]},
]

PAGE_HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>__TITLE__</title>
<style>
html,body{margin:0;height:100%;background:#0b1020;overflow:hidden;font-family:Segoe UI,Arial,sans-serif;touch-action:none;-webkit-user-select:none;user-select:none}
canvas{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);background:#0f172a;border-radius:12px;max-width:100vw;max-height:100vh;box-shadow:0 0 40px rgba(59,130,246,.35);touch-action:none}
.hud{position:fixed;top:10px;left:0;right:0;text-align:center;color:#e2e8f0;font-size:16px;font-weight:700;pointer-events:none;text-shadow:0 2px 6px #000;z-index:6}
.pad{position:fixed;bottom:18px;display:flex;gap:12px;z-index:7}
.pad.left{left:18px}.pad.right{right:18px}
.pad button{width:62px;height:62px;border-radius:50%;border:2px solid __ACCENT__;background:rgba(15,23,42,.72);color:#fff;font-size:22px;font-weight:800;touch-action:none}
.pad button:active{background:__ACCENT__}
#msg{position:fixed;inset:0;display:none;align-items:center;justify-content:center;background:rgba(2,6,23,.8);color:#fff;font-size:28px;text-align:center;padding:20px;z-index:10}
</style>
</head>
<body>
<div class="hud" id="hud"></div>
<div id="msg"></div>
<div class="pad left" id="padL"></div>
<div class="pad right" id="padR"></div>
"""

PLATFORMER_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const T=32, COLS=25, ROWS=15, W=COLS*T, H=ROWS*T;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const keys={};
let level=0, grid=[], coins=[], player, startPos={x:40,y:40}, score=0, won=false, last=0;

function loadLevel(i){
  const map=LEVELS[i]; grid=[]; coins=[]; player=null;
  for(let r=0;r<ROWS;r++){
    const row=String(map[r]||'').padEnd(COLS,'.').slice(0,COLS); const line=[];
    for(let c=0;c<COLS;c++){
      const ch=row[c];
      if(ch==='S'){ player={x:c*T+4,y:r*T+2,w:24,h:28,vx:0,vy:0,onGround:false}; line.push('.'); }
      else if(ch==='C'){ coins.push({x:c*T+T/2,y:r*T+T/2,got:false}); line.push('.'); }
      else line.push(ch);
    }
    grid.push(line);
  }
  if(!player) player={x:40,y:40,w:24,h:28,vx:0,vy:0,onGround:false};
  startPos.x=player.x; startPos.y=player.y;
  hud.textContent='Level '+(i+1)+'  Coins '+score;
}
function tile(c,r){ if(c<0||c>=COLS) return '#'; if(r<0||r>=ROWS) return '.'; return grid[r][c]; }
function solid(c,r){ const t=tile(c,r); return t==='#'||t==='='; }
function rectHits(x,y,w,h){
  const c0=Math.floor(x/T), c1=Math.floor((x+w-1)/T), r0=Math.floor(y/T), r1=Math.floor((y+h-1)/T);
  for(let r=r0;r<=r1;r++) for(let c=c0;c<=c1;c++) if(solid(c,r)) return true;
  return false;
}
function startLevel(i){ level=i; loadLevel(i); msg.style.display='none'; }
function respawn(){ player.x=startPos.x; player.y=startPos.y; player.vx=0; player.vy=0; }
function nextLevel(){
  if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Total coins: '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; }
  else startLevel(level+1);
}
function update(dt){
  let move=0; if(keys.left) move-=1; if(keys.right) move+=1;
  player.vx=move*215;
  if(keys.jump && player.onGround){ player.vy=-560; player.onGround=false; }
  player.vy+=1500*dt; if(player.vy>900) player.vy=900;
  player.x+=player.vx*dt;
  if(rectHits(player.x,player.y,player.w,player.h)){
    if(player.vx>0) player.x=Math.floor((player.x+player.w)/T)*T-player.w-0.01;
    else if(player.vx<0) player.x=Math.floor(player.x/T)*T+T+0.01;
  }
  player.y+=player.vy*dt;
  if(rectHits(player.x,player.y,player.w,player.h)){
    if(player.vy>0){ player.y=Math.floor((player.y+player.h)/T)*T-player.h; player.onGround=true; }
    else if(player.vy<0){ player.y=Math.floor(player.y/T)*T+T+0.01; }
    player.vy=0;
  }
  player.onGround=rectHits(player.x,player.y+1.5,player.w,player.h);
  if(player.y>H+80){ respawn(); return; }
  const c0=Math.floor(player.x/T), c1=Math.floor((player.x+player.w)/T), r0=Math.floor(player.y/T), r1=Math.floor((player.y+player.h)/T);
  for(let r=r0;r<=r1;r++) for(let c=c0;c<=c1;c++){
    const t=tile(c,r);
    if(t==='H'){ respawn(); return; }
    if(t==='G'){ score+=5; nextLevel(); return; }
  }
  for(const coin of coins){ if(!coin.got && Math.abs(coin.x-(player.x+player.w/2))<20 && Math.abs(coin.y-(player.y+player.h/2))<24){ coin.got=true; score++; hud.textContent='Level '+(level+1)+'  Coins '+score; } }
}
function draw(){
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,'#0b1226'); g.addColorStop(1,'#16224a'); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  for(let r=0;r<ROWS;r++) for(let c=0;c<COLS;c++){
    const t=tile(c,r), x=c*T, y=r*T;
    if(t==='#'){ ctx.fillStyle='#334155'; ctx.fillRect(x,y,T,T); ctx.fillStyle='#64748b'; ctx.fillRect(x,y,T,5); }
    else if(t==='='){ ctx.fillStyle='#92400e'; ctx.fillRect(x,y,T,22); ctx.fillStyle='#b45309'; ctx.fillRect(x,y,T,5); }
    else if(t==='H'){ ctx.fillStyle='#ef4444'; for(let i=0;i<4;i++){ ctx.beginPath(); ctx.moveTo(x+i*8,y+T-4); ctx.lineTo(x+i*8+4,y+10); ctx.lineTo(x+i*8+8,y+T-4); ctx.closePath(); ctx.fill(); } }
    else if(t==='G'){ ctx.fillStyle='#e2e8f0'; ctx.fillRect(x+13,y-42,4,74); ctx.fillStyle='#22c55e'; ctx.beginPath(); ctx.moveTo(x+17,y-42); ctx.lineTo(x+34,y-32); ctx.lineTo(x+17,y-22); ctx.closePath(); ctx.fill(); }
  }
  for(const coin of coins){ if(coin.got) continue; const bob=Math.sin(performance.now()*0.005+coin.x)*2; ctx.fillStyle='#fbbf24'; ctx.beginPath(); ctx.arc(coin.x,coin.y+bob,9,0,7); ctx.fill(); ctx.fillStyle='#fef3c7'; ctx.beginPath(); ctx.arc(coin.x-3,coin.y+bob-3,3,0,7); ctx.fill(); }
  ctx.fillStyle='__ACCENT__'; ctx.beginPath(); ctx.roundRect(player.x,player.y,player.w,player.h,7); ctx.fill();
  ctx.fillStyle='#0f172a'; ctx.beginPath(); ctx.arc(player.x+8,player.y+10,2.4,0,7); ctx.fill(); ctx.beginPath(); ctx.arc(player.x+17,player.y+10,2.4,0,7); ctx.fill();
}
function loop(t){ const dt=Math.min(0.033,(t-last)/1000||0.016); last=t; if(!won){ update(dt); draw(); } requestAnimationFrame(loop); }
function setKey(k,v){
  if(k==='ArrowLeft'||k==='a'||k==='A') keys.left=v;
  if(k==='ArrowRight'||k==='d'||k==='D') keys.right=v;
  if(k===' '||k==='ArrowUp'||k==='w'||k==='W') keys.jump=v;
}
window.addEventListener('keydown', e=>{ setKey(e.key,true); if([' ','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)) e.preventDefault(); if(e.key==='r'||e.key==='R'){ score=0; won=false; startLevel(0); } });
window.addEventListener('keyup', e=> setKey(e.key,false));
function btn(parent,label,k){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b);
  const on=e=>{ e.preventDefault(); keys[k]=true; }; const off=e=>{ e.preventDefault(); keys[k]=false; };
  b.addEventListener('pointerdown', on); ['pointerup','pointercancel','pointerleave'].forEach(n=>b.addEventListener(n, off)); }
btn(document.getElementById('padL'),'\u25c0','left');
btn(document.getElementById('padR'),'\u25b2','jump');
btn(document.getElementById('padR'),'\u25b6','right');
msg.addEventListener('pointerdown', ()=>{ score=0; won=false; startLevel(0); });
if(LEVELS.length) startLevel(0); requestAnimationFrame(loop);
})();
"""

SHOOTER_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const W=800, H=480;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const keys={left:false,right:false};
let level=0, lives=3, score=0, enemies=[], bullets=[], dir=1, fireT=0, pointerX=null, won=false, last=0;
const ship={x:W/2,y:H-48};
function start(i){
  level=i; enemies=[]; bullets=[]; dir=1; ship.x=W/2; const L=LEVELS[i];
  for(let r=0;r<L.rows;r++) for(let c=0;c<L.cols;c++){
    enemies.push({x:110+c*68, y:64+r*48, w:34, h:24, hp:L.hp||1, col:c%2?'#f472b6':'#fb923c'});
  }
  hud.textContent='Level '+(i+1)+'  Lives '+lives+'  Score '+score; msg.style.display='none';
}
function loseLife(){
  lives--;
  if(lives<=0){ won=true; msg.innerHTML='Game over<br><small>Score '+score+' - tap or press R to try again</small>'; msg.style.display='flex'; }
  else start(level);
}
function update(dt){
  const L=LEVELS[level]; if(!L) return;
  if(keys.left) ship.x-=330*dt; if(keys.right) ship.x+=330*dt;
  if(pointerX!==null) ship.x+=(pointerX-ship.x)*Math.min(1,12*dt);
  ship.x=Math.max(26,Math.min(W-26,ship.x));
  fireT-=dt; if(fireT<=0){ bullets.push({x:ship.x,y:ship.y-18}); fireT=0.26; }
  let edge=false;
  for(const e of enemies){ e.x+=(L.speed||45)*dir*dt; if(e.x>W-50||e.x<50) edge=true; }
  if(edge){ dir*=-1; for(const e of enemies) e.y+=14; }
  for(const e of enemies){
    if(e.y+20>H-60 || (Math.abs(e.x-ship.x)<e.w/2+18 && Math.abs(e.y-ship.y)<e.h/2+14)){ loseLife(); return; }
  }
  for(const b of bullets) b.y-=520*dt;
  bullets=bullets.filter(b=>b.y>-20);
  for(const b of bullets){
    for(const e of enemies){
      if(!e.dead && Math.abs(b.x-e.x)<e.w/2+4 && Math.abs(b.y-e.y)<e.h/2+9){ e.hp--; b.y=-99; if(e.hp<=0){ e.dead=true; score+=10; } }
    }
  }
  enemies=enemies.filter(e=>!e.dead);
  if(enemies.length===0){
    if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Score '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; }
    else start(level+1);
  }
}
function draw(){
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,'#050816'); g.addColorStop(1,'#111c3a'); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  ctx.fillStyle='#ffffff';
  for(let i=0;i<60;i++){ const x=(i*137)%W, y=((i*89)+performance.now()*0.02*(1+i%3))%H; ctx.globalAlpha=0.3+((i*7)%5)/10; ctx.fillRect(x,y,2,2); }
  ctx.globalAlpha=1;
  for(const e of enemies){
    ctx.fillStyle=e.col; ctx.beginPath(); ctx.moveTo(e.x-18,e.y+12); ctx.lineTo(e.x-8,e.y-12); ctx.lineTo(e.x+8,e.y-12); ctx.lineTo(e.x+18,e.y+12); ctx.closePath(); ctx.fill();
    ctx.fillStyle='#0f172a'; ctx.beginPath(); ctx.arc(e.x,e.y-2,5,0,7); ctx.fill();
    if(e.hp>1){ ctx.fillStyle='#ffffff'; ctx.fillRect(e.x-12,e.y-18,24,3); }
  }
  ctx.fillStyle='#93c5fd'; for(const b of bullets) ctx.fillRect(b.x-2,b.y,4,14);
  ctx.fillStyle='__ACCENT__'; ctx.beginPath(); ctx.moveTo(ship.x,ship.y-18); ctx.lineTo(ship.x+18,ship.y+12); ctx.lineTo(ship.x,ship.y+5); ctx.lineTo(ship.x-18,ship.y+12); ctx.closePath(); ctx.fill();
  ctx.fillStyle='#e0f2fe'; ctx.beginPath(); ctx.arc(ship.x,ship.y,5,0,7); ctx.fill();
}
function loop(t){ const dt=Math.min(0.033,(t-last)/1000||0.016); last=t; if(!won){ update(dt); draw(); } requestAnimationFrame(loop); }
function setKey(k,v){ if(k==='ArrowLeft'||k==='a'||k==='A') keys.left=v; if(k==='ArrowRight'||k==='d'||k==='D') keys.right=v; }
function cvt(e){ const r=cv.getBoundingClientRect(); return (e.clientX-r.left)*(cv.width/r.width); }
window.addEventListener('keydown', e=>{ setKey(e.key,true); if(e.key===' ') e.preventDefault(); if(e.key==='r'||e.key==='R'){ lives=3; score=0; won=false; start(0); } });
window.addEventListener('keyup', e=> setKey(e.key,false));
cv.addEventListener('pointerdown', e=>{ pointerX=cvt(e); });
cv.addEventListener('pointermove', e=>{ if(e.buttons||e.pointerType==='touch') pointerX=cvt(e); });
function btn(parent,label,down,up){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b);
  b.addEventListener('pointerdown', e=>{ e.preventDefault(); down(); }); ['pointerup','pointercancel','pointerleave'].forEach(n=>b.addEventListener(n, e=>{ e.preventDefault(); if(up) up(); })); }
btn(document.getElementById('padL'),'\u25c0',()=>keys.left=true,()=>keys.left=false);
btn(document.getElementById('padR'),'\u25b6',()=>keys.right=true,()=>keys.right=false);
msg.addEventListener('pointerdown', ()=>{ lives=3; score=0; won=false; start(0); });
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

THREE_CORE_JS = r"""
(function(){
const LEVELS=window.CLICKER_LEVELS||[];
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const scene=new THREE.Scene(); scene.background=new THREE.Color(0x0b1020); scene.fog=new THREE.Fog(0x0b1020,25,60);
const camera=new THREE.PerspectiveCamera(60, innerWidth/innerHeight, 0.1, 200);
const renderer=new THREE.WebGLRenderer({antialias:true}); renderer.setSize(innerWidth, innerHeight); renderer.setPixelRatio(Math.min(devicePixelRatio,2)); document.body.appendChild(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 0.95));
const sun=new THREE.DirectionalLight(0xffffff, 0.8); sun.position.set(8,16,6); scene.add(sun);
const ground=new THREE.Mesh(new THREE.PlaneGeometry(60,60), new THREE.MeshStandardMaterial({color:0x166534})); ground.rotation.x=-Math.PI/2; scene.add(ground);
const grid=new THREE.GridHelper(60, 30, 0x22c55e, 0x14532d); scene.add(grid);
const player=new THREE.Mesh(new THREE.SphereGeometry(0.6,24,18), new THREE.MeshStandardMaterial({color:0x3b82f6, roughness:0.4, emissive:0x1d4ed8, emissiveIntensity:0.3})); player.position.set(0,0.6,0); scene.add(player);
let level=0, coins=[], hazards=[], goal=null, score=0, won=false;
const keys={}; const startPos=new THREE.Vector3(0,0,0);
function load(i){
  level=i; coins.forEach(c=>scene.remove(c.mesh)); hazards.forEach(h=>scene.remove(h.mesh)); if(goal) scene.remove(goal);
  const L=LEVELS[i]; coins=[]; hazards=[];
  for(const p of L.coins||[]){ const m=new THREE.Mesh(new THREE.TorusGeometry(0.42,0.16,10,20), new THREE.MeshStandardMaterial({color:0xfbbf24, emissive:0x92400e, emissiveIntensity:0.4})); m.position.set(p[0],1.0,p[1]); scene.add(m); coins.push({mesh:m,x:p[0],z:p[1],got:false}); }
  for(const h of L.hazards||[]){ const m=new THREE.Mesh(new THREE.BoxGeometry(1.1,1.1,1.1), new THREE.MeshStandardMaterial({color:0xef4444, emissive:0x7f1d1d, emissiveIntensity:0.5})); m.position.set(h.x,0.7,h.z); scene.add(m); hazards.push({mesh:m,x:h.x,z:h.z,r:h.r||5,speed:h.speed||0.7,a:Math.random()*6}); }
  const gp=L.goal||[8,8]; goal=new THREE.Mesh(new THREE.TorusGeometry(0.9,0.14,10,28), new THREE.MeshStandardMaterial({color:0x22c55e, emissive:0x15803d, emissiveIntensity:0.7})); goal.position.set(gp[0],1.2,gp[1]); scene.add(goal);
  player.position.set(startPos.x,0.6,startPos.z);
  hud.textContent='Level '+(i+1)+'  '+(L.name||'')+'  Coins '+score; msg.style.display='none';
}
function next(){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Coins: '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; } else load(level+1); }
function setKey(e,v){ keys[String(e.key).toLowerCase()]=v; }
addEventListener('keydown', e=>{ setKey(e,true); if(['arrowup','arrowdown','arrowleft','arrowright',' '].includes(String(e.key).toLowerCase())) e.preventDefault(); if(e.key==='r'||e.key==='R'){ score=0; won=false; load(0); } });
addEventListener('keyup', e=> setKey(e,false));
function btn(parent,label,k){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b);
  const on=e=>{ e.preventDefault(); keys[k]=true; }; const off=e=>{ e.preventDefault(); keys[k]=false; };
  b.addEventListener('pointerdown', on); ['pointerup','pointercancel','pointerleave'].forEach(n=>b.addEventListener(n, off)); }
btn(document.getElementById('padL'),'\u25c0','arrowleft');
btn(document.getElementById('padR'),'\u25b2','arrowup'); btn(document.getElementById('padR'),'\u25bc','arrowdown'); btn(document.getElementById('padR'),'\u25b6','arrowright');
msg.addEventListener('pointerdown', ()=>{ score=0; won=false; load(0); });
let last=performance.now();
function loop(now){
  requestAnimationFrame(loop); const dt=Math.min(0.05,(now-last)/1000); last=now; if(won) return;
  const speed=6.2; let mx=0, mz=0;
  if(keys.arrowleft||keys.a) mx-=1; if(keys.arrowright||keys.d) mx+=1; if(keys.arrowup||keys.w||keys[' ']) mz-=1; if(keys.arrowdown||keys.s) mz+=1;
  if(mx||mz){ const len=Math.hypot(mx,mz); player.position.x+=mx/len*speed*dt; player.position.z+=mz/len*speed*dt; }
  player.position.x=Math.max(-28,Math.min(28,player.position.x)); player.position.z=Math.max(-28,Math.min(28,player.position.z));
  player.position.y=0.6+Math.abs(Math.sin(now*0.006))*0.25;
  const px=player.position.x, pz=player.position.z;
  for(const c of coins){ if(c.got) continue; c.mesh.rotation.y+=dt*2; if(Math.hypot(c.x-px,c.z-pz)<1.25){ c.got=true; c.mesh.visible=false; score++; hud.textContent='Level '+(level+1)+'  Coins '+score; } }
  for(const h of hazards){ h.a+=dt*h.speed; h.mesh.position.x=h.x+Math.cos(h.a)*h.r; h.mesh.position.z=h.z+Math.sin(h.a)*h.r; h.mesh.rotation.x+=dt; h.mesh.rotation.y+=dt*1.3; if(Math.hypot(h.mesh.position.x-px,h.mesh.position.z-pz)<1.4){ player.position.set(startPos.x,0.6,startPos.z); } }
  if(goal){ goal.rotation.y+=dt*1.5; if(Math.hypot(goal.position.x-px,goal.position.z-pz)<1.5 && coins.every(c=>c.got)){ next(); } }
  camera.position.set(px, 7.2, pz+9.5); camera.lookAt(px, 0.8, pz-1);
  renderer.render(scene, camera);
}
addEventListener('resize', ()=>{ camera.aspect=innerWidth/innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
if(LEVELS.length) load(0); requestAnimationFrame(loop);
})();
"""

BREAKOUT_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const W=800, H=480;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const keys={left:false,right:false};
let level=0, lives=3, score=0, bricks=[], ball=null, sparks=[], pointerX=null, won=false, started=false, audio=null, last=0;
const paddle={x:W/2,y:H-42,w:112,h:16};
function beep(freq,dur,type){ try{ audio=audio||new (window.AudioContext||window.webkitAudioContext)(); const o=audio.createOscillator(), g=audio.createGain(); o.type=type||'sine'; o.frequency.value=freq; g.gain.value=0.05; o.connect(g); g.connect(audio.destination); o.start(); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime+(dur||0.08)); o.stop(audio.currentTime+(dur||0.08)); }catch(e){} }
function start(i){
  level=i; const L=LEVELS[i]; bricks=[]; sparks=[]; paddle.x=W/2;
  const cols=L.colors||['#f472b6','#fb923c','#facc15'];
  const bw=84, bh=26, gapX=8, gapY=10;
  const totalW=L.cols*bw+(L.cols-1)*gapX, ox=(W-totalW)/2, oy=72;
  for(let r=0;r<L.rows;r++) for(let c=0;c<L.cols;c++) bricks.push({x:ox+c*(bw+gapX), y:oy+r*(bh+gapY), w:bw, h:bh, hp:L.hp||1, col:cols[r%cols.length]});
  ball={x:W/2, y:H-96, r:9, vx:(Math.random()<0.5?-1:1)*(L.speed||300)*0.72, vy:-(L.speed||300), trail:[]};
  started=false; msg.style.display='none';
  hud.textContent='Level '+(i+1)+'  Lives '+lives+'  Score '+score;
}
function resetBall(){ const L=LEVELS[level]; paddle.x=W/2; ball.x=W/2; ball.y=H-96; ball.trail=[]; ball.vx=(Math.random()<0.5?-1:1)*(L.speed||300)*0.72; ball.vy=-(L.speed||300); started=false; }
function launch(){ if(!started){ started=true; beep(660,0.08); } }
function loseLife(){ lives--; if(lives<=0){ won=true; msg.innerHTML='Game over<br><small>Score '+score+' - tap or press R to try again</small>'; msg.style.display='flex'; } else resetBall(); }
function burst(x,y,col){ for(let i=0;i<8;i++) sparks.push({x:x,y:y,vx:(Math.random()-0.5)*200,vy:(Math.random()-0.5)*200,life:0.4,col:col}); }
function nextLevel(){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Score '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; } else start(level+1); }
function update(dt){
  const L=LEVELS[level]; if(!L) return;
  if(keys.left) paddle.x-=460*dt; if(keys.right) paddle.x+=460*dt;
  if(pointerX!==null) paddle.x+=(pointerX-paddle.x)*Math.min(1,16*dt);
  paddle.x=Math.max(paddle.w/2, Math.min(W-paddle.w/2, paddle.x));
  for(const s of sparks){ s.x+=s.vx*dt; s.y+=s.vy*dt; s.life-=dt; } sparks=sparks.filter(s=>s.life>0);
  if(!started) return;
  const speed=Math.hypot(ball.vx,ball.vy);
  ball.trail.push({x:ball.x,y:ball.y}); if(ball.trail.length>8) ball.trail.shift();
  ball.x+=ball.vx*dt; ball.y+=ball.vy*dt;
  if(ball.x<ball.r){ ball.x=ball.r; ball.vx=Math.abs(ball.vx); beep(400,0.04); }
  if(ball.x>W-ball.r){ ball.x=W-ball.r; ball.vx=-Math.abs(ball.vx); beep(400,0.04); }
  if(ball.y<ball.r){ ball.y=ball.r; ball.vy=Math.abs(ball.vy); beep(400,0.04); }
  if(ball.vy>0 && ball.y+ball.r>paddle.y && ball.y-ball.r<paddle.y+paddle.h && Math.abs(ball.x-paddle.x)<paddle.w/2+ball.r){
    const off=Math.max(-1, Math.min(1, (ball.x-paddle.x)/(paddle.w/2)));
    const nx=Math.sin(off*1.05); const ny=-Math.sqrt(Math.max(0.05,1-nx*nx));
    ball.vx=nx*speed; ball.vy=ny*speed; ball.y=paddle.y-ball.r-1; beep(520,0.05);
  }
  if(ball.y>H+24){ loseLife(); return; }
  for(const b of bricks){
    if(b.hp<=0) continue;
    if(ball.x+ball.r>b.x && ball.x-ball.r<b.x+b.w && ball.y+ball.r>b.y && ball.y-ball.r<b.y+b.h){
      b.hp--; score+=5; beep(700+Math.random()*300,0.05,'triangle');
      const overlapX=Math.min(ball.x+ball.r-b.x, b.x+b.w-(ball.x-ball.r));
      const overlapY=Math.min(ball.y+ball.r-b.y, b.y+b.h-(ball.y-ball.r));
      if(overlapX<overlapY) ball.vx=-ball.vx; else ball.vy=-ball.vy;
      burst(ball.x, ball.y, b.col);
      if(b.hp<=0){ burst(b.x+b.w/2, b.y+b.h/2, b.col); }
      break;
    }
  }
  bricks=bricks.filter(b=>b.hp>0);
  if(bricks.length===0){ score+=25; nextLevel(); }
}
function draw(){
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,'#070b1c'); g.addColorStop(1,'#131c45'); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  for(let i=0;i<40;i++){ ctx.fillStyle='rgba(255,255,255,'+(0.08+(i%4)*0.05)+')'; ctx.fillRect((i*173)%W, (i*97)%H, 2, 2); }
  for(const b of bricks){
    ctx.save(); ctx.shadowColor=b.col; ctx.shadowBlur=14;
    ctx.fillStyle=b.col; ctx.beginPath(); ctx.roundRect(b.x,b.y,b.w,b.h,7); ctx.fill(); ctx.restore();
    ctx.fillStyle='rgba(255,255,255,0.35)'; ctx.beginPath(); ctx.roundRect(b.x+5,b.y+4,b.w-10,5,3); ctx.fill();
    if(b.hp>1){ ctx.fillStyle='rgba(0,0,0,0.35)'; ctx.beginPath(); ctx.roundRect(b.x+b.w/2-8,b.y+b.h-9,16,4,2); ctx.fill(); }
  }
  for(const s of sparks){ ctx.globalAlpha=Math.max(0,s.life*2); ctx.fillStyle=s.col; ctx.beginPath(); ctx.arc(s.x,s.y,3.5,0,7); ctx.fill(); } ctx.globalAlpha=1;
  ctx.save(); ctx.shadowColor='__ACCENT__'; ctx.shadowBlur=16; ctx.fillStyle='__ACCENT__'; ctx.beginPath(); ctx.roundRect(paddle.x-paddle.w/2, paddle.y, paddle.w, paddle.h, 8); ctx.fill(); ctx.restore();
  for(let i=0;i<ball.trail.length;i++){ const p=ball.trail[i]; ctx.globalAlpha=0.08+i*0.04; ctx.fillStyle='#ffffff'; ctx.beginPath(); ctx.arc(p.x,p.y,ball.r*(0.4+i/10),0,7); ctx.fill(); } ctx.globalAlpha=1;
  ctx.save(); ctx.shadowColor='#ffffff'; ctx.shadowBlur=18; ctx.fillStyle='#ffffff'; ctx.beginPath(); ctx.arc(ball.x,ball.y,ball.r,0,7); ctx.fill(); ctx.restore();
  if(!started && !won){ ctx.fillStyle='rgba(226,232,240,0.9)'; ctx.font='bold 20px Segoe UI, Arial'; ctx.textAlign='center'; ctx.fillText('Tap the screen or press Space to launch', W/2, H/2+60); }
}
function loop(t){ const dt=Math.min(0.033,(t-last)/1000||0.016); last=t; if(!won){ update(dt); draw(); } requestAnimationFrame(loop); }
function restart(){ lives=3; score=0; won=false; start(0); }
function setKey(k,v){ if(k==='ArrowLeft'||k==='a'||k==='A') keys.left=v; if(k==='ArrowRight'||k==='d'||k==='D') keys.right=v; }
function cvt(e){ const r=cv.getBoundingClientRect(); return (e.clientX-r.left)*(cv.width/r.width); }
window.addEventListener('keydown', e=>{ setKey(e.key,true); if(e.key===' '){ e.preventDefault(); launch(); } if(e.key==='r'||e.key==='R') restart(); });
window.addEventListener('keyup', e=> setKey(e.key,false));
cv.addEventListener('pointerdown', e=>{ pointerX=cvt(e); launch(); });
cv.addEventListener('pointermove', e=>{ if(e.buttons||e.pointerType==='touch') pointerX=cvt(e); });
function btn(parent,label,down,up){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b);
  b.addEventListener('pointerdown', e=>{ e.preventDefault(); down(); }); ['pointerup','pointercancel','pointerleave'].forEach(n=>b.addEventListener(n, e=>{ e.preventDefault(); if(up) up(); })); }
btn(document.getElementById('padL'),'\u25c0',()=>keys.left=true,()=>keys.left=false);
btn(document.getElementById('padR'),'\u25b6',()=>keys.right=true,()=>keys.right=false);
msg.addEventListener('pointerdown', restart);
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

RUNNER_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const W=800, H=480, FLOOR=H-74;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
let level=0, dist=0, speed=0, goal=1000, coins=[], obstacles=[], sparks=[], nextObs=420, nextCoin=560, score=0, won=false, started=false, audio=null, last=0, t=0;
const player={x:150, y:FLOOR-46, w:40, h:46, vy:0, onGround:true};
function beep(freq,dur,type){ try{ audio=audio||new (window.AudioContext||window.webkitAudioContext)(); const o=audio.createOscillator(), g=audio.createGain(); o.type=type||'sine'; o.frequency.value=freq; g.gain.value=0.05; o.connect(g); g.connect(audio.destination); o.start(); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime+(dur||0.08)); o.stop(audio.currentTime+(dur||0.08)); }catch(e){} }
function start(i){
  level=i; const L=LEVELS[i]; speed=L.speed||300; goal=(L.goal||30)*10; dist=0; coins=[]; obstacles=[]; sparks=[];
  nextObs=460; nextCoin=580; player.y=FLOOR-46; player.vy=0; player.onGround=true; started=false;
  hud.textContent='Level '+(i+1)+'  '+(L.name||'')+'  '+Math.floor(dist/10)+'/'+Math.floor(goal/10)+' m  Coins '+score;
  msg.style.display='none';
}
function resetLevel(){ const keep=score; start(level); score=keep; }
function jump(){ if(won) return; started=true; if(player.onGround){ player.vy=-650; player.onGround=false; beep(520,0.07); } }
function nextLevel(){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You made it!<br><small>Total coins: '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; } else start(level+1); }
function update(dt){
  t+=dt; const L=LEVELS[level]; if(!L) return;
  for(const s of sparks){ s.x+=s.vx*dt; s.y+=s.vy*dt; s.life-=dt; } sparks=sparks.filter(s=>s.life>0);
  if(!started) return;
  dist+=speed*dt;
  if(dist>=nextObs){ const h=40+Math.random()*36, w=30+Math.random()*26; obstacles.push({x:W+40, w:w, h:h}); nextObs=dist+speed*((L.gap||1.3)+Math.random()*0.6); }
  if(dist>=nextCoin){ coins.push({x:W+40, y:FLOOR-78-Math.random()*96, got:false}); nextCoin=dist+speed*(0.85+Math.random()*0.9); }
  for(const o of obstacles) o.x-=speed*dt;
  for(const c of coins) c.x-=speed*dt;
  obstacles=obstacles.filter(o=>o.x+o.w>-20);
  coins=coins.filter(c=>c.x>-20 && !c.got);
  player.vy+=1850*dt; player.y+=player.vy*dt;
  if(player.y+player.h>=FLOOR){ if(!player.onGround){ beep(260,0.05); } player.y=FLOOR-player.h; player.vy=0; player.onGround=true; }
  const px=player.x+8, py=player.y+4, pw=player.w-16, ph=player.h-6;
  for(const o of obstacles){
    if(px+pw>o.x && px<o.x+o.w && py+ph>FLOOR-o.h && py<FLOOR){
      for(let i=0;i<16;i++) sparks.push({x:player.x+player.w/2, y:player.y+player.h/2, vx:(Math.random()-0.5)*280, vy:(Math.random()-1)*240, life:0.5});
      beep(150,0.2,'sawtooth'); resetLevel(); return;
    }
  }
  for(const c of coins){ if(!c.got && Math.abs(c.x-(player.x+player.w/2))<32 && Math.abs(c.y-(player.y+player.h/2))<38){ c.got=true; score++; beep(880,0.07,'triangle'); } }
  hud.textContent='Level '+(level+1)+'  '+(L.name||'')+'  '+Math.min(Math.floor(dist/10),Math.floor(goal/10))+'/'+Math.floor(goal/10)+' m  Coins '+score;
  if(dist>=goal) nextLevel();
}
function draw(){
  const L=LEVELS[level]||{sky:['#93c5fd','#e0f2fe'],ground:'#16a34a',body:'#3b82f6'};
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,L.sky[0]); g.addColorStop(1,L.sky[1]); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  ctx.fillStyle='rgba(255,255,255,0.22)'; const sx=W-130, sy=96; ctx.beginPath(); ctx.arc(sx,sy,46,0,7); ctx.fill();
  const off=(dist*0.14)%400;
  ctx.fillStyle='rgba(0,0,0,0.13)';
  for(let i=-1;i<4;i++){ const hx=i*400-off; ctx.beginPath(); ctx.arc(hx+120, FLOOR+40, 170, Math.PI, 0); ctx.fill(); ctx.beginPath(); ctx.arc(hx+330, FLOOR+50, 120, Math.PI, 0); ctx.fill(); }
  const gg=ctx.createLinearGradient(0,FLOOR,0,H); gg.addColorStop(0,L.ground); gg.addColorStop(1,'#0b1020'); ctx.fillStyle=gg; ctx.fillRect(0,FLOOR,W,H-FLOOR);
  ctx.fillStyle='rgba(255,255,255,0.16)'; for(let i=0;i<24;i++){ const lx=((i*90 - dist)%(W+90)+W+90)%(W+90)-45; ctx.fillRect(lx, FLOOR+18, 34, 5); } ctx.fillStyle='rgba(255,255,255,0.3)'; ctx.fillRect(0,FLOOR,W,4);
  for(const o of obstacles){ ctx.fillStyle='rgba(15,23,42,0.92)'; ctx.beginPath(); ctx.roundRect(o.x, FLOOR-o.h, o.w, o.h, 7); ctx.fill(); ctx.fillStyle='rgba(255,255,255,0.25)'; ctx.beginPath(); ctx.roundRect(o.x+4, FLOOR-o.h+5, o.w-8, 5, 3); ctx.fill(); }
  for(const c of coins){ const bob=Math.sin(t*6+c.x*0.03)*4; ctx.save(); ctx.shadowColor='#fbbf24'; ctx.shadowBlur=14; ctx.fillStyle='#fbbf24'; ctx.beginPath(); ctx.arc(c.x, c.y+bob, 11, 0, 7); ctx.fill(); ctx.restore(); ctx.fillStyle='#fef3c7'; ctx.beginPath(); ctx.arc(c.x-3, c.y+bob-3, 3.5, 0, 7); ctx.fill(); }
  const bob=player.onGround?Math.sin(t*14)*2:0;
  ctx.save(); ctx.shadowColor=L.body; ctx.shadowBlur=18; ctx.fillStyle=L.body; ctx.beginPath(); ctx.roundRect(player.x, player.y+bob, player.w, player.h-bob, 12); ctx.fill(); ctx.restore();
  ctx.fillStyle='#0f172a'; ctx.beginPath(); ctx.arc(player.x+25, player.y+bob+16, 4, 0, 7); ctx.fill(); ctx.beginPath(); ctx.arc(player.x+13, player.y+bob+16, 4, 0, 7); ctx.fill();
  for(const s of sparks){ ctx.globalAlpha=Math.max(0,s.life*2); ctx.fillStyle='#ffffff'; ctx.beginPath(); ctx.arc(s.x,s.y,3.5,0,7); ctx.fill(); } ctx.globalAlpha=1;
  if(!started && !won){ ctx.fillStyle='rgba(2,6,23,0.55)'; ctx.beginPath(); ctx.roundRect(W/2-210, H/2-34, 420, 68, 16); ctx.fill(); ctx.fillStyle='#ffffff'; ctx.font='bold 19px Segoe UI, Arial'; ctx.textAlign='center'; ctx.fillText('Tap the screen or press Space to run', W/2, H/2+6); }
}
function loop(now){ const dt=Math.min(0.033,(now-last)/1000||0.016); last=now; if(!won){ update(dt); draw(); } requestAnimationFrame(loop); }
function restart(){ score=0; won=false; start(0); }
window.addEventListener('keydown', e=>{ if(e.key===' '||e.key==='ArrowUp'||e.key==='w'||e.key==='W'){ e.preventDefault(); jump(); } if(e.key==='r'||e.key==='R') restart(); });
cv.addEventListener('pointerdown', e=>{ e.preventDefault(); jump(); });
function btn(parent,label,action){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b); b.addEventListener('pointerdown', e=>{ e.preventDefault(); action(); }); }
btn(document.getElementById('padR'),'\u25b2',jump);
msg.addEventListener('pointerdown', restart);
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

MEMORY_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const W=800, H=480;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const SYM_COLORS=['#ef4444','#3b82f6','#22c55e','#f59e0b','#a855f7','#ec4899','#14b8a6','#f97316'];
let level=0, cards=[], first=null, lock=false, moves=0, score=0, won=false, audio=null, last=0, t=0, timer=0;
function beep(freq,dur,type){ try{ audio=audio||new (window.AudioContext||window.webkitAudioContext)(); const o=audio.createOscillator(), g=audio.createGain(); o.type=type||'sine'; o.frequency.value=freq; g.gain.value=0.05; o.connect(g); g.connect(audio.destination); o.start(); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime+(dur||0.08)); o.stop(audio.currentTime+(dur||0.08)); }catch(e){} }
function shuffle(a){ for(let i=a.length-1;i>0;i--){ const j=Math.floor(Math.random()*(i+1)); const tmp=a[i]; a[i]=a[j]; a[j]=tmp; } }
function start(i){
  level=i; const L=LEVELS[i]; const n=L.cols*L.rows; const pairs=Math.floor(n/2);
  const deck=[]; for(let p=0;p<pairs;p++){ deck.push(p%8); deck.push(p%8); } shuffle(deck);
  const pad=14; const cw=Math.min(120, (W-60-(L.cols-1)*pad)/L.cols); const ch=Math.min(110, (H-150-(L.rows-1)*pad)/L.rows);
  const gw=L.cols*cw+(L.cols-1)*pad, gh=L.rows*ch+(L.rows-1)*pad, ox=(W-gw)/2, oy=84+(H-140-gh)/2;
  cards=[]; deck.forEach((sym,idx)=>{ const c=idx%L.cols, r=Math.floor(idx/L.cols); cards.push({x:ox+c*(cw+pad), y:oy+r*(ch+pad), w:cw, h:ch, sym:sym, up:false, done:false, anim:0, glow:0}); });
  moves=0; first=null; lock=false; timer=0; msg.style.display='none';
  hud.textContent='Level '+(i+1)+'  Moves '+moves+'  Score '+score;
}
function flip(card){
  if(lock||card.up||card.done) return;
  card.up=true; card.anim=1; beep(520,0.05);
  if(!first){ first=card; return; }
  moves++; hud.textContent='Level '+(level+1)+'  Moves '+moves+'  Score '+score;
  if(first.sym===card.sym){
    first.done=true; card.done=true; first=null; score+=10; beep(880,0.12,'triangle');
    if(cards.every(c=>c.done)){ setTimeout(nextLevel, 380); }
  } else {
    lock=true; const a=first, b=card; first=null; beep(220,0.1,'square');
    setTimeout(()=>{ a.up=false; b.up=false; lock=false; }, 680);
  }
}
function nextLevel(){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Score '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; } else start(level+1); }
function symbol(sym, x, y, size, color){
  ctx.fillStyle=color; ctx.beginPath();
  if(sym===0){ ctx.arc(x,y,size*0.42,0,7); }
  else if(sym===1){ ctx.rect(x-size*0.38,y-size*0.38,size*0.76,size*0.76); }
  else if(sym===2){ ctx.moveTo(x,y-size*0.45); ctx.lineTo(x+size*0.45,y+size*0.38); ctx.lineTo(x-size*0.45,y+size*0.38); ctx.closePath(); }
  else if(sym===3){ ctx.moveTo(x,y-size*0.48); ctx.lineTo(x+size*0.4,y); ctx.lineTo(x,y+size*0.48); ctx.lineTo(x-size*0.4,y); ctx.closePath(); }
  else if(sym===4){ for(let i=0;i<10;i++){ const r=(i%2===0)?size*0.48:size*0.2; const a=-Math.PI/2+i*Math.PI/5; const px=x+Math.cos(a)*r, py=y+Math.sin(a)*r; if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py); } ctx.closePath(); }
  else if(sym===5){ ctx.arc(x-size*0.2,y-size*0.12,size*0.22,Math.PI,0); ctx.arc(x+size*0.2,y-size*0.12,size*0.22,Math.PI,0); ctx.lineTo(x,y+size*0.44); ctx.closePath(); }
  else if(sym===6){ ctx.arc(x,y,size*0.44,0.6,Math.PI*2-0.6); ctx.arc(x+size*0.2,y,size*0.36,Math.PI*2-0.9,0.9,true); ctx.closePath(); }
  else { const pts=[[-0.1,-0.5],[0.22,-0.1],[0.02,-0.1],[0.14,0.5],[-0.24,0.04],[-0.02,0.04]]; ctx.moveTo(x+pts[0][0]*size, y+pts[0][1]*size); for(let i=1;i<pts.length;i++) ctx.lineTo(x+pts[i][0]*size, y+pts[i][1]*size); ctx.closePath(); }
  ctx.fill();
}
function draw(){
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,'#0b1020'); g.addColorStop(1,'#1e1b4b'); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  for(let i=0;i<36;i++){ ctx.fillStyle='rgba(255,255,255,'+(0.06+(i%4)*0.04)+')'; ctx.beginPath(); ctx.arc((i*197)%W, (i*113)%H, 2, 0, 7); ctx.fill(); }
  for(const card of cards){
    if(card.anim>0) card.anim=Math.max(0, card.anim-0.08);
    const pop=1+Math.sin(card.anim*Math.PI)*0.08;
    const cx=card.x+card.w/2, cy=card.y+card.h/2;
    ctx.save(); ctx.translate(cx,cy); ctx.scale(pop, pop); ctx.translate(-cx,-cy);
    if(card.up || card.done){
      ctx.fillStyle=card.done?'#dcfce7':'#f8fafc'; ctx.beginPath(); ctx.roundRect(card.x,card.y,card.w,card.h,14); ctx.fill();
      if(card.done){ ctx.strokeStyle='#22c55e'; ctx.lineWidth=3; ctx.beginPath(); ctx.roundRect(card.x+2,card.y+2,card.w-4,card.h-4,12); ctx.stroke(); }
      symbol(card.sym, cx, cy, Math.min(card.w,card.h)*0.62, SYM_COLORS[card.sym]);
    } else {
      const bg=ctx.createLinearGradient(card.x,card.y,card.x+card.w,card.y+card.h); bg.addColorStop(0,'__ACCENT__'); bg.addColorStop(1,'#1e293b');
      ctx.save(); ctx.shadowColor='__ACCENT__'; ctx.shadowBlur=10; ctx.fillStyle=bg; ctx.beginPath(); ctx.roundRect(card.x,card.y,card.w,card.h,14); ctx.fill(); ctx.restore();
      ctx.globalAlpha=0.25; ctx.strokeStyle='#ffffff'; ctx.lineWidth=2; ctx.beginPath(); ctx.arc(cx,cy,Math.min(card.w,card.h)*0.22,0,7); ctx.stroke(); ctx.beginPath(); ctx.arc(cx,cy,Math.min(card.w,card.h)*0.1,0,7); ctx.stroke(); ctx.globalAlpha=1;
    }
    ctx.restore();
  }
}
function loop(now){ const dt=Math.min(0.05,(now-last)/1000||0.016); last=now; if(!won){ timer+=dt; draw(); } requestAnimationFrame(loop); }
function cvt(e){ const r=cv.getBoundingClientRect(); return {x:(e.clientX-r.left)*(cv.width/r.width), y:(e.clientY-r.top)*(cv.height/r.height)}; }
cv.addEventListener('pointerdown', e=>{ const p=cvt(e); for(const c of cards){ if(p.x>=c.x && p.x<=c.x+c.w && p.y>=c.y && p.y<=c.y+c.h){ flip(c); break; } } });
window.addEventListener('keydown', e=>{ if(e.key==='r'||e.key==='R'){ score=0; won=false; start(0); } });
msg.addEventListener('pointerdown', ()=>{ score=0; won=false; start(0); });
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

RETRO_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const CELL=32, COLS=25, ROWS=15, W=COLS*CELL, H=ROWS*CELL;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
let level=0, snake=[], dir={x:1,y:0}, nextDir={x:1,y:0}, food=null, eaten=0, score=0, stepMs=130, won=false, started=false, audio=null, last=0, acc=0, t=0;
function beep(freq,dur,type){ try{ audio=audio||new (window.AudioContext||window.webkitAudioContext)(); const o=audio.createOscillator(), g=audio.createGain(); o.type=type||'square'; o.frequency.value=freq; g.gain.value=0.05; o.connect(g); g.connect(audio.destination); o.start(); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime+(dur||0.08)); o.stop(audio.currentTime+(dur||0.08)); }catch(e){} }
function placeFood(){ const free=[]; for(let y=1;y<ROWS-1;y++) for(let x=1;x<COLS-1;x++){ let busy=false; for(const s of snake){ if(s.x===x&&s.y===y){ busy=true; break; } } if(!busy) free.push({x:x,y:y}); } food=free[Math.floor(Math.random()*free.length)]||null; }
function start(i){
  level=i; const L=LEVELS[i]; stepMs=L.step||130;
  snake=[{x:7,y:8},{x:6,y:8},{x:5,y:8}]; dir={x:1,y:0}; nextDir={x:1,y:0}; eaten=0; started=false; acc=0; msg.style.display='none';
  placeFood(); hud.textContent='Level '+(i+1)+'  Goal 0/'+(L.goal||6)+'  Score '+score;
}
function turn(x,y){ if(dir.x===-x && dir.y===-y) return; nextDir={x:x,y:y}; started=true; }
function step(){
  dir=nextDir; const head={x:snake[0].x+dir.x, y:snake[0].y+dir.y};
  if(head.x<0||head.y<0||head.x>=COLS||head.y>=ROWS){ beep(120,0.25,'sawtooth'); start(level); return; }
  for(const s of snake){ if(s.x===head.x&&s.y===head.y){ beep(120,0.25,'sawtooth'); start(level); return; } }
  snake.unshift(head);
  if(food && head.x===food.x && head.y===food.y){
    eaten++; score+=10; beep(760+eaten*20,0.07,'square');
    const L=LEVELS[level];
    if(eaten>=(L.goal||6)){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='You win!<br><small>Score '+score+' - tap or press R to play again</small>'; msg.style.display='flex'; } else { beep(990,0.15,'triangle'); start(level+1); } return; }
    placeFood(); stepMs=Math.max(60,(L.step||130)-eaten*4);
    hud.textContent='Level '+(level+1)+'  Goal '+eaten+'/'+(L.goal||6)+'  Score '+score;
  } else snake.pop();
}
function draw(){
  ctx.fillStyle='#070b16'; ctx.fillRect(0,0,W,H);
  for(let y=0;y<ROWS;y++) for(let x=0;x<COLS;x++){ if((x+y)%2===0){ ctx.fillStyle='rgba(255,255,255,0.025)'; ctx.fillRect(x*CELL,y*CELL,CELL,CELL); } }
  ctx.strokeStyle='__ACCENT__'; ctx.lineWidth=6; ctx.strokeRect(3,3,W-6,H-6);
  if(food){ ctx.save(); ctx.shadowColor='#facc15'; ctx.shadowBlur=16; ctx.fillStyle='#facc15'; ctx.fillRect(food.x*CELL+6, food.y*CELL+6, CELL-12, CELL-12); ctx.restore(); ctx.fillStyle='#fef08a'; ctx.fillRect(food.x*CELL+9, food.y*CELL+9, 8, 8); }
  for(let i=snake.length-1;i>=0;i--){ const s=snake[i]; ctx.globalAlpha=i===0?1:Math.max(0.35,1-i*0.03); ctx.fillStyle=i===0?'#ffffff':'__ACCENT__'; ctx.fillRect(s.x*CELL+2, s.y*CELL+2, CELL-4, CELL-4); }
  ctx.globalAlpha=1;
  const hd=snake[0]; if(hd){ ctx.fillStyle='#0f172a'; ctx.fillRect(hd.x*CELL+9,hd.y*CELL+10,5,5); ctx.fillRect(hd.x*CELL+19,hd.y*CELL+10,5,5); }
  if(!started && !won){ ctx.fillStyle='rgba(0,0,0,0.55)'; ctx.fillRect(0,H/2-34,W,68); ctx.fillStyle='#f8fafc'; ctx.font='bold 22px monospace'; ctx.textAlign='center'; ctx.fillText('PRESS AN ARROW OR TAP TO START', W/2, H/2+8); }
  ctx.strokeStyle='rgba(0,0,0,0.16)'; ctx.lineWidth=2; for(let y=0;y<H;y+=4){ ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(W,y); ctx.stroke(); }
}
function loop(now){ const dt=Math.min(0.1,(now-last)/1000||0.016); last=now; t+=dt; if(!won){ if(started){ acc+=dt*1000; let guard=0; while(acc>=stepMs && !won && guard<5){ acc-=stepMs; guard++; step(); } } draw(); } requestAnimationFrame(loop); }
function restart(){ score=0; won=false; start(0); }
window.addEventListener('keydown', e=>{ const k=e.key; if(k==='ArrowUp'||k==='w'||k==='W'){ e.preventDefault(); turn(0,-1); } else if(k==='ArrowDown'||k==='s'||k==='S'){ e.preventDefault(); turn(0,1); } else if(k==='ArrowLeft'||k==='a'||k==='A'){ e.preventDefault(); turn(-1,0); } else if(k==='ArrowRight'||k==='d'||k==='D'){ e.preventDefault(); turn(1,0); } else if(k==='r'||k==='R') restart(); });
let sx=0, sy=0;
cv.addEventListener('pointerdown', e=>{ sx=e.clientX; sy=e.clientY; if(!started && !won) turn(nextDir.x, nextDir.y); });
cv.addEventListener('pointerup', e=>{ const dx=e.clientX-sx, dy=e.clientY-sy; if(Math.abs(dx)<14 && Math.abs(dy)<14) return; if(Math.abs(dx)>Math.abs(dy)) turn(dx>0?1:-1,0); else turn(0,dy>0?1:-1); });
function btn(parent,label,x,y){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b); b.addEventListener('pointerdown', e=>{ e.preventDefault(); turn(x,y); }); }
const padL=document.getElementById('padL'), padR=document.getElementById('padR');
btn(padL,'\u25c0',-1,0); btn(padL,'\u25b2',0,-1); btn(padR,'\u25bc',0,1); btn(padR,'\u25b6',1,0);
msg.addEventListener('pointerdown', restart);
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

RACER_JS = r"""
(function(){
const LEVELS = window.CLICKER_LEVELS || [];
const W=800, H=480, ROAD_L=180, ROAD_R=620, LANES=4;
const cv=document.createElement('canvas'); cv.width=W; cv.height=H; document.body.appendChild(cv);
const ctx=cv.getContext('2d');
const hud=document.getElementById('hud'), msg=document.getElementById('msg');
const keys={left:false,right:false};
let level=0, dist=0, goal=1000, speed=0, traffic=[], nextCar=0.6, won=false, started=false, audio=null, last=0, t=0, shake=0, pointerX=null, score=0;
const player={x:W/2, y:H-96, w:44, h:74, tilt:0};
function beep(freq,dur,type){ try{ audio=audio||new (window.AudioContext||window.webkitAudioContext)(); const o=audio.createOscillator(), g=audio.createGain(); o.type=type||'sine'; o.frequency.value=freq; g.gain.value=0.05; o.connect(g); g.connect(audio.destination); o.start(); g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime+(dur||0.08)); o.stop(audio.currentTime+(dur||0.08)); }catch(e){} }
function laneX(i){ const w=(ROAD_R-ROAD_L)/LANES; return ROAD_L+w*(i+0.5); }
function start(i){ level=i; const L=LEVELS[i]; speed=L.speed||320; goal=(L.goal||25)*10; dist=0; traffic=[]; nextCar=0.6; player.x=W/2; player.tilt=0; won=false; started=false; msg.style.display='none'; hud.textContent='Level '+(i+1)+'  '+(L.name||'')+'  0/'+Math.floor(goal/10)+' m  Score '+score; }
function resetLevel(){ const keep=score; start(level); score=keep; }
function nextLevel(){ if(level+1>=LEVELS.length){ won=true; msg.innerHTML='Champion!<br><small>Score '+score+' - tap or press R to race again</small>'; msg.style.display='flex'; } else { score+=50; beep(990,0.15,'triangle'); start(level+1); } }
function update(dt){
  t+=dt; const L=LEVELS[level]; if(!L) return; if(shake>0) shake=Math.max(0, shake-dt*45);
  if(!started) return;
  const steer=520;
  if(keys.left) player.x-=steer*dt; if(keys.right) player.x+=steer*dt;
  if(pointerX!==null) player.x+=(pointerX-player.x)*Math.min(1,10*dt);
  player.x=Math.max(ROAD_L+34, Math.min(ROAD_R-34, player.x));
  player.tilt=keys.left?-0.1:keys.right?0.1:0;
  dist+=speed*dt;
  nextCar-=dt;
  if(nextCar<=0){ const lane=Math.floor(Math.random()*LANES); const colors=['#f472b6','#22d3ee','#facc15','#a3e635','#fb923c','#e2e8f0']; traffic.push({x:laneX(lane), y:-90, w:44, h:74, col:colors[Math.floor(Math.random()*colors.length)]}); nextCar=(L.traffic||1.0)*(0.65+Math.random()*0.8); }
  for(const c of traffic) c.y+=(speed-150)*dt;
  traffic=traffic.filter(c=>c.y<H+110);
  for(const c of traffic){ if(Math.abs(player.x-c.x)<(player.w/2+c.w/2-8) && Math.abs(player.y-c.y)<(player.h/2+c.h/2-8)){ shake=14; beep(110,0.3,'sawtooth'); resetLevel(); return; } }
  hud.textContent='Level '+(level+1)+'  '+(L.name||'')+'  '+Math.min(Math.floor(dist/10),Math.floor(goal/10))+'/'+Math.floor(goal/10)+' m  Score '+score;
  if(dist>=goal) nextLevel();
}
function drawCar(x,y,w,h,col,isPlayer,tilt){
  ctx.save(); ctx.translate(x,y); ctx.rotate(tilt||0);
  ctx.fillStyle='rgba(0,0,0,0.35)'; ctx.beginPath(); ctx.roundRect(-w/2+4,-h/2+8,w,h,10); ctx.fill();
  if(isPlayer){ ctx.shadowColor=col; ctx.shadowBlur=18; }
  ctx.fillStyle=col; ctx.beginPath(); ctx.roundRect(-w/2,-h/2,w,h,10); ctx.fill(); ctx.shadowBlur=0;
  ctx.fillStyle='rgba(15,23,42,0.75)'; ctx.beginPath(); ctx.roundRect(-w/2+7,-h/2+16,w-14,18,5); ctx.fill(); ctx.beginPath(); ctx.roundRect(-w/2+7,h/2-34,w-14,16,5); ctx.fill();
  if(isPlayer){ ctx.fillStyle='#ffffff'; ctx.fillRect(-w/2+6,-h/2-2,8,6); ctx.fillRect(w/2-14,-h/2-2,8,6); }
  ctx.restore();
}
function draw(){
  const L=LEVELS[level]||{sky:['#0f172a','#312e81'], road:'#1e293b'};
  const g=ctx.createLinearGradient(0,0,0,H); g.addColorStop(0,L.sky[0]); g.addColorStop(1,L.sky[1]); ctx.fillStyle=g; ctx.fillRect(0,0,W,H);
  ctx.fillStyle=L.road; ctx.fillRect(ROAD_L,0,ROAD_R-ROAD_L,H);
  ctx.fillStyle='#f8fafc'; ctx.fillRect(ROAD_L-4,0,6,H); ctx.fillRect(ROAD_R-2,0,6,H);
  const off=dist%90, lw=(ROAD_R-ROAD_L)/LANES;
  ctx.fillStyle='rgba(248,250,252,0.55)';
  for(let i=1;i<LANES;i++){ const x=ROAD_L+lw*i-2; for(let y=-90+off; y<H; y+=90) ctx.fillRect(x, y, 4, 44); }
  if(speed>360 && started){ ctx.strokeStyle='rgba(255,255,255,0.16)'; ctx.lineWidth=2; for(let i=0;i<10;i++){ const lx=ROAD_L+20+((i*97+t*speed*0.2)%(ROAD_R-ROAD_L-40)); const ly=((i*151+dist*1.6)%H); ctx.beginPath(); ctx.moveTo(lx,ly); ctx.lineTo(lx,ly+34); ctx.stroke(); } }
  for(const c of traffic) drawCar(c.x, c.y, c.w, c.h, c.col, false, 0);
  drawCar(player.x, player.y, player.w, player.h, '__ACCENT__', true, player.tilt);
  if(!started && !won){ ctx.fillStyle='rgba(2,6,23,0.62)'; ctx.beginPath(); ctx.roundRect(W/2-220, H/2-36, 440, 72, 16); ctx.fill(); ctx.fillStyle='#ffffff'; ctx.font='bold 20px Segoe UI, Arial'; ctx.textAlign='center'; ctx.fillText('Tap or press Space to drive', W/2, H/2+7); }
}
function loop(now){ const dt=Math.min(0.033,(now-last)/1000||0.016); last=now; if(!won){ update(dt); ctx.save(); if(shake>0) ctx.translate((Math.random()-0.5)*shake, (Math.random()-0.5)*shake); draw(); ctx.restore(); } requestAnimationFrame(loop); }
function restart(){ score=0; start(0); }
function steer(k,v){ if(k==='ArrowLeft'||k==='a'||k==='A'){ keys.left=v; started=true; } if(k==='ArrowRight'||k==='d'||k==='D'){ keys.right=v; started=true; } }
window.addEventListener('keydown', e=>{ if(e.key===' '){ e.preventDefault(); started=true; } steer(e.key,true); if(e.key==='r'||e.key==='R') restart(); });
window.addEventListener('keyup', e=> steer(e.key,false));
function cvt(e){ const r=cv.getBoundingClientRect(); return (e.clientX-r.left)*(cv.width/r.width); }
cv.addEventListener('pointerdown', e=>{ pointerX=cvt(e); started=true; });
cv.addEventListener('pointermove', e=>{ if(e.buttons||e.pointerType==='touch') pointerX=cvt(e); });
function btn(parent,label,down,up){ const b=document.createElement('button'); b.textContent=label; parent.appendChild(b); b.addEventListener('pointerdown', e=>{ e.preventDefault(); down(); }); ['pointerup','pointercancel','pointerleave'].forEach(n=>b.addEventListener(n, e=>{ e.preventDefault(); if(up) up(); })); }
btn(document.getElementById('padL'),'\u25c0',()=>{ started=true; keys.left=true; },()=>{ keys.left=false; });
btn(document.getElementById('padR'),'\u25b6',()=>{ started=true; keys.right=true; },()=>{ keys.right=false; });
msg.addEventListener('pointerdown', restart);
if(LEVELS.length) start(0); requestAnimationFrame(loop);
})();
"""

GAME_KINDS = {
    "platformer": "2D platformer: run, jump, collect coins, avoid spikes, reach the flag. 3 levels.",
    "shooter": "2D space shooter: move your ship and shoot the waves. 3 levels.",
    "3d_collect": "3D collecting game: move the blue ball, collect every coin, dodge the red blocks, reach the green ring. 3 levels.",
    "breakout": "Brick breaker: bounce the glowing ball with your paddle and clear every brick. 3 levels.",
    "runner": "Side-scrolling runner: jump over obstacles and grab coins to the goal. 3 themed stages.",
    "memory": "Memory card match: flip cards and find every pair. 3 board sizes.",
    "retro": "Pixel arcade: a chunky retro snake-like game with scanlines and beeps. 3 levels.",
    "racer": "Top-down road racer: steer your car, dodge traffic and reach the finish. 3 stages.",
}


def _check_platformer(levels):
    if not levels:
        raise ValueError("There are no levels.")
    for index, level in enumerate(levels):
        if len(level) != 15:
            raise ValueError("Platformer level %d must have 15 rows." % (index + 1))
        for row in level:
            if len(row) != 25:
                raise ValueError("Every row in platformer level %d must have 25 characters." % (index + 1))


def game_js(kind):
    if kind == "platformer":
        _check_platformer(PLATFORMER_LEVELS)
        return PLATFORMER_JS, PLATFORMER_LEVELS, ""
    if kind == "shooter":
        return SHOOTER_JS, SHOOTER_LEVELS, ""
    if kind == "3d_collect":
        return THREE_CORE_JS, THREE_LEVELS, '<script src="https://cdn.jsdelivr.net/npm/three@0.149.0/build/three.min.js"></script>\n'
    if kind == "breakout":
        return BREAKOUT_JS, BREAKOUT_LEVELS, ""
    if kind == "runner":
        return RUNNER_JS, RUNNER_LEVELS, ""
    if kind == "memory":
        return MEMORY_JS, MEMORY_LEVELS, ""
    if kind == "retro":
        return RETRO_JS, RETRO_LEVELS, ""
    if kind == "racer":
        return RACER_JS, RACER_LEVELS, ""
    raise ValueError("I do not know the game kind '%s'. Use platformer, shooter, 3d_collect, breakout, runner, memory, retro or racer." % kind)


def create_game(kind, folder, title=None, accent="#3b82f6"):
    """Write a complete game folder: index.html, levels.js and README.txt."""
    kind = str(kind or "").strip().lower()
    js, levels, three_script = game_js(kind)
    if not folder:
        raise ValueError("Give a folder path for the game.")
    folder = os.path.abspath(os.path.expanduser(str(folder)))
    os.makedirs(folder, exist_ok=True)
    safe_title = str(title or ("Clicker " + kind.replace("_", " ").title())).strip() or "Clicker Game"
    accent = str(accent or "#3b82f6").strip()
    if not (accent.startswith("#") and len(accent) in (4, 7)):
        accent = "#3b82f6"
    js = js.replace("__ACCENT__", accent)
    html = PAGE_HEAD.replace("__TITLE__", safe_title).replace("__ACCENT__", accent)
    html += three_script
    html += '<script src="levels.js"></script>\n<script>\n' + js + "\n</script>\n</body>\n</html>\n"
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(folder, "levels.js"), "w", encoding="utf-8") as f:
        f.write("window.CLICKER_LEVELS = " + json.dumps(levels, indent=1) + ";\n")
    readme = (
        "%s\n\nHow to play\n- Double-click index.html to open it in your browser.\n"
        "- Keyboard: arrow keys or WASD. Touch buttons show on a phone.\n"
        "- Edit levels.js to change the levels. Reload the page to test.\n"
        "- Phone and download: ask Clicker to share this folder.\n"
    ) % safe_title
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8") as f:
        f.write(readme)
    return (
        "Made the game '%s' (%s) in %s: index.html, levels.js, README.txt. "
        "Share it with share_folder to play on a phone, or zip_folder to send it. "
        "Levels are in levels.js if you want to change them." % (safe_title, GAME_KINDS[kind], folder)
    )


def _clean_idea(text, limit=36):
    words = re.findall(r"[A-Za-z0-9']+", str(text or ""))
    out = " ".join(words[:6]).strip()
    return out[:limit].strip() or "New level"


def kind_from_idea(idea):
    """Pick the best game kind for a plain idea in the user's words."""
    text = " " + re.sub(r"[^a-z0-9]+", " ", str(idea or "").lower()) + " "
    rules = [
        ("3d_collect", ("3d", "three d", "three dimensional")),
        ("breakout", ("breakout", "brick", "bricks", "paddle")),
        ("memory", ("memory", "match cards", "matching cards", "pairs", "card match")),
        ("racer", ("racer", "racing", "race", "racecar", "car", "cars", "driver", "driving", "drift")),
        ("shooter", ("shooter", "shoot", "shooting", "space ship", "spaceship", "alien", "invaders", "lasers", "bullet")),
        ("retro", ("retro", "snake", "arcade")),
        ("runner", ("runner", "run", "running", "endless", "dash", "dashing")),
        ("platformer", ("platformer", "platform", "jump", "jumping", "quest", "adventure", "level", "mario")),
    ]
    best, best_score = "platformer", 0
    for kind, words in rules:
        score = sum(1 for w in words if re.search(r"\b" + re.escape(w) + r"(?:s|es|ing|ed)?\b", text))
        if score > best_score:
            best, best_score = kind, score
    if best_score == 0 and re.search(r"\bpixel(?:s| art)?\b", text):
        return "retro"
    return best


def create_game_from_idea(idea, folder=None, title=None, accent="#3b82f6"):
    """Pick the game kind from the user's idea, then build the whole playable game."""
    idea = str(idea or "").strip()
    if not idea:
        raise ValueError("Tell me your game idea first.")
    kind = kind_from_idea(idea)
    if not title:
        title = _clean_idea(idea, 32).title()
    if not folder:
        try:
            from .config import output_dir
            games_root_dir = output_dir("games")
        except Exception:
            base = os.environ.get("USERPROFILE") or os.path.expanduser("~")
            games_root_dir = os.path.join(base, "Documents", "ClickerGames")
        slug = re.sub(r"[^a-z0-9]+", "_", idea.lower()).strip("_")[:24] or kind
        folder = os.path.join(games_root_dir, "%s_%s" % (slug, time.strftime("%Y%m%d_%H%M%S")))
    result = create_game(kind, folder, title, accent)
    return "%s My idea: %s" % (result, idea[:180])


def kind_from_levels(levels):
    """Guess the game kind from the shape of the levels in levels.js."""
    first = levels[0] if isinstance(levels, list) and levels else None
    if isinstance(first, (list, str)):
        return "platformer"
    if isinstance(first, dict):
        keys = set(first.keys())
        if "coins" in keys:
            return "3d_collect"
        if "colors" in keys:
            return "breakout"
        if "road" in keys:
            return "racer"
        if "ground" in keys:
            return "runner"
        if "step" in keys:
            return "retro"
        if "hp" in keys:
            return "shooter"
        if "cols" in keys and "rows" in keys:
            return "memory"
    raise ValueError("I cannot tell the game kind. Give kind: platformer, shooter, 3d_collect, breakout, runner, memory, retro or racer.")


def generate_level(kind, existing, idea="", name=None):
    """Make one new valid level for a game, a little harder than the last one."""
    count = len(existing) + 1
    label = str(name or "").strip()
    if not label:
        label = (_clean_idea(idea, 22).title() + " " + str(count)) if idea else ("Level %d" % count)
    rng = random.Random(str(idea or "") + "|" + str(count))
    prev = copy.deepcopy(existing[-1]) if existing else None
    if kind == "platformer":
        base = copy.deepcopy(PLATFORMER_LEVELS[len(existing) % len(PLATFORMER_LEVELS)])
        shift = rng.choice((-2, -1, 1, 2))
        for row_index, row in enumerate(base):
            if "CCC" in row and len(row) == 25:
                pos = row.find("CCC")
                new_pos = max(0, min(22, pos + shift))
                if all(row[k] == "." for k in range(new_pos, new_pos + 3)):
                    moved = row.replace("CCC", "...", 1)
                    base[row_index] = moved[:new_pos] + "CCC" + moved[new_pos + 3:]
        _check_platformer([base])
        return base
    if kind == "shooter":
        rows = min(5, int((prev or {}).get("rows", 2)) + 1)
        cols = min(10, int((prev or {}).get("cols", 6)) + (1 if count % 2 else 0))
        return {"name": label, "rows": rows, "cols": cols,
                "speed": int((prev or {}).get("speed", 38)) + 10 * (count - 1),
                "hp": 1 + (1 if count >= 4 else 0)}
    if kind == "3d_collect":
        n = 7 + count
        coins = []
        for k in range(n):
            angle = 2.0 * math.pi * k / n + rng.random() * 0.3
            radius = 7 + (k % 3) * 4 + rng.random() * 2
            coins.append([round(math.cos(angle) * radius, 1), round(math.sin(angle) * radius, 1)])
        hazards = [{"x": round(rng.uniform(-6, 6), 1), "z": round(rng.uniform(-6, 6), 1), "r": 3,
                    "speed": round(0.6 + 0.15 * count, 2)}]
        if count >= 4:
            hazards.append({"x": round(rng.uniform(-10, 10), 1), "z": round(rng.uniform(-10, 10), 1), "r": 3,
                            "speed": round(-0.7 - 0.1 * count, 2)})
        return {"name": label, "coins": coins, "hazards": hazards,
                "goal": [round(rng.uniform(10, 18), 1), round(rng.uniform(10, 18), 1)]}
    if kind == "breakout":
        p = prev or BREAKOUT_LEVELS[-1]
        colors = list(p.get("colors") or ["#22d3ee", "#a855f7", "#f472b6", "#fb923c", "#facc15"])
        shift = count % len(colors)
        colors = colors[shift:] + colors[:shift]
        return {"rows": min(6, int(p.get("rows", 3)) + 1), "cols": min(11, int(p.get("cols", 7)) + 1),
                "speed": min(520, int(p.get("speed", 300)) + 30),
                "hp": int(p.get("hp", 1)) + (1 if count % 3 == 0 else 0), "colors": colors}
    if kind == "runner":
        p = prev or RUNNER_LEVELS[-1]
        return {"name": label, "speed": min(620, int(p.get("speed", 300)) + 40),
                "gap": round(max(0.7, float(p.get("gap", 1.2)) - 0.08), 2),
                "goal": int(p.get("goal", 30)) + 10, "sky": list(p.get("sky", ["#93c5fd", "#e0f2fe"])),
                "ground": p.get("ground", "#16a34a"), "body": p.get("body", "#3b82f6")}
    if kind == "memory":
        p = prev or {"cols": 4, "rows": 3}
        cols = min(8, int(p.get("cols", 4)) + 2)
        rows = int(p.get("rows", 3))
        if (cols * rows) % 2:
            rows += 1
        return {"name": label, "cols": cols, "rows": rows}
    if kind == "retro":
        p = prev or RETRO_LEVELS[-1]
        return {"name": label, "step": max(70, int(p.get("step", 150)) - 15),
                "goal": int(p.get("goal", 6)) + 3}
    if kind == "racer":
        p = prev or RACER_LEVELS[-1]
        return {"name": label, "speed": min(700, int(p.get("speed", 320)) + 50),
                "traffic": round(max(0.55, float(p.get("traffic", 1.1)) - 0.1), 2),
                "goal": int(p.get("goal", 25)) + 10, "road": p.get("road", "#334155"),
                "sky": list(p.get("sky", ["#fb923c", "#7c3aed"]))}
    raise ValueError("I do not know the game kind '%s'." % kind)


def add_level(folder, kind=None, idea="", name=None):
    """Add one generated level to an existing Clicker game folder."""
    if not folder:
        raise ValueError("Give the game folder.")
    folder = os.path.abspath(os.path.expanduser(str(folder)))
    levels_file = os.path.join(folder, "levels.js")
    if not os.path.isfile(levels_file):
        raise ValueError("I could not find levels.js in %s. Make a game with make_game first." % folder)
    try:
        with open(levels_file, encoding="utf-8") as f:
            data = f.read().split("=", 1)[1].strip()
        if data.endswith(";"):
            data = data[:-1].strip()
        levels = json.loads(data)
    except Exception as exc:
        raise ValueError("I could not read levels.js (%s)." % exc)
    if not isinstance(levels, list) or not levels:
        raise ValueError("levels.js has no levels to add to.")
    kind = str(kind or "").strip().lower() or kind_from_levels(levels)
    if kind not in GAME_KINDS:
        raise ValueError("I do not know the game kind '%s'." % kind)
    new_level = generate_level(kind, levels, idea=idea, name=name)
    new_levels = levels + [new_level]
    if kind == "platformer":
        _check_platformer(new_levels)
    with open(levels_file, "w", encoding="utf-8") as f:
        f.write("window.CLICKER_LEVELS = " + json.dumps(new_levels, indent=1) + ";\n")
    label = new_level.get("name", "") if isinstance(new_level, dict) else ""
    return ("Added level %d%s to %s (%s). Reload index.html to play it."
            % (len(new_levels), (" '" + label + "'") if label else "", folder, GAME_KINDS[kind]))


def library_root():
    """Folder where Clicker keeps the user's games on the PC."""
    try:
        from . import config as config_mod
        return config_mod.output_dir("games", config_mod.load_config())
    except Exception:
        override = os.environ.get("CLICKER_GAMES_DIR")
        if override:
            return os.path.abspath(os.path.expanduser(override))
        home = os.path.expanduser("~")
        return os.path.join(home, "Documents", "ClickerGames")


def read_levels_file(folder):
    levels_file = os.path.join(folder, "levels.js")
    with open(levels_file, encoding="utf-8") as f:
        data = f.read().split("=", 1)[1].strip()
    if data.endswith(";"):
        data = data[:-1].strip()
    levels = json.loads(data)
    if not isinstance(levels, list):
        raise ValueError("levels.js does not contain a list of levels.")
    return levels


def game_title_of(folder, fallback=""):
    title = ""
    try:
        with open(os.path.join(folder, "index.html"), encoding="utf-8", errors="replace") as f:
            head = f.read(5000)
        found = re.search(r"<title>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
        if found:
            title = html_mod.unescape(found.group(1).strip())
    except OSError:
        pass
    return title or fallback or os.path.basename(folder)


def game_folders(root=None):
    root = root or library_root()
    found = []
    if not os.path.isdir(root):
        return found
    for name in sorted(os.listdir(root), key=str.lower):
        folder = os.path.join(root, name)
        if os.path.isdir(folder) and os.path.isfile(os.path.join(folder, "index.html")):
            found.append({"name": name, "folder": folder, "title": game_title_of(folder, name)})
    return found


def find_game(query, root=None):
    """Find one game in the library by folder name or part of its title."""
    wanted = " ".join(str(query or "").split()).lower()
    if not wanted:
        raise ValueError("Tell me which game to remake.")
    items = game_folders(root)
    if not items:
        raise ValueError("No games are saved in your ClickerGames folder yet. Make a game first.")
    for item in items:
        if item["name"].lower() == wanted or item["title"].lower() == wanted:
            return item
    matches = [item for item in items if wanted in item["name"].lower() or wanted in item["title"].lower()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        names = ", ".join(item["title"] for item in items)
        raise ValueError("I could not find a game called '%s'. Your games are: %s." % (query, names))
    names = ", ".join(item["title"] for item in matches)
    raise ValueError("More than one game matches '%s': %s. Give me the full title." % (query, names))


def remake_game(source_folder, folder, title=None, idea="", accent="", extra_levels=2):
    """Build an original new game in folder from another game in the user's library."""
    source_folder = os.path.abspath(os.path.expanduser(str(source_folder)))
    folder = os.path.abspath(os.path.expanduser(str(folder)))
    if not os.path.isfile(os.path.join(source_folder, "levels.js")):
        raise ValueError("The source game has no levels.js to remake: %s" % source_folder)
    if os.path.exists(folder):
        raise ValueError("That new game folder already exists: %s" % folder)
    source_title = game_title_of(source_folder, os.path.basename(source_folder))
    idea = " ".join(str(idea or "").split())[:400]
    new_title = " ".join(str(title or "").split())[:60] or ("My Remake of " + source_title)[:60]
    levels = read_levels_file(source_folder)
    try:
        kind = kind_from_levels(levels)
    except Exception:
        kind = kind_from_idea(idea or source_title)
    if kind not in GAME_KINDS:
        kind = kind_from_idea(idea or source_title)
    if not accent:
        palette = ["#22d3ee", "#a855f7", "#f472b6", "#fb923c", "#22c55e", "#facc15"]
        accent = palette[sum(ord(c) for c in new_title) % len(palette)]
    os.makedirs(os.path.dirname(folder), exist_ok=True)
    create_game(kind, folder, title=new_title, accent=accent)
    try:
        copies = max(0, min(4, int(extra_levels)))
    except (TypeError, ValueError):
        copies = 2
    for index in range(copies):
        add_level(folder, kind, idea=(idea or new_title) + " remix %d" % (index + 1), name="Remix %d" % (index + 1))
    copied_art = []
    for filename in sorted(os.listdir(source_folder)):
        low = filename.lower()
        if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")):
            source_file = os.path.join(source_folder, filename)
            target_file = os.path.join(folder, filename)
            if os.path.isfile(source_file) and not os.path.exists(target_file):
                try:
                    shutil.copy2(source_file, target_file)
                    copied_art.append(filename)
                except OSError:
                    pass
    total_levels = len(read_levels_file(folder))
    try:
        with open(os.path.join(folder, "remix.txt"), "w", encoding="utf-8") as f:
            f.write("My remake: %s\n" % new_title)
            f.write("Based on my game: %s\n" % source_title)
            if idea:
                f.write("My idea: %s\n" % idea)
            f.write("Made with Clicker on %s. This is my own new version with fresh code and levels.\n"
                    % time.strftime("%Y-%m-%d %H:%M"))
    except OSError:
        pass
    return {
        "name": os.path.basename(folder), "folder": folder, "title": new_title, "kind": kind,
        "kind_label": GAME_KINDS.get(kind, kind), "source": source_title,
        "source_folder": source_folder, "levels": total_levels, "art": copied_art,
    }


def remake_game_from_library(query, title="", idea="", root=None, accent="", extra_levels=2):
    """Find a game by name or title and build the user's own remake beside it."""
    root = os.path.abspath(os.path.expanduser(root or library_root()))
    source = find_game(query, root)
    idea = " ".join(str(idea or "").split())[:400]
    title = " ".join(str(title or "").split())[:60]
    choose = title or ("My Remake of " + source["title"])[:60]
    slug = re.sub(r"[^a-z0-9]+", "-", choose.lower()).strip("-")[:32].strip("-") or "remake-game"
    folder = os.path.join(root, slug)
    n = 2
    while os.path.exists(folder):
        folder = os.path.join(root, "%s-%d" % (slug, n))
        n += 1
    info = remake_game(source["folder"], folder, title=choose, idea=idea, accent=accent, extra_levels=extra_levels)
    info["source_name"] = source["name"]
    return info
