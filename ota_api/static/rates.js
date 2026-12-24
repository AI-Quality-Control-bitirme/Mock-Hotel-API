// One draft per selected room and board. Nothing is persisted until Save.
let hotels=[], dates=[], draft={}, dirty=false, minimum=1, applyMinimum=false;
const days=['Paz','Pzt','Sal','Çar','Per','Cum','Cmt'];
const statuses={open:'Satışa açık',ask:'Sor-sat',closed:'Satışa kapalı'};
const weekday=key=>new Date(key).getUTCDay();
const labelDate=key=>key.split('-').reverse().join('.')+' '+days[weekday(key)];
const uniqueRooms=items=>[...new Map(items.map(p=>[p.room_type,p])).values()];
function canLeave(){
  return !dirty || confirm('Kaydedilmemiş fiyat değişiklikleri silinsin mi?');
}
function changeCount(){
  const keys=new Set([...Object.keys(current.daily_rates),...Object.keys(draft)]);
  const count=[...keys].filter(k=>JSON.stringify(draft[k])!==JSON.stringify(current.daily_rates[k])).length;
  dirty=count>0;
  $('changes').textContent=count?count+' gün değişti':'Kaydedilmemiş değişiklik yok';
  $('save-rates').disabled=$('undo').disabled=!dirty;
}
function selectProduct(p){
  if(!p)return;
  current=p;
  dirty=false;
  draft=structuredClone(p.daily_rates);
  $('chosen').value=p.hotel_id;
  const items=products.filter(r=>r.hotel_id===p.hotel_id);
  function tab(r,title,active){
    const b=action(title,()=>{if(!active && canLeave())selectProduct(r);},active?'selected':'');
    b.setAttribute('aria-pressed',String(active));
    return b;
  }
  $('room-tabs').replaceChildren(...uniqueRooms(items).map(r=>tab(r,r.room_name,r.room_type===p.room_type)));
  $('plan-tabs').replaceChildren(...items.filter(r=>r.room_type===p.room_type).map(r=>tab(r,r.board,r.product_id===p.product_id)),
    action('+ Pansiyon ekle',()=>newRoom(p.hotel_id,p)));
  if($('plan-tabs').children.length>edit.board.options.length)$('plan-tabs').lastElementChild.remove();
  for(const el of document.querySelectorAll('.rail .selected'))el.parentElement.scrollLeft=Math.max(0,el.offsetLeft-10);
  $('room').textContent=p.room_name;
  $('terms').textContent='ID '+p.product_id+' · En fazla '+p.max_guests+' kişi · %'+p.payment.wire_discount_percent+' havale indirimi';
  const first=dates.map(k=>draft[k]).find(Boolean);
  $('basis').value=first?.basis||(Object.keys(draft).length?'room':'person');
  $('age').value='';
  applyMinimum=false;
  setMinimum(first?.min_nights||1);
  drawGrid();
}
function setMinimum(n){
  minimum=Math.min(30,Math.max(1,n));
  $('length').value=minimum+' gece';
}
function period(){
  const start=$('start').value, end=$('end').value;
  const size=(Date.parse(end)-Date.parse(start))/86400000+1;
  if(!Number.isInteger(size)||size<1||size>366)return message('period-error','1–366 gün arasında bir dönem seçin.');
  const chosen=[...$('weekdays').querySelectorAll(':checked')].map(el=>Number(el.value));
  const result=Array.from({length:size},(_,i)=>plus(start,i)).filter(k=>$('weekdays').hidden||chosen.includes(weekday(k)));
  if(!result.length)return message('period-error','Bu döneme denk gelen bir gün seçin.');
  message('period-error','');
  dates=result;
  if(!current)return;
  if(applyMinimum){
    for(const k of dates)if(draft[k])draft[k].min_nights=minimum;
    applyMinimum=false;
  }else setMinimum(dates.map(k=>draft[k]).find(Boolean)?.min_nights||1);
  if(!dirty)$('basis').value=dates.map(k=>draft[k]).find(Boolean)?.basis||$('basis').value;
  drawGrid();
  $('price-scroll').scrollLeft=0;
}
function change(key,field,val){
  for(const date of key?[key]:dates){
    const r=draft[date]??{};
    if(['single','double','child','child2','child3','age'].includes(field)){
      if(r.price && r.basis!=='person')continue;
      r.basis='person';
    }
    if(field==='age'){
      r.age_rates??={};
      if(val==null)delete r.age_rates[$('age').value];
      else r.age_rates[$('age').value]=val;
    }else if(val==null)delete r[field];
    else r[field]=val;
    if(field==='price' && val!=null){
      r.basis=$('basis').value;
      if(r.basis==='room')for(const k of ['single','double','child','child2','child3','age_rates'])delete r[k];
    }
    if(!draft[date] && field!=='min_nights')r.min_nights=minimum;
    if(!draft[date] && (field==='status'||field==='min_nights') && r.status!=='closed')r.rooms=0;
    if(!r.price && r.rooms==null && !r.cta && !r.ctd && r.status!=='closed' && !r.reserved && !r.single && !r.double && !Object.keys(r.age_rates||{}).length && r.child==null && r.child2==null && r.child3==null)delete draft[date];
    else draft[date]=r;
  }
  changeCount();
}
function column(key){
  const r=draft[key]||{}, bulk=!key;
  const date=bulk?'Toplu giriş':labelDate(key);
  const box=element('div','','price-col'+(bulk?' bulk':''));
  const head=element('strong',bulk?current.board:date,'col-head');
  box.append(head);
  const lights=element('div','','col-line');
  lights.append(element('span','Müsaitlik'));
  for(const [value,title] of Object.entries(statuses)){
    const b=action('',()=>{change(key,'status',value);drawGrid();},'light '+value);
    b.title=title;
    b.setAttribute('aria-label',date+' '+title);
    b.setAttribute('aria-pressed',String(!bulk && value===(r.status||(r.price && r.rooms?'open':'closed'))));
    lights.append(b);
  }
  box.append(lights);
  const flags=element('div','','col-line flags');
  for(const field of ['cta','ctd']){
    const label=element('label',field.toUpperCase());
    const input=document.createElement('input');
    input.type='checkbox';
    input.checked=bulk?dates.every(k=>draft[k]?.[field]):!!r[field];
    input.indeterminate=bulk&&!input.checked&&dates.some(k=>draft[k]?.[field]);
    label.title=field==='cta'?'Girişe kapalı':'Çıkışa kapalı';
    input.onchange=()=>{change(key,field,input.checked);drawGrid();};
    label.prepend(input);
    flags.append(label);
  }
  box.append(flags);
  const prices=element('div','','price-fields');
  function number(field,title,unit,initial,placeholder,container=box){
    const label=element('label','','col-line');
    label.append(element('span',title));
    const wrapper=element('div','','unit');
    const input=document.createElement('input');
    input.type='number';
    input.min=['price','single','double'].includes(field)?'0.01':field==='min_nights'?'1':'0';
    input.step=unit==='TRY'?'0.01':'1';
    input.max=field==='min_nights'?'30':unit==='TRY'?'10000000':'9999';
    input.value=initial??'';
    input.placeholder=placeholder??'—';
    input.setAttribute('aria-label',date+' '+title);
    input.oninput=()=>{
      if(!input.validity.valid)return;
      change(key,field,input.value===''?null:input.valueAsNumber);
      if(bulk){
        for(const el of $('price-grid').querySelectorAll('.price-col:not(.bulk)'))el.remove();
        for(const k of dates)$('price-grid').append(column(k));
      }else{
        updateAmounts();
        if(field==='price')box.querySelector('.other-price').textContent='';
      }
    };
    if(container===prices && field!=='price' && different)input.disabled=true;
    input.dataset.field=field;
    wrapper.append(input,element('small',unit));
    label.append(wrapper);
    container.append(label);
  }
  function updateAmounts(){
    if(bulk)return;
    const v=draft[key]||{};
    const available=(v.rooms||0)>(v.reserved||0)&&v.price;
    const status=available?v.status||'open':'closed';
    prices.className='price-fields '+status;
    for(const b of lights.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.classList.contains(status)));
    const other=v.price && v.basis!=='person';
    const band=prices.querySelector('[data-field="age"]');
    if(band)band.disabled=!!other;
    for(const [f,factor] of Object.entries({single:1.5,double:2,child:0.5,child2:0.25,child3:0.25})){
      const input=prices.querySelector('[data-field="'+f+'"]');
      if(input){input.disabled=!!other;input.placeholder=v.price && !other?(Math.round(v.price*factor*100)/100).toFixed(2):'—';}
    }
  }
  number('min_nights','Min. gece','GECE',bulk?null:r.min_nights||minimum);
  number('rooms','Kontenjan','ODA',r.rooms);
  number('reserved','Rezervasyon','ODA',r.reserved,'0');
  const person=$('basis').value==='person';
  const different=r.price && (r.basis||'room')!==$('basis').value;
  number('price',person?'Kişi başı':'Oda başı','TRY',different?null:r.price,different?'Diğer tarife':'—',prices);
  if(person){
    for(const [k,label] of Object.entries({single:'1 yetişkin',double:'2 yetişkin',child:'1. çocuk',child2:'2. çocuk',child3:'3.+ çocuk'}))
      number(k,label,'TRY',r[k],null,prices);
    if($('age').value)number('age',$('age').value+' yaş','TRY',r.age_rates?.[$('age').value],null,prices);
  }
  box.append(prices);
  if(bulk)box.append(element('small','Tüm seçili günlere uygular'));
  else box.append(element('small',different?'Kayıtlı '+(r.basis==='person'?'kişi':'oda')+' fiyatı '+money(r.price):'','other-price'));
  updateAmounts();
  return box;
}
function drawGrid(){
  if(!current)return;
  const person=$('basis').value==='person';
  $('age').disabled=!person;
  $('person-help').hidden=!person;
  $('range-label').textContent=dates.length+' gün · '+labelDate(dates[0])+' – '+labelDate(dates.at(-1));
  $('price-grid').replaceChildren(column(null),...dates.map(column));
  message('rate-error','');
  changeCount();
}
function initRates(){
  $('start').value=today();
  $('end').value=plus(today(),30);
  for(const n of [1,2,3,4,5,6,0]){
    const label=element('label',days[n]);
    const box=document.createElement('input');
    box.type='checkbox';box.value=n;
    label.prepend(box);$('weekdays').append(label);
  }
  for(const radio of document.querySelectorAll('[name=days]'))radio.onchange=()=>$('weekdays').hidden=radio.value==='all';
  $('period').onsubmit=e=>{e.preventDefault();period();};
  $('less').onclick=()=>{setMinimum(minimum-1);applyMinimum=true;};
  $('more').onclick=()=>{setMinimum(minimum+1);applyMinimum=true;};
  $('basis').onchange=drawGrid;
  $('age').onchange=drawGrid;
  $('chosen').onchange=()=>{
    if(canLeave())selectProduct(products.find(p=>p.hotel_id===$('chosen').value));
    else $('chosen').value=current.hotel_id;
  };
  $('add-room').onclick=()=>newRoom(current.hotel_id);
  $('base').onclick=()=>openEdit(current,'rates');
  for(const rail of document.querySelectorAll('.rail')){
    const strip=rail.querySelector('div');
    rail.firstElementChild.onclick=()=>strip.scrollBy({left:-300,behavior:'smooth'});
    rail.lastElementChild.onclick=()=>strip.scrollBy({left:300,behavior:'smooth'});
  }
  $('undo').onclick=()=>{if(canLeave())selectProduct(current);};
  $('clear-period').onclick=()=>{
    if(!confirm('Seçili günlerin fiyat ve kontenjanı silinsin mi? Kaydetmeden önce geri alabilirsiniz.'))return;
    dates.forEach(k=>delete draft[k]);drawGrid();
  };
  $('save-rates').onclick=async()=>{
    const bad=$('price-grid').querySelector(':invalid');
    if(bad)return bad.reportValidity();
    for(const [key,r] of Object.entries(draft)){
      if(r.reserved>(r.rooms||0))return message('rate-error',labelDate(key)+' · Rezervasyon kontenjanı aşamaz.');
      if(!r.price && r.rooms==null && !r.cta&&!r.ctd&&r.status!=='closed')return message('rate-error',labelDate(key)+' · Fiyat veya kontenjan girin.');
    }
    const button=$('save-rates');
    button.disabled=true;
    try{
      await save({daily_rates:draft});
      message('notice','Fiyatlar ve kontenjan kaydedildi.');
    }catch(e){message('rate-error',e.message);button.disabled=false;}
  };
  window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue=true;}});
  period();
}
