#pragma once
#include <pgmspace.h>

const char INDEX_HTML[] PROGMEM = R"rawliteral(<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>ESP32 Mission Planner</title>
<style>
  :root{--bg:#0f172a;--card:#1e293b;--text:#f1f5f9;--muted:#94a3b8;--accent:#38bdf8;--green:#22c55e;--amber:#f59e0b;--red:#ef4444}
  *{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,-apple-system,sans-serif}
  body{background:var(--bg);color:var(--text);padding:14px;display:flex;justify-content:center}
  .wrap{width:100%;max-width:520px;display:flex;flex-direction:column;gap:12px}
  .hdr{display:flex;justify-content:space-between;align-items:center}
  .hdr h1{font-size:1.1rem;font-weight:700}
  .badge{font-size:.75rem;padding:4px 10px;border-radius:99px;background:#334155;color:var(--accent);font-weight:600}
  .card{background:var(--card);border-radius:14px;padding:14px;box-shadow:0 4px 16px rgba(0,0,0,.25)}
  .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
  .stat{background:#0f172a;padding:10px;border-radius:10px}
  .stat .lbl{font-size:.7rem;color:var(--muted);margin-bottom:3px}
  .stat .val{font-size:.95rem;font-weight:700}
  canvas{width:100%;height:220px;background:#0b1120;border-radius:10px;border:1px solid #334155;display:block;margin-top:8px}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:8px}
  select,input{padding:9px;border-radius:8px;border:1px solid #475569;background:#0f172a;color:var(--text);font-size:.88rem}
  input[type=number]{width:90px;text-align:center}
  button{border:none;border-radius:8px;padding:9px 12px;font-size:.85rem;font-weight:600;cursor:pointer;color:var(--text);background:#334155}
  button:active{transform:scale(.97)}
  .btn-primary{background:#0284c7}
  .btn-go{background:var(--green);color:#052e16;flex:1}
  .btn-stop{background:var(--red);flex:1}
  .queue{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;min-height:32px}
  .chip{font-size:.78rem;padding:5px 9px;border-radius:8px;background:#0f172a;border:1px solid #334155;display:flex;align-items:center;gap:6px}
  .chip.active{border-color:var(--accent);color:var(--accent)}
  .chip span{cursor:pointer;color:var(--red);font-weight:700}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <h1>ESP32 Mission Planner 2D</h1>
    <span class="badge" id="ip">Connecting...</span>
  </div>

  <div class="card">
    <div class="grid">
      <div class="stat"><div class="lbl">Trạng thái</div><div class="val" id="state">--</div></div>
      <div class="stat"><div class="lbl">Bước</div><div class="val" id="step">0 / 0</div></div>
      <div class="stat"><div class="lbl">Vật cản</div><div class="val" id="dist">-- cm</div></div>
    </div>
    <canvas id="map" width="480" height="220"></canvas>
    <div class="row" style="justify-content:space-between">
      <span style="font-size:.78rem;color:var(--muted)" id="pose">X: 0.0 | Y: 0.0 | Góc: 90°</span>
      <button onclick="resetMap()">Xóa quỹ đạo</button>
    </div>
  </div>

  <div class="card">
    <div style="font-size:.9rem;font-weight:600">Lập trình lộ trình (Mission Builder)</div>
    <div class="row">
      <select id="act" style="flex:1">
        <option value="FWD">▲ Tiến (FWD)</option>
        <option value="REV">▼ Lùi (REV)</option>
        <option value="LEFT">◀ Rẽ Trái (LEFT)</option>
        <option value="RIGHT">▶ Rẽ Phải (RIGHT)</option>
        <option value="WAIT">⏸ Chờ (WAIT)</option>
        <option value="BEEP">🔔 Còi báo (BEEP)</option>
      </select>
      <input type="number" id="dur" value="1000" min="200" max="10000" step="100">
      <span style="font-size:.8rem;color:var(--muted)">ms</span>
      <button class="btn-primary" onclick="addStep()">+ Thêm</button>
    </div>

    <div class="row">
      <button onclick="loadPreset('L')">Mẫu: Chữ L</button>
      <button onclick="loadPreset('SQ')">Mẫu: Hình Vuông</button>
      <button onclick="clearPlan()">Xóa hết</button>
    </div>

    <div class="queue" id="queue"></div>

    <div class="row" style="margin-top:12px">
      <button class="btn-go" onclick="runMission()">▶ Chạy Mission</button>
      <button class="btn-stop" onclick="stopMission()">■ Dừng khẩn cấp</button>
    </div>
  </div>
</div>

<script>
let plan = [
  {a:'FWD', d:1400},
  {a:'RIGHT', d:800},
  {a:'FWD', d:1400},
  {a:'BEEP', d:400}
];
let trail = [{x:0, y:0, obs:false}];

function renderQueue(activeStep, isRunning){
  const el = document.getElementById('queue');
  el.innerHTML = '';
  plan.forEach((p, idx) => {
    const c = document.createElement('div');
    c.className = 'chip' + (isRunning && idx + 1 === activeStep ? ' active' : '');
    c.innerHTML = `${idx+1}. ${p.a} (${p.d}ms) <span onclick="delStep(${idx})">×</span>`;
    el.appendChild(c);
  });
}

function addStep(){
  if(plan.length >= 16) return;
  const a = document.getElementById('act').value;
  const d = Math.max(200, Math.min(10000, parseInt(document.getElementById('dur').value || '1000', 10)));
  plan.push({a, d});
  renderQueue(0, false);
}

function delStep(i){ plan.splice(i, 1); renderQueue(0, false); }
function clearPlan(){ plan = []; renderQueue(0, false); }

function loadPreset(type){
  if(type === 'L'){
    plan = [{a:'FWD',d:1500},{a:'RIGHT',d:800},{a:'FWD',d:1200},{a:'BEEP',d:400}];
  }else{
    plan = [
      {a:'FWD',d:1200},{a:'RIGHT',d:800},
      {a:'FWD',d:1200},{a:'RIGHT',d:800},
      {a:'FWD',d:1200},{a:'RIGHT',d:800},
      {a:'FWD',d:1200},{a:'BEEP',d:500}
    ];
  }
  renderQueue(0, false);
}

function drawMap(x, y, headingDeg, isObs){
  const last = trail[trail.length - 1];
  if(!last || Math.hypot(x - last.x, y - last.y) > 0.8 || isObs !== last.obs){
    trail.push({x, y, obs: isObs});
    if(trail.length > 400) trail.shift();
  }
  const cv = document.getElementById('map');
  const ctx = cv.getContext('2d');
  ctx.clearRect(0, 0, cv.width, cv.height);

  // Grid
  ctx.strokeStyle = '#1e293b';
  ctx.lineWidth = 1;
  for(let gx = 0; gx < cv.width; gx += 30){ ctx.beginPath(); ctx.moveTo(gx,0); ctx.lineTo(gx,cv.height); ctx.stroke(); }
  for(let gy = 0; gy < cv.height; gy += 30){ ctx.beginPath(); ctx.moveTo(0,gy); ctx.lineTo(cv.width,gy); ctx.stroke(); }

  const cx = cv.width / 2, cy = cv.height / 2, scale = 1.6;
  // Trail
  ctx.beginPath();
  ctx.strokeStyle = '#38bdf8';
  ctx.lineWidth = 2.5;
  trail.forEach((pt, i) => {
    const px = cx + pt.x * scale;
    const py = cy - pt.y * scale;
    if(i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  });
  ctx.stroke();

  // Origin dot
  ctx.fillStyle = '#22c55e';
  ctx.beginPath(); ctx.arc(cx, cy, 4, 0, Math.PI * 2); ctx.fill();

  // Robot heading arrow
  const rx = cx + x * scale, ry = cy - y * scale;
  const rad = headingDeg * Math.PI / 180;
  ctx.save();
  ctx.translate(rx, ry);
  ctx.rotate(-rad);
  ctx.fillStyle = isObs ? '#ef4444' : '#f59e0b';
  ctx.beginPath();
  ctx.moveTo(10, 0);
  ctx.lineTo(-7, -6);
  ctx.lineTo(-4, 0);
  ctx.lineTo(-7, 6);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

async function fetchTimeout(url, ms=2500){
  const ctrl = new AbortController();
  const id = setTimeout(() => ctrl.abort(), ms);
  try{ return await fetch(url, {cache:'no-store', signal:ctrl.signal}); }
  finally{ clearTimeout(id); }
}

async function poll(){
  try{
    const r = await fetchTimeout('/api/status', 2500);
    if(!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    document.getElementById('ip').textContent = d.ip;
    document.getElementById('state').textContent = d.state;
    document.getElementById('step').textContent = `${d.step} / ${d.total}`;
    document.getElementById('dist').textContent = d.dist.toFixed(1) + ' cm';
    document.getElementById('pose').textContent = `X: ${d.x.toFixed(1)} | Y: ${d.y.toFixed(1)} | Góc: ${Math.round(d.heading)}°`;
    renderQueue(d.step, d.state === 'RUNNING' || d.state === 'PAUSED_OBS');
    drawMap(d.x, d.y, d.heading, d.state === 'PAUSED_OBS');
  }catch(e){
    document.getElementById('ip').textContent = 'Retry...';
  }
}

async function pollLoop(){ await poll(); setTimeout(pollLoop, 400); }
async function runMission(){
  if(plan.length === 0) return;
  const encoded = plan.map(p => `${p.a}:${p.d}`).join(',');
  await fetchTimeout('/api/mission?plan=' + encodeURIComponent(encoded));
  poll();
}
async function stopMission(){ await fetchTimeout('/api/stop'); poll(); }
async function resetMap(){
  await fetchTimeout('/api/reset_map');
  trail = [{x:0, y:0, obs:false}];
  poll();
}

renderQueue(0, false);
setTimeout(pollLoop, 300);
</script>
</body>
</html>)rawliteral";
