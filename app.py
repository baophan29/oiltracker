import json, os, sqlite3, time
import pandas as pd
import streamlit as st
try:
    import streamlit.components.v1 as components
except Exception:
    components = None
from fetch_data import update_all

st.set_page_config(page_title="Midstream Opportunity Radar", layout="wide")
st.markdown("<style>header,footer{visibility:hidden}.block-container{padding:0 .5rem!important;max-width:100%!important}</style>",
            unsafe_allow_html=True)

# ================= SETTINGS YOU CAN EDIT =================
# Estimated pipeline (takeaway) utilization by state, 0.80 = 80% full.
# These are ASSUMPTIONS, not downloaded data. Update them as you learn more.
UTILIZATION = {"TX": 0.92, "NM": 0.95, "ND": 0.88, "OK": 0.78,
               "CO": 0.72, "WY": 0.75, "UT": 0.95, "LA": 0.80}
# Which tracked companies operate in which state (used for the capex signal)
OPERATORS = {"TX": ["FANG", "OXY", "EOG", "DVN", "COP"], "NM": ["FANG", "OXY", "EOG", "DVN", "COP"],
             "ND": ["COP", "DVN", "EOG"], "OK": ["DVN"], "CO": ["OXY"], "WY": ["EOG", "DVN"]}
# =========================================================

NAMES = {"TX": "Texas", "NM": "New Mexico", "ND": "North Dakota", "OK": "Oklahoma",
         "CO": "Colorado", "WY": "Wyoming", "UT": "Utah", "LA": "Louisiana"}
XY = {"TX": (425, 468), "NM": (299, 387), "ND": (419, 93), "OK": (462, 371),
      "CO": (321, 281), "WY": (297, 185), "UT": (213, 260), "LA": (570, 474)}


# ---- Refresh data automatically (at most once every 24 hours) ----
@st.cache_data(ttl=24 * 3600, show_spinner="Downloading latest EIA and SEC data...")
def refresh_data(day):
    update_all()
    return time.time()


if not os.path.exists("oil.db") or time.time() - os.path.getmtime("oil.db") > 24 * 3600:
    refresh_data(time.strftime("%Y-%m-%d"))

con = sqlite3.connect("oil.db")
prod = pd.read_sql("SELECT * FROM production", con)
capex = pd.read_sql("SELECT * FROM capex", con)
con.close()

prod["value"] = pd.to_numeric(prod["value"], errors="coerce")
prod["period"] = pd.to_datetime(prod["period"])
prod = prod.dropna()
wide = prod.pivot_table(index="period", columns="region", values="value").sort_index().tail(36)
months = [d.strftime("%b %Y") for d in wide.index]

# Capex: latest full year vs. the year before, per company
annual = capex[capex["fp"] == "FY"].copy()
annual["year"] = annual["end"].str[:4].astype(int)
annual = annual.sort_values("end").drop_duplicates(["ticker", "year"], keep="last")
yoy = {}
for t, g in annual.groupby("ticker"):
    g = g.sort_values("year")
    if len(g) >= 2 and g["capex"].iloc[-2]:
        yoy[t] = float(g["capex"].iloc[-1] / g["capex"].iloc[-2] - 1)
avg_yoy = sum(yoy.values()) / len(yoy) if yoy else 0.0
capex_rows = [{"t": t, "y": int(r.year), "v": round(float(r.capex) / 1e9, 2)}
              for t, g in annual.groupby("ticker") for r in g.tail(6).itertuples()]

states = []
for code in [c for c in NAMES if c in wide.columns]:
    s = wide[code].ffill().bfill()
    ops = [yoy[t] for t in OPERATORS.get(code, []) if t in yoy]
    states.append({"id": code, "name": NAMES[code], "x": XY[code][0], "y": XY[code][1],
                   "hist": [round(float(v), 1) for v in s],
                   "cap": round(sum(ops) / len(ops), 4) if ops else round(avg_yoy, 4),
                   "ops": OPERATORS.get(code, []),
                   "util": UTILIZATION.get(code, 0.85)})

DATA = {"states": states, "months": months, "capex": capex_rows,
        "us": [round(float(v), 1) for v in wide["US"].ffill()] if "US" in wide else []}

HTML = r'''<style>
:root{--bg:#0b1220;--panel:#121b2e;--panel2:#18233a;--line:#24324f;--text:#e6ecf7;--muted:#8ea0bf;--accent:#3ea6ff;--good:#22c55e;--warn:#f59e0b;--bad:#ef4444;--land:#1a2742;--landStroke:#3b4f78}
body.light{--bg:#f3f6fb;--panel:#fff;--panel2:#eef2f8;--line:#d5dceb;--text:#13203a;--muted:#5b6b88;--land:#e3eaf5;--landStroke:#9aaccc}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);font-size:14px}
header{display:flex;align-items:center;gap:14px;padding:12px 18px;border-bottom:1px solid var(--line);background:var(--panel);flex-wrap:wrap}
header h1{font-size:18px;margin:0}
.tag{font-size:11px;background:var(--good);color:#04210f;padding:2px 8px;border-radius:10px;font-weight:700}
.spacer{flex:1}
select,button,input[type=number],input[type=search]{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:6px 10px;font-size:13px}
button{cursor:pointer}button:hover{border-color:var(--accent)}
button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.wrap{display:grid;grid-template-columns:250px 1fr 350px;gap:14px;padding:14px}
@media(max-width:1200px){.wrap{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px}
.card h3{margin:0 0 10px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;padding:14px 14px 0}
@media(max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}}
.kpi .v{font-size:22px;font-weight:700;margin-top:4px}.kpi .l{color:var(--muted);font-size:12px}.kpi .d{font-size:12px;margin-top:2px}
.up{color:var(--good)}.dn{color:var(--bad)}
label{display:block;font-size:12px;color:var(--muted);margin:10px 0 4px}
input[type=range]{width:100%}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px}
.seg{display:flex;flex-wrap:wrap;gap:4px}.seg button{flex:1;padding:5px 6px;font-size:12px}
#map{width:100%;height:auto;display:block;background:var(--panel2);border-radius:8px}
#map.draw{cursor:crosshair}
.land{fill:var(--land);stroke:var(--landStroke);stroke-width:1.5}
.basin{cursor:pointer}.basin:hover{stroke:#fff;stroke-width:2}.basin.sel{stroke:#fff;stroke-width:3}
.blabel{font-size:12px;fill:var(--text);pointer-events:none;font-weight:700;paint-order:stroke;stroke:var(--bg);stroke-width:3px}
.hub{fill:var(--accent);stroke:#fff;stroke-width:1.5;cursor:pointer}
.corr{stroke:var(--muted);stroke-width:2.5;fill:none;opacity:.5}
.prop{stroke:#a855f7;stroke-width:3.5;fill:none;stroke-dasharray:8 5;animation:dash 1s linear infinite}
@keyframes dash{to{stroke-dashoffset:-13}}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:8px}
.sw{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:middle}
#tip{position:fixed;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:12px;display:none;z-index:20;box-shadow:0 6px 20px rgba(0,0,0,.35)}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{padding:6px 4px;border-bottom:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left}
th{color:var(--muted);cursor:pointer;user-select:none}
tr.click{cursor:pointer}tr.click:hover td,tr.selrow td{background:var(--panel2)}
.bar{height:6px;border-radius:3px;background:var(--line);overflow:hidden;margin-top:3px}.bar i{display:block;height:100%}
.pill{display:inline-block;padding:1px 7px;border-radius:9px;font-size:11px;font-weight:700;color:#111}
.muted{color:var(--muted);font-size:12px}
.sig{display:flex;gap:6px;padding:6px 0;border-bottom:1px dashed var(--line);font-size:12px}
.p{display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--line);font-size:12px}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--accent);color:#fff;padding:8px 16px;border-radius:8px;display:none;z-index:30}
</style>
<header>
  <h1>🛢️ Midstream Opportunity Radar</h1><span class="tag">LIVE · EIA + SEC DATA</span>
  <div class="spacer"></div><span class="muted" id="asof"></span>
  <button type="button" id="theme">◐ Theme</button>
</header>
<section class="kpis" id="kpis"></section>
<main class="wrap">
<aside>
  <div class="card"><h3>Map layer</h3>
    <div class="seg" id="layer"><button type="button" data-v="score" class="on">Opportunity</button><button type="button" data-v="growth">Growth</button><button type="button" data-v="capex">Capex Δ</button><button type="button" data-v="util">Takeaway</button></div>
    <label for="month">Timeline: <b id="monthLbl"></b></label><input type="range" id="month" min="0" value="0">
    <div class="row"><button type="button" id="play">▶ Play</button><span class="muted" id="histLbl"></span></div>
  </div>
  <div class="card" style="margin-top:14px"><h3>Scenario</h3>
    <label for="wti">WTI price: <b id="wtiLbl"></b></label><input type="range" id="wti" min="45" max="110" value="70">
    <label for="capexAdj">Extra capex change: <b id="capexLbl"></b></label><input type="range" id="capexAdj" min="-30" max="30" value="0">
    <label for="horizon">Forecast horizon: <b id="horLbl"></b></label><input type="range" id="horizon" min="6" max="36" step="6" value="24">
  </div>
  <div class="card" style="margin-top:14px"><h3>Score weights</h3><div id="weights"></div>
    <button type="button" id="resetW" style="margin-top:8px;width:100%">Reset weights</button></div>
</aside>
<section>
  <div class="card">
    <div class="row"><h3 style="margin:0">Crude production by state &amp; hubs</h3>
      <div class="seg" style="flex:0 0 auto"><button type="button" id="tCorr" class="on">Corridors</button><button type="button" id="tDraw">✏️ Propose pipe</button></div></div>
    <svg id="map" viewBox="0 0 960 600" role="img" aria-label="US map"><path class="land" d="M509,49 511,62 516,65 527,67 543,70 558,76 571,73 590,77 596,77 609,69 624,76 640,84 654,90 667,96 669,102 673,103 673,106 677,106 680,103 681,109 685,112 689,111 692,114 691,118 709,127 715,147 721,166 719,181 713,194 710,203 710,205 712,208 718,211 723,211 741,195 757,189 777,174 777,171 774,165 771,161 778,156 794,153 809,150 812,140 814,138 827,118 834,112 858,106 887,98 887,93 892,90 898,85 901,73 900,55 907,35 914,39 923,32 932,36 941,66 955,76 960,82 946,98 932,111 917,122 913,138 911,144 914,155 923,166 930,165 926,157 932,160 933,167 923,174 914,176 903,183 896,186 887,189 874,199 898,189 904,192 882,205 871,207 871,204 867,212 873,212 873,229 864,249 862,244 857,244 851,239 857,251 862,254 864,262 861,272 855,293 853,292 855,275 844,269 838,250 837,261 843,274 831,273 845,278 850,300 856,300 859,308 867,330 858,349 841,360 831,376 822,379 814,389 813,397 794,416 785,428 778,443 778,460 784,475 793,494 805,508 807,518 821,543 822,558 823,567 820,582 814,586 804,584 799,575 790,571 776,553 764,537 760,529 762,513 754,501 736,484 728,482 709,495 706,494 695,484 682,480 659,485 642,484 626,487 618,491 623,497 623,506 627,510 624,514 616,511 609,516 594,516 578,504 561,508 546,503 534,505 517,511 499,528 478,538 467,549 462,559 462,575 463,586 466,594 458,594 443,589 427,581 422,570 418,554 406,541 400,527 390,511 377,501 360,500 346,517 330,509 320,501 316,488 311,475 300,464 291,456 285,447 251,443 250,452 234,450 195,445 154,421 127,404 130,400 105,398 83,395 83,382 73,367 65,362 65,355 55,351 50,343 33,337 30,332 31,319 19,292 13,256 15,251 10,242 2,219 5,200 0,185 9,168 15,149 15,130 27,111 35,91 43,72 50,41 51,21 49,10 52,6 72,20 74,43 79,38 82,19 82,0 124,12 169,22 184,26 230,35 275,42 320,48 366,53 419,56 471,58 503,58 503,49 509,49Z"/><g id="gCorr"></g><g id="gProp"></g><g id="gHubs"></g><g id="gB"></g></svg>
    <div class="legend" id="legend"></div>
    <div class="muted" id="drawHint" style="display:none;margin-top:6px">✏️ Click a <b>state circle</b>, then a <b>hub ◆</b>, to add a hypothetical pipeline.</div>
  </div>
  <div class="card" style="margin-top:14px">
    <div class="row"><h3 style="margin:0">State ranking</h3><div><input type="search" id="search" placeholder="Filter…" aria-label="Filter"> <button type="button" id="csv">⬇ CSV</button></div></div>
    <table id="tbl"><thead><tr><th data-k="name">State</th><th data-k="cur">kb/d</th><th data-k="growth">12m Δ</th><th data-k="capex">Capex Δ</th><th data-k="util">Util.*</th><th data-k="score">Score</th></tr></thead><tbody></tbody></table>
    <div class="muted" style="margin-top:6px">* Utilization is an assumption you set at the top of app.py, not downloaded data.</div>
  </div>
  <div class="card" style="margin-top:14px"><h3>Operator capex – SEC 10-K ($B)</h3><svg id="capChart" viewBox="0 0 640 200" style="width:100%;height:auto"></svg><div class="legend" id="capLeg"></div></div>
</section>
<aside>
  <div class="card"><h3 id="dTitle">Detail</h3><div id="dBody"></div>
    <svg id="chart" viewBox="0 0 330 170" style="width:100%;height:auto"></svg>
    <div class="legend"><span><i class="sw" style="background:var(--accent)"></i>Actual</span><span><i class="sw" style="background:#a855f7"></i>Forecast</span><span><i class="sw" style="background:var(--bad)"></i>Est. capacity</span></div></div>
  <div class="card" style="margin-top:14px"><h3>Signals</h3><div id="signals"></div></div>
  <div class="card" style="margin-top:14px"><h3>Proposed pipelines</h3>
    <div class="row"><label for="cpm" style="margin:0">Cost $MM/mile</label><input type="number" id="cpm" value="4" min="0.5" max="20" step="0.5" style="width:70px"></div>
    <div id="projects"></div></div>
</aside>
</main>
<div id="tip"></div><div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
(function(){
const D=__DATA__;
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const B=D.states,MONTHS=D.months,L=MONTHS.length-1,MI_PER_PX=2.99;
const HUBS=[{id:'mb',name:'Mont Belvieu',x:512,y:503},{id:'cush',name:'Cushing',x:476,y:360},{id:'con',name:'Conway',x:458,y:303}];
const CORR=[['TX','mb'],['TX','cush'],['NM','cush'],['NM','mb'],['OK','cush'],['ND','con'],['CO','cush'],['WY','con'],['LA','mb'],['UT','cush']];
const WDEF={growth:35,capex:25,util:30,spread:10};let W={...WDEF};
const S={layer:'score',month:L,sel:null,sort:'score',asc:false,draw:false,pick:null,corr:true,proj:[],filter:''};
if(!B.length){document.body.innerHTML='<p style="padding:20px">No data found. Run python3 fetch_data.py first.</p>';return}
S.sel=[...B].sort((a,b)=>b.hist[L]-a.hist[L])[0].id;
const n=(x,lo,hi)=>Math.max(0,Math.min(1,(x-lo)/(hi-lo)));
function metrics(b){
  const h=b.hist,v=h[S.month],prev=h[Math.max(0,S.month-12)];
  const wti=+$('#wti').value,ca=+$('#capexAdj').value/100,pf=(wti-70)/70*.6;
  const raw=prev?v/prev-1:0;
  const growth=raw+pf*.1+ca*.15, capex=b.cap+ca, hor=+$('#horizon').value;
  const fc=v*Math.pow(1+Math.max(-.2,Math.min(.5,growth)),hor/12);
  const capacity=h[L]/b.util, util=Math.min(1.4,fc/capacity), spread=Math.max(0,(util-.85)*40);
  const tw=(W.growth+W.capex+W.util+W.spread)||1;
  const score=100*(W.growth*n(growth,-.05,.15)+W.capex*n(capex,-.25,.25)+W.util*n(util,.6,1.1)+W.spread*n(spread,0,8))/tw;
  return {h,cur:v,raw,growth,capex,util,spread,fc,capacity,score:Math.round(score)};
}
function color(layer,m){
  const t={score:m.score/100,growth:(m.growth+.05)/.2,capex:(m.capex+.25)/.5,util:(m.util-.6)/.5}[layer];
  const c=Math.max(0,Math.min(1,t)),k=c<.5?c*2:(c-.5)*2;
  const A=c<.5?[34,197,94]:[245,158,11],Z=c<.5?[245,158,11]:[239,68,68];
  return `rgb(${A.map((a,i)=>Math.round(a+(Z[i]-a)*k)).join(',')})`;
}
const fmt=v=>Math.round(v).toLocaleString(),pct=v=>(v>=0?'+':'')+(v*100).toFixed(1)+'%';
const NS='http://www.w3.org/2000/svg',el=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e};
const byId=id=>B.find(b=>b.id===id)||HUBS.find(h=>h.id===id);
const tip=$('#tip');
function tipOn(node,html){node.addEventListener('mousemove',e=>{tip.innerHTML=html();tip.style.display='block';tip.style.left=Math.min(e.clientX+14,innerWidth-230)+'px';tip.style.top=(e.clientY+14)+'px'});node.addEventListener('mouseleave',()=>tip.style.display='none')}
function toast(t){const e=$('#toast');e.textContent=t;e.style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>e.style.display='none',1800)}
function renderMap(all){
  ['#gB','#gCorr','#gHubs','#gProp'].forEach(s=>$(s).innerHTML='');
  if(S.corr)CORR.forEach(([a,b])=>{const A=byId(a),Z=byId(b);if(!A)return;const mx=(A.x+Z.x)/2+(Z.y-A.y)*.12,my=(A.y+Z.y)/2-(Z.x-A.x)*.12;$('#gCorr').appendChild(el('path',{class:'corr',d:`M${A.x},${A.y} Q${mx},${my} ${Z.x},${Z.y}`}))});
  S.proj.forEach(p=>{const A=byId(p.a),Z=byId(p.b);$('#gProp').appendChild(el('line',{class:'prop',x1:A.x,y1:A.y,x2:Z.x,y2:Z.y}))});
  HUBS.forEach(h=>{const r=el('rect',{class:'hub',x:h.x-6,y:h.y-6,width:12,height:12,transform:`rotate(45 ${h.x} ${h.y})`});r.addEventListener('click',()=>pickHub(h));tipOn(r,()=>`<b>${h.name}</b><br>Market hub`);$('#gHubs').appendChild(r)});
  const max=Math.max(...all.map(a=>a.m.cur));
  [...all].sort((a,b)=>b.m.cur-a.m.cur).forEach(({b,m})=>{
    const r=8+34*Math.sqrt(m.cur/max);
    const c=el('circle',{class:'basin'+(S.sel===b.id?' sel':''),cx:b.x,cy:b.y,r,fill:color(S.layer,m),'fill-opacity':.85,tabindex:0});
    c.addEventListener('click',()=>pickBasin(b));c.addEventListener('keydown',e=>{if(e.key==='Enter')pickBasin(b)});
    tipOn(c,()=>`<b>${b.name}</b><br>${fmt(m.cur)} kb/d<br>12m: ${pct(m.raw)}<br>Capex Δ: ${pct(m.capex)}<br>Score: <b>${m.score}</b>`);
    $('#gB').appendChild(c);const t=el('text',{class:'blabel',x:b.x,y:b.y+4,'text-anchor':'middle'});t.textContent=b.id;$('#gB').appendChild(t);
  });
  $('#legend').innerHTML=`<span><i class="sw" style="background:rgb(34,197,94)"></i>Low</span><span><i class="sw" style="background:rgb(245,158,11)"></i>Medium</span><span><i class="sw" style="background:rgb(239,68,68)"></i>High</span><span>● size = production</span><span>◆ hub</span><span>— illustrative corridor</span>`;
}
function renderKPIs(all){
  const us=D.us.length?D.us:null,cur=us?us[S.month]:all.reduce((s,a)=>s+a.m.cur,0),prev=us?us[Math.max(0,S.month-12)]:cur;
  const top=[...all].sort((a,b)=>b.m.score-a.m.score)[0],fast=[...all].sort((a,b)=>b.m.raw-a.m.raw)[0];
  const cx=all.reduce((s,a)=>s+a.b.cap,0)/all.length;
  const k=[['U.S. crude production',fmt(cur)+' kb/d',pct(cur/prev-1)+' YoY',cur>=prev],['Top opportunity',top.b.name,'Score '+top.m.score,true],
   ['Fastest growing',fast.b.name,pct(fast.m.raw)+' YoY',fast.m.raw>=0],['Avg operator capex Δ',pct(cx),'latest 10-K vs prior',cx>=0],
   ['Proposed pipes',S.proj.length,S.proj.reduce((s,p)=>s+p.mi,0).toFixed(0)+' miles',true]];
  $('#kpis').innerHTML=k.map(([l,v,d,u])=>`<div class="card kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="d ${u?'up':'dn'}">${d}</div></div>`).join('');
}
function renderTable(all){
  let rows=all.filter(a=>a.b.name.toLowerCase().includes(S.filter));
  rows.sort((a,b)=>{const va=S.sort==='name'?a.b.name:a.m[S.sort],vb=S.sort==='name'?b.b.name:b.m[S.sort];return(va>vb?1:va<vb?-1:0)*(S.asc?1:-1)});
  $('#tbl tbody').innerHTML=rows.length?rows.map(({b,m})=>`<tr class="click ${S.sel===b.id?'selrow':''}" data-id="${b.id}"><td>${b.name}</td><td>${fmt(m.cur)}</td><td class="${m.raw>=0?'up':'dn'}">${pct(m.raw)}</td><td>${pct(m.capex)}</td><td>${(b.util*100).toFixed(0)}%</td><td><span class="pill" style="background:${color('score',m)}">${m.score}</span></td></tr>`).join(''):'<tr><td colspan="6" class="muted">No match.</td></tr>';
  $$('#tbl tbody tr.click').forEach(tr=>tr.addEventListener('click',()=>pickBasin(byId(tr.dataset.id))));
  $$('#tbl th').forEach(th=>th.textContent=th.textContent.replace(/ [▲▼]/,'')+(th.dataset.k===S.sort?(S.asc?' ▲':' ▼'):''));
}
function renderDetail(all){
  const a=all.find(x=>x.b.id===S.sel);if(!a)return;const{b,m}=a;
  $('#dTitle').textContent=b.name;
  const v=m.score>=70?['High — evaluate new takeaway','var(--bad)']:m.score>=45?['Watch — expansion candidate','var(--warn)']:['Low — capacity looks adequate','var(--good)'];
  $('#dBody').innerHTML=`<div class="row"><span>Opportunity score</span><b style="font-size:22px">${m.score}</b></div><div class="bar"><i style="width:${m.score}%;background:${color('score',m)}"></i></div>
   <p style="margin:8px 0;color:${v[1]};font-weight:600">${v[0]}</p>
   <div class="row muted"><span>Production (${MONTHS[S.month]})</span><b style="color:var(--text)">${fmt(m.cur)} kb/d</b></div>
   <div class="row muted"><span>Forecast +${$('#horizon').value} mo</span><b style="color:var(--text)">${fmt(m.fc)}</b></div>
   <div class="row muted"><span>Est. capacity*</span><b style="color:var(--text)">${fmt(m.capacity)}</b></div>
   <div class="row muted"><span>Shortfall</span><b style="color:${m.fc>m.capacity?'var(--bad)':'var(--good)'}">${m.fc>m.capacity?fmt(m.fc-m.capacity)+' kb/d':'None'}</b></div>
   <div class="muted" style="margin-top:4px">Operators tracked: ${b.ops.length?b.ops.join(', '):'none (uses average)'}</div>`;
  const c=$('#chart');c.innerHTML='';const hor=+$('#horizon').value,act=m.h.slice(0,S.month+1),last=act[act.length-1];
  const g=Math.pow(1+Math.max(-.2,Math.min(.5,m.growth)),1/12),fc=[...Array(hor+1)].map((_,i)=>last*Math.pow(g,i));
  const vals=[...act,...fc,m.capacity],lo=Math.min(...vals)*.95,hi=Math.max(...vals)*1.05||1,N=act.length+hor;
  const X=i=>34+i*(290/(N-1||1)),Y=v=>150-(v-lo)/((hi-lo)||1)*135;
  for(let i=0;i<4;i++){const vv=lo+(hi-lo)*i/3;c.appendChild(el('line',{x1:34,x2:325,y1:Y(vv),y2:Y(vv),stroke:'var(--line)'}));const t=el('text',{x:0,y:Y(vv)+4,'font-size':9,fill:'var(--muted)'});t.textContent=fmt(vv);c.appendChild(t)}
  c.appendChild(el('line',{x1:34,x2:325,y1:Y(m.capacity),y2:Y(m.capacity),stroke:'var(--bad)','stroke-dasharray':'4 3','stroke-width':1.5}));
  c.appendChild(el('polyline',{points:act.map((v,i)=>X(i)+','+Y(v)).join(' '),fill:'none',stroke:'var(--accent)','stroke-width':2}));
  c.appendChild(el('polyline',{points:fc.map((v,i)=>X(act.length-1+i)+','+Y(v)).join(' '),fill:'none',stroke:'#a855f7','stroke-width':2,'stroke-dasharray':'5 3'}));
  [[34,MONTHS[0],'start'],[X(act.length-1),MONTHS[S.month],'middle']].forEach(([x,s,a])=>{const t=el('text',{x,y:166,'font-size':9,fill:'var(--muted)','text-anchor':a});t.textContent=s;c.appendChild(t)});
  const sig=[];
  if(m.util>1)sig.push(['🔴',`Forecast exceeds estimated takeaway by ${((m.util-1)*100).toFixed(0)}% — new pipe or expansion may be needed.`]);
  else if(m.util>.9)sig.push(['🟠',`Takeaway forecast ${(m.util*100).toFixed(0)}% full — tightening.`]);
  else sig.push(['🟢',`Takeaway has headroom (${(m.util*100).toFixed(0)}% forecast utilization).`]);
  sig.push([m.raw>=0?'📈':'📉',`Actual production ${pct(m.raw)} over the last 12 months (EIA).`]);
  sig.push(['💰',`Operator capex ${pct(b.cap)} in the latest 10-K vs. prior year (SEC).`]);
  if(m.spread>2)sig.push(['💲',`Implied basis widening ~$${m.spread.toFixed(1)}/bbl.`]);
  $('#signals').innerHTML=sig.map(s=>`<div class="sig"><span>${s[0]}</span><span>${s[1]}</span></div>`).join('');
}
function renderCapex(){
  const c=$('#capChart');c.innerHTML='';const rows=D.capex;if(!rows.length){$('#capLeg').textContent='No capex data';return}
  const tk=[...new Set(rows.map(r=>r.t))],yr=[...new Set(rows.map(r=>r.y))].sort(),max=Math.max(...rows.map(r=>r.v))*1.1||1;
  const cols=['#3ea6ff','#22c55e','#f59e0b','#ef4444','#a855f7','#14b8a6'],gw=600/yr.length,bw=(gw-14)/tk.length;
  for(let i=0;i<4;i++){const v=max*i/3,y=180-v/max*165;c.appendChild(el('line',{x1:30,x2:635,y1:y,y2:y,stroke:'var(--line)'}));const t=el('text',{x:0,y:y+4,'font-size':10,fill:'var(--muted)'});t.textContent=v.toFixed(0);c.appendChild(t)}
  yr.forEach((y,i)=>{tk.forEach((t,j)=>{const r=rows.find(r=>r.t===t&&r.y===y);if(!r)return;const h=r.v/max*165;
    const rect=el('rect',{x:34+i*gw+j*bw,y:180-h,width:bw-2,height:h,fill:cols[j%6],rx:2});tipOn(rect,()=>`<b>${t} ${y}</b><br>$${r.v}B`);c.appendChild(rect)});
    const tx=el('text',{x:34+i*gw+(gw-14)/2,y:196,'font-size':10,fill:'var(--muted)','text-anchor':'middle'});tx.textContent=y;c.appendChild(tx)});
  $('#capLeg').innerHTML=tk.map((t,j)=>`<span><i class="sw" style="background:${cols[j%6]}"></i>${t}</span>`).join('');
}
function renderProjects(){
  const cpm=Math.max(.5,Math.min(20,+$('#cpm').value||4));S.proj.forEach(p=>p.cost=p.mi*cpm);
  $('#projects').innerHTML=S.proj.length?S.proj.map((p,i)=>`<div class="p"><span><b>${byId(p.a).name} → ${byId(p.b).name}</b><br><span class="muted">${p.mi.toFixed(0)} mi · ~$${(p.cost/1000).toFixed(2)}B</span></span><button type="button" data-i="${i}" aria-label="Remove">✕</button></div>`).join('')+`<div class="row" style="margin-top:8px"><b>Total</b><b>$${(S.proj.reduce((s,p)=>s+p.cost,0)/1000).toFixed(2)}B</b></div>`:'<div class="muted" style="margin-top:8px">None yet — use ✏️ Propose pipe.</div>';
  $$('#projects button[data-i]').forEach(bt=>bt.addEventListener('click',()=>{S.proj.splice(+bt.dataset.i,1);render()}));
}
function pickBasin(b){if(S.draw){S.pick=b.id;toast(`Start: ${b.name}. Now click a hub ◆`)}S.sel=b.id;render()}
function pickHub(h){if(!S.draw)return toast(h.name);if(!S.pick)return toast('Click a state first');const A=byId(S.pick),mi=Math.hypot(A.x-h.x,A.y-h.y)*MI_PER_PX*1.15;S.proj.push({a:S.pick,b:h.id,mi});S.pick=null;toast(`Added ${mi.toFixed(0)}-mile pipe`);render()}
function render(){
  const all=B.map(b=>({b,m:metrics(b)}));
  $('#monthLbl').textContent=MONTHS[S.month];$('#asof').textContent='EIA data through '+MONTHS[L];
  $('#wtiLbl').textContent='$'+$('#wti').value+'/bbl';$('#capexLbl').textContent=(+$('#capexAdj').value>0?'+':'')+$('#capexAdj').value+'%';$('#horLbl').textContent=$('#horizon').value+' months';
  renderMap(all);renderKPIs(all);renderTable(all);renderDetail(all);renderProjects();
}
function buildWeights(){const nm={growth:'Production growth',capex:'Capex trend',util:'Takeaway utilization',spread:'Price spread'};
  $('#weights').innerHTML=Object.keys(W).map(k=>`<label for="w_${k}">${nm[k]}: <b id="wl_${k}">${W[k]}</b></label><input type="range" id="w_${k}" min="0" max="50" value="${W[k]}">`).join('');
  Object.keys(W).forEach(k=>$('#w_'+k).addEventListener('input',e=>{W[k]=+e.target.value;$('#wl_'+k).textContent=W[k];render()}))}
$('#month').max=L;$('#month').value=L;$('#histLbl').textContent=MONTHS.length+'-month history';
$$('#layer button').forEach(b=>b.addEventListener('click',()=>{$$('#layer button').forEach(x=>x.classList.remove('on'));b.classList.add('on');S.layer=b.dataset.v;render()}));
$('#month').addEventListener('input',e=>{S.month=+e.target.value;render()});
['#wti','#capexAdj','#horizon','#cpm'].forEach(s=>$(s).addEventListener('input',render));
let timer=null;$('#play').addEventListener('click',()=>{if(timer){clearInterval(timer);timer=null;$('#play').textContent='▶ Play';return}
  if(S.month>=L)S.month=Math.min(12,L);$('#play').textContent='⏸ Pause';
  timer=setInterval(()=>{S.month++;$('#month').value=S.month;render();if(S.month>=L){clearInterval(timer);timer=null;$('#play').textContent='▶ Play'}},300)});
$('#tCorr').addEventListener('click',e=>{S.corr=!S.corr;e.target.classList.toggle('on');render()});
$('#tDraw').addEventListener('click',e=>{S.draw=!S.draw;S.pick=null;e.target.classList.toggle('on');$('#map').classList.toggle('draw');$('#drawHint').style.display=S.draw?'block':'none'});
$$('#tbl th').forEach(th=>th.addEventListener('click',()=>{const k=th.dataset.k;if(S.sort===k)S.asc=!S.asc;else{S.sort=k;S.asc=k==='name'}render()}));
$('#search').addEventListener('input',e=>{S.filter=e.target.value.toLowerCase().trim();render()});
$('#theme').addEventListener('click',()=>document.body.classList.toggle('light'));
$('#resetW').addEventListener('click',()=>{W={...WDEF};buildWeights();render()});
$('#csv').addEventListener('click',()=>{const rows=[['State','kb/d','12m growth','Capex chg','Util (assumed)','Score']].concat(B.map(b=>{const m=metrics(b);return[b.name,m.cur.toFixed(1),m.raw.toFixed(3),m.capex.toFixed(3),b.util,m.score]}));
  const a=document.createElement('a');a.href='data:text/csv;charset=utf-8,'+encodeURIComponent(rows.map(r=>r.map(v=>`"${v}"`).join(',')).join('\n'));a.download='state_ranking.csv';a.click()});
buildWeights();renderCapex();render();
})();
</script>
'''

page = HTML.replace("__DATA__", json.dumps(DATA))
if hasattr(st, "iframe"):          # newer Streamlit
    st.iframe(page, height=1900)
else:                              # older Streamlit
    components.html(page, height=1900, scrolling=True)
