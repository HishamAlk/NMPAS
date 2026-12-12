'use strict';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let token='',records=[],evaluation=null,currentPage='overview',exhibitMode=false;
const invitation=new URLSearchParams(location.search).get('invite')||'';
if(invitation && /^[A-Za-z0-9_-]{32,128}$/.test(invitation)) {
  // A persistent invite is a bearer secret. Do not store it in the service worker.
  document.querySelector('link[rel="manifest"]').href='/manifest.webmanifest?invite='+encodeURIComponent(invitation);
}
function onlineState(){
  const banner=$('#connectionBanner');
  if(!navigator.onLine){banner.textContent='Offline: only the app shell is available. Live results require the NMPAS laptop server.';banner.classList.remove('hidden');return;}
  banner.classList.add('hidden');
}
function configureExhibition(){
  document.body.classList.toggle('exhibition-mode',exhibitMode);
  // Initially hidden in HTML to avoid guest-side flicker before /api/status.
  // Only the locally authenticated admin interface exposes manual Ping.
  $('#refreshLive').classList.toggle('hidden',exhibitMode);
  if(exhibitMode){
    $('#uploadCard').classList.add('hidden');$('#clearCard').classList.add('hidden');$('#export').classList.add('hidden');
    $('#data .section-head p').textContent='Run a controlled demonstration using the selected model. Administrative controls are disabled on guest devices.';
    $('#alerts .section-head p').textContent='Abnormal Random Forest predictions shared by the lab server. Guests cannot change alert acknowledgements.';
    message('Exhibition mode: synthetic/benchmark demonstration. Upload, acknowledgement and deletion are disabled.');
  }
}
function setupPWA(){
  onlineState();window.addEventListener('online',onlineState);window.addEventListener('offline',onlineState);
  if('serviceWorker' in navigator && window.isSecureContext){
    navigator.serviceWorker.register('/sw.js',{scope:'/'}).catch(()=>{});
  }
  const standalone=window.matchMedia('(display-mode: standalone)').matches || navigator.standalone===true;
  let dismissed=false;try{dismissed=!!sessionStorage.getItem('nmpas_install_dismissed');}catch(e){}
  if(standalone||dismissed)return;
  const ua=navigator.userAgent;
  if(/iPad|iPhone|iPod/.test(ua) && !/CriOS|FxiOS/.test(ua)){
    $('#installText').textContent='In Safari, tap Share and choose Add to Home Screen. Or keep using the browser.';
  }else if(/Android/.test(ua)){
    $('#installText').textContent='In Chrome, open the browser menu and choose Install app or Add to Home screen.';
  }else{return;}
  $('#installHelp').classList.remove('hidden');
  $('#dismissInstall').onclick=()=>{try{sessionStorage.setItem('nmpas_install_dismissed','1');}catch(e){}$('#installHelp').classList.add('hidden');};
}
setupPWA();
const titles={overview:'Network overview',alerts:'Alert center',models:'Model laboratory',data:'Data sources',live:'Live Network'};
const features=['round_trip_time_ms','packet_loss_rate_percent','jitter_average_ms','interface_utilization_percent','bytes_per_second','response_time_ms','device_reachability_status','throughput_mbps','packets_per_second'];
function message(text,error=false){$('#message').textContent=text;$('#message').classList.toggle('error',error);}
async function api(path,body){
 const headers={'X-NMPAS-Invite':invitation};
 const options=body?{method:'POST',headers:{...headers,'Content-Type':'application/json','X-NMPAS-Token':token},body:JSON.stringify(body)}:{headers};
 let r;
 try{r=await fetch(path,options);}catch(e){onlineState();throw new Error('Cannot reach the NMPAS server. Check the laptop, internet and tunnel.');}
 let data;try{data=await r.json();}catch(e){throw new Error('Unexpected server response');}
 if(!r.ok)throw new Error(data.error||'Request failed');return data;
}
// Move the same navigation element outside the glass header on phones.
// Safari can treat fixed descendants of a filtered ancestor as locally positioned.
const workspaceNav=$('.workspace-nav'), desktopNavAnchor=document.createComment('desktop navigation anchor');
workspaceNav.before(desktopNavAnchor);
const mobileLayout=window.matchMedia('(max-width: 700px), (max-width: 1000px) and (max-height: 500px) and (pointer: coarse)');
function syncWorkspaceLayout(){
  if(mobileLayout.matches){
    if(workspaceNav.parentElement!==document.body)document.body.append(workspaceNav);
  }else if(workspaceNav.parentElement===document.body){
    desktopNavAnchor.after(workspaceNav);
  }
}
if(mobileLayout.addEventListener)mobileLayout.addEventListener('change',syncWorkspaceLayout);
else mobileLayout.addListener(syncWorkspaceLayout);
syncWorkspaceLayout();
// Appearance is local to this browser; no server records or invitations are changed.
const appearanceDefaults={theme:'dark-glass',wallpaper:'aurora',motion:true};
let appearance={...appearanceDefaults};
try{const saved=JSON.parse(localStorage.getItem('nmpas_appearance_v1')||'{}');
  if(['classic','glass','dark-glass'].includes(saved.theme))appearance.theme=saved.theme;
  if(['aurora','sunset','ocean'].includes(saved.wallpaper))appearance.wallpaper=saved.wallpaper;
  if(typeof saved.motion==='boolean')appearance.motion=saved.motion;
}catch(e){}
let navigationVersion=0,exitAnimation=null,entranceAnimations=[];
const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
function motionAllowed(){return appearance.theme!=='classic'&&appearance.motion&&!reducedMotion.matches&&typeof Element.prototype.animate==='function';}
function cancelEntrance(){entranceAnimations.forEach(a=>a.cancel());entranceAnimations=[];}
function applyAppearance(){
  document.body.dataset.theme=appearance.theme;document.body.dataset.wallpaper=appearance.wallpaper;
  document.body.dataset.motion=appearance.motion?'on':'off';
  $('#themePicker').value=appearance.theme;$('#wallpaperPicker').value=appearance.wallpaper;$('#motionPicker').checked=appearance.motion;
  $('#wallpaperPicker').disabled=appearance.theme==='classic';$('#motionPicker').disabled=appearance.theme==='classic';
  $('meta[name="theme-color"]').content=appearance.theme==='dark-glass'?'#101c30':appearance.theme==='glass'?'#dce8f4':'#102b36';
  if(!motionAllowed()){cancelEntrance();if(exitAnimation)exitAnimation.finish();}
}
function saveAppearance(){try{localStorage.setItem('nmpas_appearance_v1',JSON.stringify(appearance));}catch(e){}applyAppearance();}
$('#themePicker').onchange=e=>{appearance.theme=e.target.value;saveAppearance();enterPage($('#'+currentPage));};
$('#wallpaperPicker').onchange=e=>{appearance.wallpaper=e.target.value;saveAppearance();};
$('#motionPicker').onchange=e=>{appearance.motion=e.target.checked;saveAppearance();};
$('#appearance').addEventListener('toggle',()=>{
  if(!$('#appearance').open||!motionAllowed())return;
  $('.appearance-panel').animate([{transform:'translateY(7px) scale(.98)'},{transform:'none'}],{duration:220,easing:'cubic-bezier(.2,.8,.2,1)'});
  [...$('.appearance-panel').children].forEach((el,i)=>el.animate([{opacity:0,transform:'translateY(7px)'},{opacity:1,transform:'none'}],{duration:240,delay:i*28,easing:'ease-out',fill:'backwards'}));
});
document.addEventListener('pointerdown',e=>{if(!$('#appearance').contains(e.target))$('#appearance').open=false;});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#appearance').open){$('#appearance').open=false;$('#appearance summary').focus();}});
if(reducedMotion.addEventListener)reducedMotion.addEventListener('change',applyAppearance);
applyAppearance();
function enterPage(section){
  cancelEntrance();if(!motionAllowed()||!section)return;
  // Animate persistent card containers, not their periodically replaced charts/rows.
  const items=[...section.children].flatMap(el=>el.matches('.kpis,.charts')?[...el.children]:[el]).filter(el=>!el.classList.contains('hidden'));
  entranceAnimations=items.map((el,i)=>el.animate([
    {opacity:0,transform:'translateY(16px) scale(.985)'},
    {opacity:1,transform:'none'}
  ],{duration:440,delay:Math.min(i,9)*48,easing:'cubic-bezier(.18,.85,.23,1)',fill:'backwards'}));
  const title=$('#pageTitle');entranceAnimations.push(title.animate([{opacity:.25,transform:'translateY(5px)'},{opacity:1,transform:'none'}],{duration:270,easing:'ease-out'}));
}
function showPage(name){
  currentPage=name;document.body.classList.toggle('live-page',name==='live');
  document.querySelectorAll('.page').forEach(x=>x.classList.toggle('hidden',x.id!==name));
  document.querySelectorAll('nav button').forEach(x=>{const active=x.dataset.page===name;x.classList.toggle('active',active);if(active)x.setAttribute('aria-current','page');else x.removeAttribute('aria-current');});
  $('#pageTitle').textContent=titles[name];if(name==='live')refreshLive();
}
function page(name){
  if(!Object.hasOwn(titles,name))return;
  const version=++navigationVersion;
  if(exitAnimation){exitAnimation.cancel();exitAnimation=null;}
  if(name===currentPage){if(name==='live')refreshLive();return;}
  cancelEntrance();
  const old=$('#'+currentPage);
  const commit=()=>{if(version!==navigationVersion)return;exitAnimation=null;showPage(name);enterPage($('#'+name));};
  if(!motionAllowed()||!old){commit();return;}
  const anim=old.animate([{opacity:1,transform:'none'},{opacity:0,transform:'translateY(-7px) scale(.995)'}],{duration:125,easing:'ease-in',fill:'forwards'});
  exitAnimation=anim;anim.onfinish=()=>{anim.cancel();commit();};
}
enterPage($('#overview'));
const kind=()=>$('#dataset').value;
const fmt=(v,d=1)=>v==null||!Number.isFinite(v)?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:d});
function average(key){const x=records.map(r=>r.payload[key]).filter(v=>typeof v==='number'&&Number.isFinite(v));return x.length?x.reduce((a,b)=>a+b,0)/x.length:null;}
function chart(id,key,color='#168b8c',unit=''){const el=$(id);const values=records.slice(-180).map(r=>r.payload[key]);if(!values.some(v=>typeof v==='number'&&Number.isFinite(v))){el.innerHTML='<div class="empty">No compatible data yet · use Data sources to load a dataset</div>';return;}
 const w=650,h=170,p={l:48,r:18,t:15,b:28},valid=values.filter(v=>typeof v==='number'&&Number.isFinite(v)),max=Math.max(...valid,1)*1.12;
 const x=i=>p.l+i*(w-p.l-p.r)/Math.max(values.length-1,1),y=v=>h-p.b-v/max*(h-p.t-p.b);let path='',open=false;
 values.forEach((v,i)=>{if(typeof v!=='number'||!Number.isFinite(v)){open=false;return;}path+=(open?'L':'M')+x(i).toFixed(1)+','+y(v).toFixed(1)+' ';open=true;});
 let grid='';for(let i=0;i<=3;i++){const v=max*i/3;grid+=`<line x1="${p.l}" x2="${w-p.r}" y1="${y(v)}" y2="${y(v)}" stroke="#edf2f3"/><text x="${p.l-8}" y="${y(v)+3}" text-anchor="end" fill="#92a3aa" font-size="9">${fmt(v,0)}</text>`;}
 el.innerHTML=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(key)} over latest ${values.length} records">${grid}<path d="${path}" fill="none" stroke="${color}" stroke-width="2.2"/><text x="${p.l}" y="${h-5}" fill="#91a1a7" font-size="9">earlier samples</text><text x="${w-p.r}" y="${h-5}" text-anchor="end" fill="#91a1a7" font-size="9">latest ${values.length} · ${esc(unit)}</text></svg>`;}
function table(rows,alerts=false){if(!rows.length)return '<div class="empty">No records to display.</div>';
 return `<table><thead><tr><th>Record / source</th><th>Classification</th><th>Confidence</th><th>Evidence outside normal range</th>${alerts?'<th>Status</th>':''}</tr></thead><tbody>`+rows.map(r=>`<tr><td>${esc(r.device_id)}<small>${esc(r.timestamp.slice(0,19).replace('T',' '))}</small><small>${esc(r.source)} · #${r.id}</small></td><td><span class="badge ${esc(r.severity)}">${esc(r.prediction)}</span></td><td>${fmt(r.confidence*100)}%</td><td class="evidence">${r.evidence.length?r.evidence.map(e=>`${esc(e.feature)}: <b>${fmt(e.value,2)}</b>`).join('<br>'):'Within baseline ranges'}</td>${alerts?`<td>${r.acknowledged?'Acknowledged':`<button class="ack" data-ack="${r.id}">Acknowledge</button>`}</td>`:''}</tr>`).join('')+'</tbody></table>';}
function render(){const custom=kind()==='custom',abnormal=records.filter(r=>r.prediction!=='Normal');$('#kpi3').textContent=fmt(abnormal.length,0);$('#kpi3Sub').textContent=`of ${records.length} displayed records`;$('#navCount').textContent=abnormal.filter(r=>!r.acknowledged).length;
 if(custom){$('#kpi1Label').textContent='Mean latency';$('#kpi1').textContent=fmt(average('round_trip_time_ms'));$('#kpi1Sub').textContent='ms · displayed records';$('#kpi2Label').textContent='Mean packet loss';$('#kpi2').textContent=fmt(average('packet_loss_rate_percent'));$('#kpi2Sub').textContent='% · displayed records';let latest={};records.forEach(r=>latest[r.device_id]=r);const devices=Object.values(latest);$('#kpi4Label').textContent='Latest device reachability';$('#kpi4').textContent=devices.length?`${devices.filter(r=>r.payload.device_reachability_status===1).length}/${devices.length}`:'—';$('#kpi4Sub').textContent='latest reading per displayed device';
 $('#chart1Title').textContent='Latency';$('#chart1Sub').textContent='Round trip time · milliseconds';$('#chart2Title').textContent='Bandwidth utilization';$('#chart2Sub').textContent='Interface capacity used · %';$('#chart3Title').textContent='Packet loss · %';$('#chart4Title').textContent='Jitter · ms';chart('#chart1','round_trip_time_ms','#178b8b','ms');chart('#chart2','interface_utilization_percent','#629ab4','%');chart('#chart3','packet_loss_rate_percent','#c58b49','%');chart('#chart4','jitter_average_ms','#8c83b0','ms');
 }else{const cic=kind()==='cicids2017',k1=cic?'Flow Bytes/s':'src_bytes',k2=cic?'Flow Packets/s':'dst_bytes';$('#kpi1Label').textContent=cic?'Mean flow rate':'Mean source bytes';$('#kpi1').textContent=fmt(average(k1));$('#kpi1Sub').textContent=cic?'bytes/s · flow metric':'bytes · per connection';$('#kpi2Label').textContent=cic?'Mean packet rate':'Mean destination bytes';$('#kpi2').textContent=fmt(average(k2));$('#kpi2Sub').textContent=cic?'packets/s · flow metric':'bytes · per connection';$('#kpi4Label').textContent='Analyzed records';$('#kpi4').textContent=fmt(records.length,0);$('#kpi4Sub').textContent='benchmark samples · no device reachability';$('#chart1Title').textContent=cic?'Flow byte rate':'Source bytes';$('#chart1Sub').textContent='Benchmark record order · not live time';$('#chart2Title').textContent=cic?'Flow packet rate':'Destination bytes';$('#chart2Sub').textContent='Benchmark record order';$('#chart3Title').textContent='Duration · '+(cic?'µs':'s');$('#chart4Title').textContent=cic?'Forward packet count':'Connection count';chart('#chart1',k1);chart('#chart2',k2,'#629ab4');chart('#chart3',cic?'Flow Duration':'duration','#c58b49');chart('#chart4',cic?'Total Fwd Packets':'count','#8c83b0');}
 $('#recent').innerHTML=table(records.slice(-8).reverse());renderAlerts();}
function renderAlerts(){const x=records.filter(r=>r.prediction!=='Normal'&&(!$('#unack').checked||!r.acknowledged)).reverse();$('#alertTable').innerHTML=table(x,!exhibitMode);}
function renderEvaluation(){if(!evaluation){$('#modelTable').innerHTML='<div class="empty">No trained model evaluation available.</div>';$('#importance').innerHTML='';$('#confusion').innerHTML='';$('#split').textContent='No completed experiment';$('#evalCounts').innerHTML='';$('#selection').textContent='';$('#novelty').textContent='';return;}
 const e=evaluation;$('#split').textContent=e.split;$('#evalCounts').innerHTML=Object.entries(e.counts).map(([k,v])=>`<span><strong>${fmt(v,0)}</strong>${esc(k)}</span>`).join('');
 $('#modelTable').innerHTML='<table><thead><tr><th>Model</th><th>Accuracy</th><th>Precision macro</th><th>Recall macro</th><th>F1 macro</th><th>False positive</th><th>Batch ms / row</th></tr></thead><tbody>'+Object.entries(e.models).map(([name,r])=>`<tr><td><b>${esc(name.replaceAll('_',' '))}</b>${name==='random_forest'?'<small>Deployed primary model</small>':''}</td>${['accuracy','precision_macro','recall_macro','f1_macro','false_positive_rate'].map(k=>`<td>${r.test[k]==null?'N/A':fmt(r.test[k]*100,2)+'%'}</td>`).join('')}<td>${fmt(r.milliseconds_per_record_batch,3)}</td></tr>`).join('')+'</tbody></table>';
 const max=e.feature_importance[0]?.importance||1;$('#importance').innerHTML=e.feature_importance.slice(0,10).map(r=>`<div class="bar-row"><span class="bar-name" title="${esc(r.feature)}">${esc(r.feature)}</span><div class="bar-track"><div class="bar-fill"></div></div><span class="bar-value">${fmt(r.importance*100)}%</span></div>`).join('');
 // Inline style for proportional bars is allowed through CSSOM under the page CSP.
 document.querySelectorAll('.bar-fill').forEach((el,i)=>el.style.width=e.feature_importance[i].importance/max*100+'%');
 const t=e.models.random_forest.test;$('#confusion').innerHTML='<table><thead><tr><th>Actual ↓</th>'+t.labels.map(l=>`<th>${esc(l)}</th>`).join('')+'</tr></thead><tbody>'+t.confusion_matrix.map((row,i)=>`<tr><th>${esc(t.labels[i])}</th>${row.map(v=>`<td>${fmt(v,0)}</td>`).join('')}</tr>`).join('')+'</tbody></table>';
 $('#selection').textContent=`Best validation macro F1: ${e.best_validation_model.replaceAll('_',' ')}. Random Forest is deployed according to the project design. ${e.cleaning.removed_duplicates_or_conflicts} duplicate/conflicting training-source records removed; ${e.cleaning.test_overlap_removed} overlapping test records removed. Preprocessing is fitted on training data only.`;
 $('#novelty').textContent=`Isolation Forest comparison: anomaly F1 ${fmt(e.isolation_forest.test.anomaly_f1*100,2)}%; false positive rate ${fmt(e.isolation_forest.test.false_positive_rate*100,2)}%. Its threshold is calibrated on normal validation records. It is a separate novelty signal, not the source of class labels.`;}
async function refresh(resetDevices=false){try{const d=await api('/api/history?dataset='+kind()+'&limit=500'+($('#device').value?'&device='+encodeURIComponent($('#device').value):''));records=d.records;$('#historyCaption').textContent=`Showing latest ${d.returned} of ${d.total.toLocaleString()} stored records · record order`;
 if(resetDevices){const ids=[...new Set(records.map(r=>r.device_id))];$('#device').innerHTML='<option value="">All devices</option>'+ids.map(x=>`<option>${esc(x)}</option>`).join('');}
 render();}catch(e){message(e.message,true);}}
async function changeDataset(){const c=kind()==='custom';$('#device').value='';$('#sourceNotice').textContent=c?'SIMULATION / UPLOADED DATA':'PUBLIC BENCHMARK / OFFLINE REPLAY';$('#scopeNotice').textContent=c?'Performance data uses seven scenario classes. Synthetic readings demonstrate the workflow; they are not measurements from a production network.':'Traffic benchmark detects normal versus abnormal flows. Direct latency, jitter and device availability are not measured by this dataset.';$('#demoDescription').textContent=c?'Load independent simulated episodes covering all seven performance conditions. Each replay creates new history records.':'Replay 200 included benchmark records through the trained classifier. This is an inference demonstration, not a new held-out evaluation.';$('#schema').textContent=c?'Required columns: '+features.join(', ')+'. Reachability: 0/1 or Reachable/Unreachable. Optional: timestamp, device_id, label.':kind()==='nsl_kdd'?'Original NSL-KDD TXT format: 41 input fields, label and difficulty (43 columns, no header).':'Original CICIDS2017 machine-learning CSV headers. Flow identifiers, addresses, ports and labels are excluded from model inputs.';$('#export').href='/api/export?dataset='+kind();$('#upload').value='';$('#analyze').disabled=true;$('#filename').textContent='';message('');await refresh(true);try{evaluation=await api('/api/evaluation?dataset='+kind());}catch(e){evaluation=null;message(e.message,true);}renderEvaluation();}
document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>page(b.dataset.page));document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>page(b.dataset.go));$('#refresh').onclick=()=>refresh();$('#device').onchange=()=>refresh();$('#dataset').onchange=changeDataset;$('#unack').onchange=renderAlerts;
$('#alertTable').onclick=async event=>{if(exhibitMode)return;const b=event.target.closest('[data-ack]');if(!b)return;try{await api('/api/ack',{id:Number(b.dataset.ack)});await refresh();message('Alert acknowledged.');}catch(e){message(e.message,true);}};
$('#demo').onclick=async()=>{const b=$('#demo');b.disabled=true;message('Running model inference…');try{const r=await api('/api/demo',{dataset:kind()});await refresh(true);page('overview');message(`Saved ${r.count} records · ${r.anomalies} abnormal predictions · ${fmt(r.processing_ms,0)} ms processing (excluding database write and network).`);}catch(e){message(e.message,true);}finally{b.disabled=false;}};
$('#upload').onchange=()=>{const f=$('#upload').files[0];$('#filename').textContent=f?f.name:'';$('#analyze').disabled=!f;};
$('#analyze').onclick=async()=>{const b=$('#analyze');b.disabled=true;try{const file=$('#upload').files[0];if(!file)throw new Error('Choose a file first');if(file.size>25*1024*1024)throw new Error('File exceeds 25 MB');message('Analyzing uploaded data…');const r=await api('/api/predict',{dataset:kind(),csv:await file.text()});await refresh(true);page('overview');message(`Saved ${r.count} predictions · ${r.anomalies} abnormal records.`);}catch(e){message(e.message,true);}finally{b.disabled=false;}};
(async()=>{try{const status=await api('/api/status');token=status.token||'';exhibitMode=status.mode==='exhibition';configureExhibition();await changeDataset();
    if(exhibitMode)message('Exhibition mode: laptop-hosted ML demonstration. Upload, acknowledgement and deletion are disabled.');}catch(e){message('Could not connect to the NMPAS server: '+e.message,true);}})();

setInterval(()=>{if(document.querySelector('#autoRefresh')?.checked)refresh();},5000);

$('#clearHistory').onclick=async()=>{
 if($('#demo').disabled || ($('#analyze').disabled && $('#upload').files.length)){message('Wait for the current analysis to finish before clearing history.',true);return;}
 if(!window.confirm('Permanently delete ALL stored records, alerts and acknowledgements from ALL datasets? This cannot be undone. Original datasets, trained models and evaluation results will be kept.'))return;
 const b=$('#clearHistory');b.disabled=true;$('#demo').disabled=true;$('#analyze').disabled=true;
 try{
  const r=await api('/api/history/clear',{confirmation:'DELETE ALL RECORDS'});
  $('#device').value='';$('#unack').checked=false;
  await refresh(true);
  message(`Cleared ${r.deleted} stored records across all datasets. Ready for a fresh start.`);
 }catch(e){message(e.message,true);}
 finally{b.disabled=false;$('#demo').disabled=false;$('#analyze').disabled=!$('#upload').files.length;}
};

// Live Monitoring is deliberately separate from the trained-model datasets.
// ICMP is measured on the Windows host; browser HTTP RTT is measured on the visitor device.
const liveNum=(v,d=1)=>typeof v==='number'&&Number.isFinite(v)?fmt(v,d):'—';
function renderLiveGraph(targets){
  const container=$('#liveChart');
  if(!targets.some(t=>t.history.some(h=>h.latency_ms!==null))){container.innerHTML='<div class="empty">Waiting for valid ICMP response times. Ping may be blocked by a network.</div>';return;}
  const w=610,h=190,pad={l:38,r:14,t:16,b:28},series=targets.map(t=>t.history.slice(-45));
  const valid=series.flatMap(x=>x.map(v=>v.latency_ms).filter(v=>typeof v==='number'));
  const ymax=Math.max(10,...valid)*1.15;
  const sy=v=>h-pad.b-(v/ymax)*(h-pad.t-pad.b);
  const sx=(i,len)=>pad.l+i*(w-pad.l-pad.r)/Math.max(1,len-1);
  let grid='';for(let i=0;i<=4;i++){const v=ymax*i/4;grid+=`<line x1="${pad.l}" y1="${sy(v).toFixed(1)}" x2="${w-pad.r}" y2="${sy(v).toFixed(1)}" stroke="#e5eef0"/><text x="${pad.l-6}" y="${(sy(v)+3).toFixed(1)}" text-anchor="end" fill="#8a9ba2" font-size="10">${fmt(v,0)}</text>`;}
  const colors=['#09898b','#c4853b'];
  const lines=series.map((points,k)=>{let path='',previous=false;points.forEach((d,i)=>{const v=d.latency_ms;if(typeof v!=='number'){previous=false;return;}path+=(previous?'L':'M')+sx(i,points.length).toFixed(1)+','+sy(v).toFixed(1)+' ';previous=true;});return `<path d="${path}" stroke="${colors[k%colors.length]}" stroke-width="2.5" fill="none"/>`;}).join('');
  container.innerHTML=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="ICMP latency samples from the NMPAS laptop">${grid}${lines}<text x="${pad.l}" y="${h-5}" fill="#91a1a7" font-size="10">Older batches</text><text x="${w-pad.r}" y="${h-5}" fill="#91a1a7" text-anchor="end" font-size="10">Latest</text></svg>`;
}
function renderLive(data){
  const primary=data.targets.find(t=>t.id==='cloudflare')||data.targets[0];
  const secondary=data.targets.find(t=>t.id==='google');
  const l=primary?.latest;const b=secondary?.latest;
  $('#serverLatency').textContent=l?.latency_ms==null?'—':`${liveNum(l.latency_ms)} ms`;
  $('#serverLoss').textContent=l?`${liveNum(l.loss_percent,0)}%`:'—';
  $('#serverJitter').textContent=l?.jitter_ms==null?'—':`${liveNum(l.jitter_ms)} ms`;
  $('#serverBackup').textContent=b?(b.reachable?'Replies':'No reply'):'—';
  $('#serverUpdated').textContent=data.updated_at
    ?`Last sample: ${new Date(data.updated_at).toLocaleString()} · Automatically sampling about every ~${data.interval_seconds} seconds.${exhibitMode?' Guest access is view-only for server Ping.':' Run Ping Now takes a new measurement from the laptop.'}`
    :(data.error||'Waiting for the first ICMP batch. A fresh test may take several seconds.');
  $('#serverTargets').innerHTML=data.targets.map(t=>{
    const x=t.latest;return `<div class="live-target-row"><div><b>${esc(t.name)}</b><small>${esc(t.address)} · laptop → internet</small></div><div><span class="badge ${x&&!x.reachable?'warning':''}">${x?(x.reachable?'ICMP replied':'No ICMP reply'):'Collecting'}</span><small>${x?`${liveNum(x.latency_ms)} ms avg RTT · ${liveNum(x.loss_percent,0)}% loss · ${x.received}/${x.sent} replies`:'No samples yet'}</small></div></div>`;
  }).join('');
  renderLiveGraph(data.targets);
}
let livePending=false;
async function refreshLive(){
  if(livePending)return;livePending=true;
  try{const data=await api('/api/live');renderLive(data);}
  catch(e){$('#serverUpdated').textContent='Cannot retrieve live readings: '+e.message;}
  finally{livePending=false;}
}
$('#refreshLive').onclick=async()=>{
  // UX guard. The server independently enforces this for every guest request.
  if(exhibitMode || !token || livePending)return;
  const button=$('#refreshLive');
  livePending=true;
  button.disabled=true;
  button.textContent='Measuring…';
  $('#serverUpdated').textContent='Running new ICMP Ping tests from the NMPAS laptop…';
  try{
    const data=await api('/api/live/run',{});
    renderLive(data);
  }catch(e){
    $('#serverUpdated').textContent='Could not run Ping: '+e.message;
  }finally{
    button.disabled=false;
    button.textContent='↻ Run Ping Now';
    livePending=false;
  }
};
$('#testMyConnection').onclick=async()=>{
  const button=$('#testMyConnection'),output=$('#myConnectionResult');button.disabled=true;
  output.textContent='Measuring HTTPS round-trip time from this device to NMPAS…';
  const elapsed=[];let failures=0;
  for(let i=0;i<4;i++){
    const start=performance.now();
    try{await api('/api/echo?s='+Date.now()+'-'+i);elapsed.push(performance.now()-start);}
    catch(e){failures++;}
  }
  if(!elapsed.length){output.textContent='The server did not respond. Verify the laptop and tunnel are connected.';}
  else {
    const mean=elapsed.reduce((a,b)=>a+b,0)/elapsed.length;
    const variation=elapsed.length>1?elapsed.slice(1).reduce((sum,x,i)=>sum+Math.abs(x-elapsed[i]),0)/(elapsed.length-1):null;
    output.innerHTML=`<div class="my-connection-stats"><div><small>Average HTTPS RTT</small><strong>${fmt(mean)} ms</strong></div><div><small>Best response</small><strong>${fmt(Math.min(...elapsed))} ms</strong></div><div><small>Variation</small><strong>${liveNum(variation)} ms</strong></div><div><small>Successful requests</small><strong>${elapsed.length}/4</strong></div></div><p>Measured only in this browser. Includes HTTPS/Tailscale/server response overhead; not ICMP Ping, Mbps, or cellular signal quality.${failures?' Some requests failed.':''}</p>`;
  }
  button.disabled=false;
};
setInterval(()=>{if(currentPage==='live'&&!document.hidden)refreshLive();},10000);


/* Pingy: frontend-only NMPAS helper. No API calls, no administrative actions. */
(function setupPingy(){
  'use strict';
  const key='nmpas_pingy_prefs_v1';
  const reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const facts={
    overview:[
      'The Overview page summarizes the selected dataset, recent classifications, and monitoring charts.',
      'Latency measures response delay. Packet loss shows the percentage of requests that did not get replies.',
      'The Device dropdown filters the visible records to one device when compatible records are available.'
    ],
    alerts:[
      'The Alert center shows abnormal model classifications and their available supporting metrics.',
      'Evidence outside a normal baseline is context for investigation, not proof of the root cause.',
      'A model confidence score is an estimated class probability, not a guarantee that an alert is correct.'
    ],
    models:[
      'The Model laboratory displays evaluations on reserved test data, which are separate from each demonstration run.',
      'A confusion matrix compares actual labels with model predictions. It helps reveal where the model makes mistakes.',
      'Global feature importance summarizes model-wide patterns; it does not prove the cause of an individual alert.'
    ],
    data:[
      'Run demonstration replays prepared records through the classifier and adds new entries to local history.',
      'CICIDS2017 and NSL-KDD are benchmark traffic datasets; they are not live latency measurements.',
      'Synthetic ICMP/SNMP-style metrics demonstrate performance scenarios. Live SNMP polling is a possible future enhancement.'
    ],
    live:[
      'Server Network readings are ICMP tests performed from the NMPAS laptop, not from your phone.',
      'Test My Connection measures HTTPS response times from this browser to NMPAS. It is not an internet speed test.',
      'An ICMP destination may block ping replies even when other connectivity is working.'
    ]
  };
  const controls={
    overview:[
      'Refresh reloads displayed records. Auto 5s repeats that refresh when selected.',
      'The Dataset selector switches between synthetic performance scenarios and benchmark traffic experiments.',
      'View alert center takes you to the abnormal classification history.'
    ],
    alerts:[
      'Unacknowledged only filters the displayed alert list.',
      'In Admin mode, Acknowledge marks an alert reviewed; Exhibit mode cannot acknowledge alerts.'
    ],
    models:[
      'Choose a dataset at the top to inspect its saved held-out evaluation.',
      'The confusion matrix shows actual classes in rows and predicted classes in columns.'
    ],
    data:[
      'Run demonstration adds new processed records to history; it does not retrain the models.',
      'In Admin mode, Analyze & save processes an uploaded compatible CSV. Guests cannot upload files.',
      'Admin-only Clear all stored records deletes history and acknowledgements after confirmation, not model files.'
    ],
    live:[
      'Run Ping Now starts a fresh ICMP test from the laptop in Admin mode only.',
      'Test My Connection makes HTTPS requests from the current device and measures response timing.',
      'Server Network readings update automatically; the visitor cannot trigger server Ping in Exhibit mode.'
    ]
  };
  const implementation=[
    'NMPAS combines a Python server, a browser-based dashboard, trained machine-learning models, and saved history.',
    'The project stores monitoring history locally on the laptop in SQLite. The web interface reads data through application endpoints.',
    'The Admin and Exhibit interfaces use different ports with different server-enforced permissions.',
    'Tailscale Funnel provides the HTTPS exhibit link while the laptop, NMPAS server, and tunnel are running.',
    'NMPAS stands for Network Monitoring and Performance Analysis System.'
  ];
  const basics=[
    'A successful Ping means a reply was received. It does not prove the application or service is fully healthy.',
    'Jitter is the variation in response time. High jitter can disrupt real-time voice or video.',
    'Packet loss can reduce the quality of applications even when a device is still reachable.',
    'Network monitoring helps spot symptoms early, but an alert still needs investigation.',
    'Benchmark dataset performance is different from measurements collected live from the network.'
  ];
  let prefs={visible:true,quiet:false};
  try{const stored=JSON.parse(localStorage.getItem(key)||'null');if(stored&&typeof stored==='object'){prefs.visible=stored.visible!==false;prefs.quiet=stored.quiet===true;}}catch(_){}
  const persist=()=>{try{localStorage.setItem(key,JSON.stringify(prefs));}catch(_){}};
  const box=document.createElement('div');box.id='nmp-pingy';box.setAttribute('aria-label','Pingy NMPAS assistant');
  box.innerHTML=`
    <button type="button" class="np-click" aria-label="Open Pingy, the NMPAS help robot" title="Ask Pingy for a tip">
      <span class="np-shadow"></span>
      <svg class="np-robot" viewBox="0 0 120 150" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Friendly cyan robot">
        <defs><linearGradient id="np-head-gradient" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#f6ffff"/><stop offset="1" stop-color="#a2edf7"/></linearGradient><linearGradient id="np-body-gradient" x1="0" x2="1"><stop stop-color="#d8fbff"/><stop offset="1" stop-color="#65cfe4"/></linearGradient></defs>
        <path d="M60 28V16" fill="none" stroke="#50cfe7" stroke-width="5" stroke-linecap="round"/>
        <circle cx="60" cy="12" r="7" fill="#3ff7d5" class="np-status" stroke="#f0ffff" stroke-width="2"/>
        <rect x="10" y="55" width="15" height="29" rx="7" class="np-blue"/><rect x="95" y="55" width="15" height="29" rx="7" class="np-blue"/>
        <g class="np-limb"><path d="M22 103L10 90" fill="none" stroke="#62d6ea" stroke-width="11" stroke-linecap="round"/><circle cx="9" cy="86" r="7" fill="#c5faff"/></g>
        <path d="M100 103L111 89" fill="none" stroke="#62d6ea" stroke-width="11" stroke-linecap="round"/><circle cx="112" cy="86" r="7" fill="#c5faff"/>
        <path d="M41 131L37 140M79 131L84 140" fill="none" stroke="#b4faff" stroke-width="9" stroke-linecap="round"/>
        <rect x="29" y="93" width="62" height="46" rx="18" fill="url(#np-body-gradient)" stroke="#38b9d7" stroke-width="3"/>
        <rect x="46" y="104" width="28" height="19" rx="8" fill="#14516a"/><path d="M51 115h6l4-7 4 13 4-6h4" fill="none" stroke="#57f6d5" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
        <rect x="20" y="33" width="80" height="68" rx="25" fill="url(#np-head-gradient)" stroke="#37bdda" stroke-width="3"/>
        <rect x="28" y="44" width="64" height="46" rx="18" class="np-face"/>
        <ellipse class="np-eye" cx="48" cy="65" rx="7" ry="9"/><ellipse class="np-eye" cx="72" cy="65" rx="7" ry="9"/>
        <path d="M53 79Q60 85 67 79" fill="none" stroke="#6df3df" stroke-width="2.8" stroke-linecap="round"/>
        <circle cx="36" cy="77" r="4" class="np-cheek"/><circle cx="84" cy="77" r="4" class="np-cheek"/>
        <path d="M41 37Q60 25 79 37" fill="none" stroke="#f9ffff" stroke-width="3" opacity=".55"/>
      </svg><span class="np-badge" aria-hidden="true">?</span><span class="np-name">PINGY</span>
    </button>
    <div class="np-toast" role="status" aria-live="polite" hidden><button type="button" class="np-dismiss" aria-label="Dismiss tip">×</button><span class="np-toast-text"></span></div>
    <section class="np-panel" role="dialog" aria-label="Pingy tips and help" hidden>
      <div class="np-top"><div class="np-avatar" aria-hidden="true">🤖</div><div><strong>Hi, I'm Pingy!</strong><small>Your NMPAS guide</small></div><button type="button" class="np-close" aria-label="Close Pingy">×</button></div>
      <p class="np-intro">I can explain this page, its buttons, the project, or a network concept.</p>
      <div class="np-options">
        <button type="button" class="np-option" data-tip="page">📍 This page</button>
        <button type="button" class="np-option" data-tip="button">👆 Buttons</button>
        <button type="button" class="np-option" data-tip="built">🛠 How it's built</button>
        <button type="button" class="np-option" data-tip="network">🌐 Network fact</button>
      </div>
      <div class="np-answer" aria-live="polite"><b class="np-answer-label">THIS PAGE</b><p class="np-answer-text"></p></div>
      <div class="np-actions"><button type="button" class="np-next">↻ Another tip</button><button type="button" class="np-quiet">🔔 Tips: On</button><button type="button" class="np-hide">Hide Pingy</button></div>
    </section>
    <button type="button" class="np-unhide" hidden aria-label="Show Pingy helper">🤖 Show Pingy</button>
  `;
  document.body.append(box);
  const $=(s)=>box.querySelector(s),btn=$('.np-click'),panel=$('.np-panel'),toast=$('.np-toast');
  const indices={page:0,button:0,built:0,network:0};
  let mode='page',toastTimer=null;
  const pageName=()=>typeof currentPage==='string'&&facts[currentPage]?currentPage:'overview';
  const isGuest=()=>document.body.classList.contains('exhibition-mode');
  const source=(which)=>{
    if(which==='page')return facts[pageName()];
    if(which==='button'){
      const entries=controls[pageName()];
      return isGuest()?entries.filter(s=>!/Admin-only Clear|In Admin mode, Analyze|In Admin mode, Acknowledge/.test(s)):entries;
    }
    return which==='built'?implementation:basics;
  };
  const headings={page:'ABOUT THIS PAGE',button:'BUTTON GUIDE',built:'HOW NMPAS WAS BUILT',network:'NETWORK FACT'};
  function showAnswer(which,advance){mode=which;const options=source(which);if(!options.length)return;
    if(advance)indices[which]++;
    const idx=indices[which]%options.length;
    $('.np-answer-label').textContent=headings[which];$('.np-answer-text').textContent=options[idx];
    box.querySelectorAll('[data-tip]').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.tip===which)));
  }
  function dismissToast(){toast.hidden=true;if(toastTimer)clearTimeout(toastTimer);toastTimer=null;}
  function showToast(text){if(!prefs.visible||prefs.quiet||!panel.hidden||document.hidden)return;
    $('.np-toast-text').textContent=text;toast.hidden=false;if(toastTimer)clearTimeout(toastTimer);
    toastTimer=setTimeout(dismissToast,8000);
  }
  function openPanel(){dismissToast();panel.hidden=false;box.classList.add('np-open');btn.setAttribute('aria-expanded','true');showAnswer(mode,false);$('.np-close').focus();}
  function closePanel(){panel.hidden=true;box.classList.remove('np-open');btn.setAttribute('aria-expanded','false');btn.focus({preventScroll:true});}
  function showRobot(visible){prefs.visible=visible;persist();dismissToast();panel.hidden=true;box.classList.remove('np-open');btn.hidden=!visible;$('.np-unhide').hidden=visible;box.classList.toggle('np-hidden',!visible);}
  btn.setAttribute('aria-expanded','false');showAnswer('page',false);showRobot(prefs.visible);
  btn.addEventListener('click',()=>panel.hidden?openPanel():closePanel());
  $('.np-close').addEventListener('click',closePanel);
  $('.np-dismiss').addEventListener('click',dismissToast);
  $('.np-unhide').addEventListener('click',()=>{showRobot(true);openPanel();});
  $('.np-hide').addEventListener('click',()=>{showRobot(false);});
  $('.np-next').addEventListener('click',()=>showAnswer(mode,true));
  box.querySelectorAll('[data-tip]').forEach(b=>b.addEventListener('click',()=>showAnswer(b.dataset.tip,b.dataset.tip===mode)));
  function updateQuiet(){ $('.np-quiet').textContent=prefs.quiet?'🔕 Tips: Paused':'🔔 Tips: On'; }
  updateQuiet();
  $('.np-quiet').addEventListener('click',()=>{prefs.quiet=!prefs.quiet;persist();updateQuiet();dismissToast();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden)closePanel();});
  const title=document.querySelector('#pageTitle');
  if(title){new MutationObserver(()=>{indices.page=0;indices.button=0;if(!panel.hidden)showAnswer('page',false);dismissToast();}).observe(title,{childList:true,subtree:true});}
  if(prefs.visible&&!prefs.quiet){setTimeout(()=>showToast('Hi! Tap me to explore NMPAS and get useful network tips.'),4500);}
  setInterval(()=>{
    if(!prefs.visible||prefs.quiet||document.hidden||!panel.hidden)return;
    const items=facts[pageName()];indices.page=(indices.page+1)%items.length;
    showToast(items[indices.page]);
  },75000);
})();
