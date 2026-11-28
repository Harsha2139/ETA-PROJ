// Pretrained model page: predicts DEPTH (m) and STATUS (Normal/Warning/Critical) with no upload needed.
// Model comes from js/pretrained_model.js (made by train_model.py). Evaluates scikit-learn trees directly.
const PM=typeof PRETRAINED!=="undefined"?PRETRAINED:null;
function pmTree(t,x){let n=0;while(t.l[n]!==-1)n=x[t.f[n]]<=t.t[n]?t.l[n]:t.r[n];return t.v[n]}
function pmDepth(x){return PM.depth.trees.reduce((s,t)=>s+PM.depth.lr*pmTree(t,x),PM.depth.init)}
function pmStatus(x){const raw=PM.status.init.slice();PM.status.trees.forEach(st=>st.forEach((t,k)=>raw[k]+=PM.status.lr*pmTree(t,x)));
 const mx=Math.max(...raw),e=raw.map(v=>Math.exp(v-mx)),z=e.reduce((a,b)=>a+b,0),p=e.map(v=>v/z),i=p.indexOf(Math.max(...p));return{label:PM.classes[i],proba:p}}
function pmX(rain,temp,prev,m,lat,lon){return[rain,temp,prev,Math.sin(6.283185307179586*m/12),Math.cos(6.283185307179586*m/12),lat,lon]}
function initQuick(){const g=i=>document.getElementById(i);if(!PM){g("q_out").innerHTML='<div class="alert">Pretrained model file js/pretrained_model.js is missing. Run: python train_model.py</div>';return}
 const mo=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],ds=Object.keys(PM.districts);
 g("q_note").innerHTML=(PM.demo?'<div class="alert">⚠ <b>DEMO model.</b> Trained on synthetic (invented) data, so numbers are illustrative, not real groundwater forecasts. Retrain on your real data with <code>python train_model.py --csv yourdata.csv</code>.</div>':'')+
  `<small>Source: ${PM.source}. Held-out test: depth R² ${PM.metrics.r2}, MAE ${PM.metrics.mae} m, RMSE ${PM.metrics.rmse} m; status accuracy ${(PM.metrics.accuracy*100).toFixed(1)}% (${PM.metrics.test_rows} test rows). Status limits: Warning from ${PM.thresholds.warn} m, Critical above ${PM.thresholds.crit} m.</small>`;
 g("q_d").innerHTML=(ds.length?ds.map((d,i)=>`<option value="${d}">${d}</option>`).join(""):"")+'<option value="">Custom location (enter lat/lon)</option>';
 g("q_m").innerHTML=mo.map((v,i)=>`<option value="${i}">${v}</option>`).join("");g("q_m").value=new Date().getMonth();
 const sync=()=>{const c=PM.districts[g("q_d").value];if(c){g("q_la").value=c[0];g("q_lo").value=c[1]}g("q_la").disabled=g("q_lo").disabled=!!c};
 const run=()=>{const v=id=>+g(id).value,x=pmX(v("q_r"),v("q_t"),v("q_p"),v("q_m"),v("q_la"),v("q_lo"));if(x.some(n=>!isFinite(n)))return g("q_out").innerHTML='<div class="alert">Fill in every number.</div>';
  const dep=pmDepth(x),s=pmStatus(x),C={Normal:"#16a34a",Warning:"#f97316",Critical:"#e11d48"},R=PM.ranges,out=x.some((n,j)=>j!=3&&j!=4&&(n<R.min[j]-1e-9||n>R.max[j]+1e-9));
  g("q_out").innerHTML=`<div>Predicted depth to water</div><div class="big">${dep.toFixed(2)} m</div><span class="tag ${s.label}">${s.label}</span> <small>(confidence ${(Math.max(...s.proba)*100).toFixed(0)}%)</small>
  <div style="margin-top:8px">${PM.classes.map((c,i)=>`<div style="display:flex;align-items:center;gap:8px;font-size:.8rem"><span style="width:60px">${c}</span><span style="flex:1;background:var(--grid);border-radius:6px;height:8px"><span style="display:block;width:${(s.proba[i]*100).toFixed(0)}%;height:8px;border-radius:6px;background:${C[c]}"></span></span><span>${(s.proba[i]*100).toFixed(0)}%</span></div>`).join("")}</div>`+
  (out?'<div class="alert">⚠ One or more inputs are outside the range the model was trained on, so treat this prediction with caution.</div>':"");
  const RM=Math.max(300,R.max[0]),xs=[...Array(26).keys()].map(i=>i*RM/25),ys=xs.map(r=>pmDepth(pmX(r,v("q_t"),v("q_p"),v("q_m"),v("q_la"),v("q_lo")))),lo=Math.min(...ys),hi=Math.max(...ys),pd=Math.max((hi-lo)*.15,.2),W=640,H=260,L=48,T=12,B=30,
  X=r=>L+(W-L-12)*r/RM,Y=d=>T+(H-T-B)*(1-(d-(lo-pd))/(hi-lo+2*pd));
  g("q_what").innerHTML=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;font-size:11px"><polyline fill="none" stroke="#4f46e5" stroke-width="3" points="${xs.map((r,i)=>X(r)+","+Y(ys[i])).join(" ")}"/><line x1="${X(v("q_r"))}" x2="${X(v("q_r"))}" y1="${T}" y2="${H-B}" stroke-dasharray="4 4" style="stroke:var(--muted)"/><circle cx="${X(v("q_r"))}" cy="${Y(dep)}" r="6" fill="#4f46e5" stroke="#fff" stroke-width="2"/>
  <text x="${L-6}" y="${T+8}" text-anchor="end" style="fill:var(--muted)">${(hi+pd).toFixed(1)}</text><text x="${L-6}" y="${H-B}" text-anchor="end" style="fill:var(--muted)">${(lo-pd).toFixed(1)}</text><text x="${(L+W)/2}" y="${H-6}" text-anchor="middle" style="fill:var(--muted)">Rainfall (mm) →  predicted depth (m)</text></svg>`};
 g("q_d").onchange=()=>{sync();run()};["q_m","q_r","q_t","q_p","q_la","q_lo"].forEach(i=>g(i).oninput=run);
 g("q_m").onchange=()=>{const m=+g("q_m").value;g("q_r").value=[25,10,12,25,55,45,70,100,120,260,300,130][m];g("q_t").value=[26,27.5,29.5,32,33.5,32,31,30.5,30,28.5,27,26][m];run()};
 g("q_m").onchange();sync();run()}
function quickNav(){const n=document.getElementById("nav");n.style.display="";n.innerHTML='<button data-q="quick">⚡ Pretrained model</button><button data-q="upload">⬆️ Upload Data</button>';
 n.onclick=e=>{const k=e.target.dataset.q;if(!k)return;document.querySelectorAll("section").forEach(s=>s.classList.toggle("on",s.id==k));n.querySelectorAll("button").forEach(b=>b.classList.toggle("on",b.dataset.q==k))};
 n.querySelector("button").click()}
initQuick();
