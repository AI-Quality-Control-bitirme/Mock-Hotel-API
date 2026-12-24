const $ = id => document.getElementById(id);
const loginForm = $('login-form'), uploadForm = $('upload-form');
const tokenKey = 'mock-ota-admin-token';
function message(id, text) {
  const node = document.getElementById(id);
  node.hidden = !text;
  node.textContent = text || '';
}

async function api(path, init = {}) {
  const headers = new Headers(init.headers);
  const token = sessionStorage.getItem(tokenKey);
  if (token) headers.set('Authorization', 'Bearer ' + token);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(path, { ...init, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === 'string' ? body.detail :
      (body.detail?.[0]?.msg || 'İstek başarısız.').replace('Value error, ','');
    throw Object.assign(new Error(detail),{status:response.status});
  }
  return body;
}

async function loadRepresentatives() {
  const rows = await api('/console/representatives');
  fillSelect(uploadForm.representative_id, rows, 'id', row => row.full_name);
}

function syncUploadAuth() {
  const signedIn = Boolean(sessionStorage.getItem(tokenKey));
  loginForm.classList.toggle('hidden', signedIn);
  uploadForm.classList.toggle('hidden', !signedIn);
  $('library').hidden=!signedIn;
}

loginForm.addEventListener('submit', async event => {
  event.preventDefault();
  message('login-message', '');
  try {
    const body = await api('/console/login', {
      method: 'POST',
      body: JSON.stringify({ email: loginForm.email.value, password: loginForm.password.value }),
    });
    sessionStorage.setItem(tokenKey, body.access_token);
    loginForm.reset();
    syncUploadAuth();
    if (inLibrary()) await refreshRecordings();
    else await loadRepresentatives();
  } catch (error) {
    $('logout').click();
    message('login-message', error.message);
  }
});

document.getElementById('logout').addEventListener('click', () => {
  clearRecordings();
  sessionStorage.removeItem(tokenKey);
  syncUploadAuth();
});

uploadForm.addEventListener('submit', async event => {
  event.preventDefault();
  message('upload-message', '');
  document.getElementById('upload-result').hidden = true;
  const file = uploadForm.audio.files[0];
  if (!file) {
    message('upload-message', 'Bir ses kaydı seçin.');
    return;
  }
  const form = new FormData();
  form.append('representative_id', uploadForm.representative_id.value);
  form.append('product_id', uploadForm.product_id.value);
  form.append('call_date', uploadForm.call_date.value);
  form.append('audio', file, file.name);
  try {
    const body = await api('/console/calls', { method: 'POST', body: form });
    const result = document.getElementById('upload-result');
    result.hidden = false;
    result.textContent = body.original_filename + ' yüklendi. ';
    const link = document.createElement('a');
    link.href = 'http://localhost:5173/#/calls/' + encodeURIComponent(body.call_id);
    link.textContent = 'Çağrıyı izle';
    result.append(link);
    uploadForm.audio.value = '';
  } catch (error) {
    message('upload-message', error.message);
  }
});

const edit = $('edit'), quote = $('quote');
const money = n => n==null?'—':n.toLocaleString('tr-TR', {style:'currency',currency:'TRY',minimumFractionDigits:0,maximumFractionDigits:2});
const iso = d => d.toISOString().slice(0,10);
const today = () => new Date().toLocaleDateString('sv-SE', {timeZone:'Europe/Istanbul'});
const plus = (key,n) => iso(new Date(Date.parse(key)+n*86400000));
const fmt = key => new Date(key).toLocaleDateString('tr-TR',{day:'numeric',month:'long',weekday:'short',timeZone:'UTC'});
const views = [...document.querySelectorAll('nav button')];
let products = [], version, current;
function element(tag,text,cls) {
  const el=document.createElement(tag);
  el.textContent=text;
  if(cls) el.className=cls;
  return el;
}
function action(text,handler,cls) {
  const btn=element('button',text,cls);
  btn.type='button';
  btn.onclick=handler;
  return btn;
}
let recordings=[], recordingRequest=0, audioRequest=0, audioUrl;
const player=$('player').querySelector('audio');
const inLibrary=()=>!$('recordings-view').classList.contains('hidden');
function stopAudio(){
  audioRequest++;
  player.pause();
  player.removeAttribute('src');
  player.load();
  if(audioUrl)URL.revokeObjectURL(audioUrl);
  audioUrl=null;
  $('player').hidden=true;
}
function clearRecordings(){
  recordingRequest++;
  recordings=[];
  $('record-list').replaceChildren();
  $('playing').textContent='';
  $('record-search').value='';
  $('phase').value='';
  stopAudio();
}
$('record-logout').onclick=()=>$('logout').click();
async function playRecording(row,label){
  stopAudio();
  const turn=audioRequest;
  message('record-error','');
  try {
    const response=await fetch('/console/recordings/'+encodeURIComponent(row.call_id)+'/audio',{
      headers:{Authorization:'Bearer '+sessionStorage.getItem(tokenKey)}
    });
    if(response.status===401){$('logout').click();return;}
    if(!response.ok)throw new Error('Kayıt açılamadı.');
    const blob=await response.blob();
    if(turn!==audioRequest)return;
    audioUrl=URL.createObjectURL(blob);
    player.src=audioUrl;
    $('playing').textContent=label;
    $('player').hidden=false;
    await player.play();
  }catch(err){if(turn===audioRequest)message('record-error',err.message);}
}
function renderRecordings(){
  const labels={complete:'Tamamlandı',evaluating:'Değerlendiriliyor',none:'Bekliyor',failed:'Başarısız'};
  const list=$('record-list');
  list.replaceChildren();
  const term=$('record-search').value.trim().toLocaleLowerCase('tr');
  for(const row of recordings){
    if($('phase').value && row.evaluation_phase!==$('phase').value)continue;
    const product=products.find(p=>p.product_id===row.product_id);
    const file=row.original_filename.replace(/\.(wav|mp3)$/i,'');
    const label=/^[a-f0-9]{32}$/i.test(file)?(product?.hotel_name || 'Çağrı kaydı'):file;
    if(![label,row.product_id,product?.hotel_name,file].join(' ').toLocaleLowerCase('tr').includes(term))continue;
    const entry=element('article','','record');
    const info=element('div','');
    const uploaded=new Date(row.uploaded_at).toLocaleString('tr-TR',{dateStyle:'medium',timeStyle:'short'});
    info.append(element('strong',label),element('small',(row.product_id||'—')+' · '+uploaded));
    const score=row.overall_score==null?labels[row.evaluation_phase]:row.overall_score.toLocaleString('tr-TR')+' / 100';
    const link=element('a',row.scorecard_ready?'Puan kartı ↗':'Çağrıyı izle ↗');
    link.href='http://localhost:5173/#/calls/'+encodeURIComponent(row.call_id)+(row.scorecard_ready?'/scorecard':'');
    link.target='_blank';
    link.rel='noopener';
    entry.append(info,element('span',score||'Bekliyor',row.scorecard_ready?'points':''),action('Dinle',()=>playRecording(row,label)),link);
    list.append(entry);
  }
  $('record-count').textContent='Çağrı kayıtları · '+list.children.length;
  if(!list.children.length)list.textContent='Kayıt bulunamadı.';
}
async function refreshRecordings(){
  const turn=++recordingRequest;
  message('record-error','');
  try{
    const rows=await api('/console/recordings');
    if(turn!==recordingRequest)return;
    recordings=rows;
    renderRecordings();
  }catch(e){
    if(turn!==recordingRequest)return;
    if(e.status===401 || e.status===403){
      $('logout').click();
      message('login-message','Kayıtlar için yönetici veya İK hesabı gerekiyor.');
    }else message('record-error',e.message);
  }
}
$('record-search').oninput=renderRecordings;
$('phase').onchange=renderRecordings;
$('reload-calls').onclick=refreshRecordings;
window.addEventListener('pagehide',stopAudio);

function show(view) {
  if(view!=='rates' && dirty){if(!canLeave())return;selectProduct(current);}
  history.replaceState(null,'','#'+view);
  if(view==='upload' && sessionStorage.getItem(tokenKey)){
    loadRepresentatives().catch(e=>{ $('logout').click();message('login-message',e.message); });
  }
  message('notice','');
  views.forEach(btn=>{
    const active=btn.dataset.view===view;
    $(btn.dataset.view+'-view').classList.toggle('hidden',!active);
    btn.classList.toggle('active',active);
    if(active) $('title').textContent=btn.textContent;
  });
  $('quick').hidden=['quote','tools','recordings'].includes(view);
  if(view==='recordings'||view==='upload'){
    $(view==='recordings'?'record-login':'upload-view').prepend(loginForm);
  }
  if(view==='recordings' && sessionStorage.getItem(tokenKey))refreshRecordings();
  if(view!=='recordings')stopAudio();

  if(view==='quote' && current) {
    quote.product_id.value=current.product_id;
    $('result').replaceChildren();
  }
  window.scrollTo(0,0);
}
views.forEach(b=>b.onclick=()=>{
  show(b.dataset.view);
});
$('quick').onclick=()=>show('quote');
function fillSelect(select,rows,key,label) {
  select.replaceChildren(...rows.map(r=>new Option(label(r),r[key])));
}
const hotelDialog=$('hotel-dialog'), roomDialog=$('room-dialog'), hotelEdit=$('hotel-edit');
let activeHotel, editing, planRoom, roomHotel;
const byHotel=id=>products.filter(p=>p.hotel_id===id);
const lines=v=>v.split('\n').map(s=>s.trim()).filter(Boolean);
function renderRows(){
  const term=$('filter').value.trim().toLocaleLowerCase('tr');
  const rows=$('rows');
  rows.replaceChildren();
  for(const h of hotels){
    const items=byHotel(h.hotel_id);
    if(![h.hotel_name,h.region,...items.flatMap(p=>[p.product_id,p.room_name,p.board])].join(' ').toLocaleLowerCase('tr').includes(term))continue;
    const row=element('div','','row');
    const name=element('div','');
    name.append(element('strong',h.hotel_name),element('p',h.region+' · '+uniqueRooms(items).length+' oda tipi · '+items.length+' pansiyon planı'));
    row.append(name,action('Oteli düzenle',()=>openHotel(h),'primary'));
    rows.append(row);
  }
  if(!rows.children.length)rows.textContent='Eşleşen otel yok.';
}
function renderRooms(){
  $('hotel-rooms').hidden=!activeHotel;
  if(!activeHotel)return;
  const items=byHotel(activeHotel.hotel_id);
  const list=$('room-list');
  list.replaceChildren();
  for(const r of uniqueRooms(items)){
    const section=element('article','');
    const header=element('div','','bar');
    header.append(element('strong',r.room_name+' · '+r.max_guests+' kişi'));
    const plans=items.filter(p=>p.room_type===r.room_type);
    if(plans.length<edit.board.options.length)header.append(action('+ Pansiyon',()=>newRoom(r.hotel_id,r)));
    section.append(header);
    for(const p of plans){
      const row=element('div','','row');
      row.append(element('code',p.product_id),element('div',p.board),action('Düzenle',()=>openEdit(p)),action('Fiyat girişi',()=>{
        if(!closeHotel())return;
        selectProduct(p);show('rates');
      }));
      section.append(row);
    }
    list.append(section);
  }
  if(!items.length)list.textContent='Henüz oda eklenmedi.';
}
function hotelValues(){
  const data=Object.fromEntries(new FormData(hotelEdit));
  for(const k of ['facilities','policies'])data[k]=lines(data[k]);
  return data;
}
let originalHotel;
function closeHotel(){
  if(JSON.stringify(hotelValues())!==originalHotel&&!confirm('Otel bilgilerindeki değişiklikler kaydedilmeden çıkılsın mı?'))return false;
  hotelDialog.close();
  return true;
}
function openHotel(h){
  activeHotel=h;
  hotelEdit.reset();
  for(const field of hotelEdit.elements){
    if(!field.name || !h)continue;
    const value=h[field.name];
    field.value=Array.isArray(value)?value.join('\n'):value;
  }
  originalHotel=JSON.stringify(hotelValues());
  $('hotel-title').textContent=h?'Oteli düzenle · '+h.hotel_name:'Yeni otel';
  message('hotel-error','');
  renderRooms();
  if(!hotelDialog.open)hotelDialog.showModal();
}
$('filter').oninput=renderRows;
$('add').onclick=()=>openHotel(null);
$('hotel-add-room').onclick=()=>newRoom(activeHotel.hotel_id);
$('hotel-close').onclick=closeHotel;
hotelDialog.oncancel=e=>{e.preventDefault();closeHotel();};
hotelEdit.onsubmit=async e=>{
  e.preventDefault();
  const id=activeHotel?.hotel_id;
  const button=hotelEdit.querySelector('.primary');
  button.disabled=true;
  try{
    const saved=await api('/console/hotels'+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',body:JSON.stringify({...hotelValues(),version})});
    await reloadCatalog();
    openHotel(hotels.find(h=>h.hotel_id===saved.hotel_id));
    $('hotel-title').textContent=saved.hotel_name+' · Kaydedildi';
    if(!id)$('hotel-add-room').focus();
  }catch(err){message('hotel-error',err.message);}
  finally{button.disabled=false;}
};
function newRoom(id,source){roomForm(id,null,source);}
function openEdit(p){roomForm(p.hotel_id,p);}
function roomForm(id,p,source){
  if(!canLeave())return;
  if(dirty)selectProduct(current);
  editing=p;
  roomHotel=id;
  planRoom=source;
  edit.reset();
  const initial=p||source||{max_guests:2,payment:{wire_discount_percent:0,max_installments:1,installments_interest_free:true}};
  for(const field of edit.elements){
    if(!field.name)continue;
    const v=initial[field.name]??initial.payment[field.name];
    field.value=Array.isArray(v)?v.join('\n'):String(v??'');
    if(['room_name','view','max_guests'].includes(field.name))field.readOnly=!!source;
  }
  const used=byHotel(id).filter(r=>r.room_type===(p||source)?.room_type && r.product_id!==p?.product_id);
  for(const opt of edit.board.options)opt.disabled=used.some(r=>r.board===opt.value);
  if(!p)edit.board.value=[...edit.board.options].find(o=>!o.disabled)?.value||'';
  $('new-fields').hidden=!!p;
  const title=p?'Odayı düzenle':source?'Pansiyon ekle':'Oda ekle';
  $('edit-name').textContent=hotels.find(h=>h.hotel_id===id).hotel_name+' · '+title;
  $('submit-product').textContent=p?'Değişiklikleri kaydet':title;
  message('edit-message','');
  roomDialog.showModal();
  (source?edit.board:edit.room_name).focus();
};
$('back').onclick=()=>roomDialog.close();
edit.onsubmit=async e=>{
  e.preventDefault();
  const patch={payment:{}};
  for(const field of edit.elements){
    const k=field.name;
    if(!k)continue;
    let v=field.value.trim();
    if(field.type==='number')v=Number(v);
    if(k==='program')v=lines(v);
    if(k==='installments_interest_free')v=v==='true';
    if(k in {max_installments:1,wire_discount_percent:1,installments_interest_free:1})patch.payment[k]=v;
    else patch[k]=v;
  }
  $('submit-product').disabled=true;
  try{
    if(!editing){
      patch.hotel_id=roomHotel;
      if(planRoom)patch.room_type=planRoom.room_type;
    }
    await save(patch,editing?.product_id||null);
    roomDialog.close();
    if(hotelDialog.open)renderRooms();
    else message('notice',current.room_name+' · '+current.board+' kaydedildi.');
  }catch(err){message('edit-message',err.message);}
  finally{$('submit-product').disabled=false;}
};
async function save(patch,id=current.product_id){
  const p=await api('/console/products'+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',body:JSON.stringify({...patch,version})});
  await reloadCatalog(p.product_id);
}
quote.arrival_date.value=today();
quote.departure_date.value=plus(today(),1);
let request=0;
quote.oninput=()=>{request++;$('result').replaceChildren();};
quote.arrival_date.onchange=()=>{
  if(quote.arrival_date.value && quote.departure_date.value<=quote.arrival_date.value)
    quote.departure_date.value=plus(quote.arrival_date.value,1);
};
quote.onsubmit=async e=>{
  e.preventDefault();
  const id=++request;
  const target=$('result');
  const params=new URLSearchParams(new FormData(quote));
  const code=params.get('product_id');
  params.delete('product_id');
  const ages=$('child-ages').value.trim();
  if(ages)for(const age of ages.split(',')){
    if(!/^\d{1,2}$/.test(age.trim()) || Number(age)>17){target.textContent='Çocuk yaşlarını 0–17 arasında, virgülle ayırarak yazın.';return;}
    params.append('child_ages',age.trim());
  }
  target.textContent='Hesaplanıyor…';
  try {
    const q=await api('/v1/products/'+encodeURIComponent(code)+'/quote?'+params);
    if(id!==request)return;
    const box=element('div','','panel');
    target.replaceChildren(box);
    box.append(element('h2',code+' · '+q.nights.length+' gece · '+q.board));
    box.append(element('p',q.all_nights_available?'En fazla '+q.max_guests+' kişi · '+q.remaining_rooms+' oda müsait':q.confirmation_required?'Sor-sat · Tesis onayı gerekir.':q.restrictions.join(' '),q.all_nights_available?'ok':'message'));
    function line(text,total,cls=''){
      const item=element('div','','line '+cls);
      item.append(element('span',text),element('strong',money(total)));
      box.append(item);
    }
    for(const n of q.nights)line(fmt(n.night_of)+' · '+(n.price==null?'Fiyat girilmedi':n.remaining_rooms+' oda'),n.price);
    if(q.card_total!=null){
      const pay=q.payment;
      const terms=pay.max_installments===1?'tek çekim':pay.max_installments+' taksit · '+(pay.installments_interest_free?'vade farksız':'vade farklı');
      line('Kart toplamı · '+terms,q.card_total,'total');
      line('Havale indirimi (%'+pay.wire_discount_percent+')',-q.wire_discount);
      line('Havale toplamı',q.wire_total,'total');
      box.append(element('p',q.cancellation));
    }
  }catch(err){if(id===request)target.textContent=err.message;}
};
async function reloadCatalog(id=current?.product_id){
  const body=await api('/console/products');
  products=body.products;
  hotels=body.hotels;
  version=body.data_version;
  $('version').textContent='Katalog · '+version;
  fillSelect($('chosen'),hotels.filter(h=>byHotel(h.hotel_id).length),'hotel_id',h=>h.hotel_name);
  for(const sel of [quote.product_id,uploadForm.product_id]){
    const old=sel.value;
    fillSelect(sel,products,'product_id',p=>[p.product_id,p.hotel_name,p.room_name,p.board].join(' · '));
    if(old)sel.value=old;
  }
  selectProduct(products.find(p=>p.product_id===id)||products[0]);
  renderRows();
  $('result').replaceChildren();
}
function route(){show(views.find(b=>'#'+b.dataset.view===location.hash)?.dataset.view||'rates');}
syncUploadAuth();
initRates();
reloadCatalog().then(route).catch(e=>message('notice',e.message));
window.addEventListener('hashchange',route);
