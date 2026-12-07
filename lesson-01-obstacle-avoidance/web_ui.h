#pragma once
#include <pgmspace.h>

const char INDEX_HTML[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>ESP32 Robot Dashboard</title>
<style>
  :root{--bg:#0f172a;--card:#1e293b;--text:#f1f5f9;--muted:#94a3b8;--accent:#38bdf8;--green:#22c55e;--amber:#f59e0b;--red:#ef4444}
  *{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,-apple-system,sans-serif}
  body{background:var(--bg);color:var(--text);padding:16px;display:flex;justify-content:center}
  .wrap{width:100%;max-width:440px;display:flex;flex-direction:column;gap:14px}
  .hdr{display:flex;justify-content:space-between;align-items:center}
  .hdr h1{font-size:1.15rem;font-weight:700}
  .badge{font-size:.75rem;padding:4px 10px;border-radius:99px;background:#334155;color:var(--accent);font-weight:600}
  .card{background:var(--card);border-radius:14px;padding:16px;box-shadow:0 4px 16px rgba(0,0,0,.25)}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  .stat{background:#0f172a;padding:12px;border-radius:10px}
  .stat .lbl{font-size:.75rem;color:var(--muted);margin-bottom:4px}
  .stat .val{font-size:1.2rem;font-weight:700}
  .bar-bg{height:10px;background:#0f172a;border-radius:99px;overflow:hidden;margin-top:12px}
  .bar-fill{height:100%;width:50%;background:var(--green);transition:width .2s,background .2s}
  .modes{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  button{border:none;border-radius:10px;padding:12px;font-size:.95rem;font-weight:600;cursor:pointer;color:var(--text);background:#334155;transition:transform .08s,background .15s;-webkit-tap-highlight-color:transparent}
  button:active{transform:scale(.96)}
  .mode-btn.active{background:var(--accent);color:#0f172a}
  .dpad{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}
  .dpad .empty{visibility:hidden}
  .dpad .stop{background:var(--red)}
  .dpad.disabled{opacity:.4;pointer-events:none}
  .cfg-row{display:flex;gap:8px;align-items:center;margin-top:10px}
  .cfg-row label{font-size:.8rem;color:var(--muted);flex:1}
  .cfg-row input{width:76px;padding:8px;border-radius:8px;border:1px solid #475569;background:#0f172a;color:var(--text);text-align:center;font-weight:600}
  .apply{width:100%;margin-top:12px;background:#0284c7}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <h1>ESP32 Robot Control</h1>
    <span class="badge" id="ip">Connecting...</span>
  </div>

  <div class="card">
    <div class="grid">
      <div class="stat"><div class="lbl">Chế độ / Trạng thái</div><div class="val" id="state">--</div></div>
      <div class="stat"><div class="lbl">Khoảng cách</div><div class="val" id="dist">-- cm</div></div>
      <div class="stat"><div class="lbl">Servo Trái (L)</div><div class="val" id="left">--°</div></div>
      <div class="stat"><div class="lbl">Servo Phải (R)</div><div class="val" id="right">--°</div></div>
    </div>
    <div class="bar-bg"><div class="bar-fill" id="bar"></div></div>
  </div>

  <div class="card">
    <div class="modes">
      <button class="mode-btn" id="btnAuto" onclick="setMode('AUTO')">AUTO (Tự hành)</button>
      <button class="mode-btn" id="btnMan" onclick="setMode('MANUAL')">MANUAL (Lái tay)</button>
    </div>
    <div class="dpad" id="dpad">
      <div class="empty"></div>
      <button onclick="sendCmd('FWD')">▲ Tiến</button>
      <div class="empty"></div>
      <button onclick="sendCmd('LEFT')">◀ Trái</button>
      <button class="stop" onclick="sendCmd('STOP')">■ Dừng</button>
      <button onclick="sendCmd('RIGHT')">▶ Phải</button>
      <div class="empty"></div>
      <button onclick="sendCmd('REV')">▼ Lùi</button>
      <div class="empty"></div>
    </div>
  </div>

  <div class="card">
    <div style="font-size:.9rem;font-weight:600">Ngưỡng tránh vật cản (cm)</div>
    <div class="cfg-row">
      <label for="crit">Lùi khẩn cấp (&le;):</label>
      <input type="number" id="crit" min="5" max="100" value="15">
    </div>
    <div class="cfg-row">
      <label for="obs">Rẽ tránh (&le;):</label>
      <input type="number" id="obs" min="10" max="200" value="35">
    </div>
    <button class="apply" onclick="saveCfg()">Cập nhật ngưỡng</button>
  </div>
</div>

<script>
let cfgSynced=false;
async function fetchTimeout(url,ms=2500){
  const ctrl=new AbortController();
  const id=setTimeout(()=>ctrl.abort(),ms);
  try{
    return await fetch(url,{cache:'no-store',signal:ctrl.signal});
  }finally{clearTimeout(id);}
}
async function poll(){
  try{
    const r=await fetchTimeout('/api/status',2500);
    if(!r.ok) throw new Error('HTTP '+r.status);
    const d=await r.json();
    document.getElementById('ip').textContent=d.ip;
    document.getElementById('state').textContent=d.mode+' · '+d.state;
    document.getElementById('dist').textContent=d.dist.toFixed(1)+' cm';
    document.getElementById('left').textContent=d.left+'°';
    document.getElementById('right').textContent=d.right+'°';
    const pct=Math.min(100,Math.max(2,(d.dist/100)*100));
    const bar=document.getElementById('bar');
    bar.style.width=pct+'%';
    bar.style.background=d.dist<=d.crit?'var(--red)':(d.dist<=d.obs?'var(--amber)':'var(--green)');
    document.getElementById('btnAuto').classList.toggle('active',d.mode==='AUTO');
    document.getElementById('btnMan').classList.toggle('active',d.mode==='MANUAL');
    document.getElementById('dpad').classList.toggle('disabled',d.mode!=='MANUAL');
    if(!cfgSynced){
      document.getElementById('crit').value=d.crit;
      document.getElementById('obs').value=d.obs;
      cfgSynced=true;
    }
  }catch(e){
    document.getElementById('ip').textContent='Retry: '+(e.name==='AbortError'?'timeout':(e.message||'err'));
  }
}
async function pollLoop(){
  await poll();
  setTimeout(pollLoop, 500);
}
async function setMode(m){await fetchTimeout('/api/mode?set='+m);poll();}
async function sendCmd(c){await fetchTimeout('/api/cmd?dir='+c);poll();}
async function saveCfg(){
  const c=document.getElementById('crit').value;
  const o=document.getElementById('obs').value;
  await fetchTimeout('/api/config?crit='+c+'&obs='+o);
  cfgSynced=false;
  poll();
}
setTimeout(pollLoop, 300);
</script>
</body>
</html>)rawliteral";
