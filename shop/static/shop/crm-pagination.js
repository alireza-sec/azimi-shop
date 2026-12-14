/* CRM uses the same three-page cache, without migrating the CRM to a new framework. */
(()=>{
 const pagers=new Map();
 const api=async(url,options={})=>{
  const token=document.cookie.split('; ').find(c=>c.startsWith('csrftoken='))?.split('=')[1]||'';
  const response=await fetch(url,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json','X-CSRFToken':token}});
  const data=await response.json().catch(()=>({detail:'دریافت فهرست انجام نشد.'}));
  if(!response.ok){const error=Error(data.detail||'دسترسی یا اتصال خود را بررسی کنید.');error.expired=!!data.expired;throw error;}
  return data;
 };
 function start(section){
  const rows=document.querySelector(`#${section} [data-snapshot-list]`);if(!rows)return;
  const scope=rows.dataset.snapshotList;if(pagers.has(scope))return;
  const host=document.createElement('div');host.className='list-pagination';rows.closest('.panel').after(host);
  let lastKey='';
  const pager=new SnapshotPager(api,scope,state=>{
   rows.closest('table').setAttribute('aria-busy',String(state.loading));
   const key=state.snapshot+'-'+state.page;
   if(state.snapshot&&key!==lastKey){
    rows.innerHTML=state.results.join('')||'<tr><td colspan="6">هنوز موردی ثبت نشده است.</td></tr>';
    rows.classList.remove('list-page-motion');void rows.offsetWidth;rows.classList.add('list-page-motion');lastKey=key;
   }
   host.replaceChildren();
   const button=(text,action,disabled=false)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.disabled=disabled;b.onclick=action;return b;};
   if(state.changed){const notice=document.createElement('div');notice.className='list-update-notice';notice.setAttribute('role','status');notice.append(document.createTextNode(state.expired?'نسخه این فهرست منقضی شده است.':'اطلاعات تازه‌ای برای این فهرست موجود است.'),button('دریافت نسخه تازه',()=>pager.refresh(),state.loading));host.append(notice);}
   if(state.loading){const loading=document.createElement('div');loading.className='list-loading';loading.setAttribute('role','status');loading.innerHTML='<span class="list-loading-dots" aria-hidden="true"><i></i><i></i><i></i></span>در حال دریافت فهرست…';host.append(loading);}
   if(state.error){const error=document.createElement('p');error.className='error';error.setAttribute('role','alert');error.append(document.createTextNode(state.error),button('تلاش دوباره',()=>state.expired||!state.snapshot?pager.refresh():pager.go(state.requestedPage||state.page),state.loading));host.append(error);}
   if(state.total_pages<2)return;
   const nav=document.createElement('nav');nav.className='pagination-bar';nav.setAttribute('aria-label','صفحه‌بندی');
   nav.append(button('→',()=>pager.go(state.page-1),state.loading||state.page===1));nav.lastChild.setAttribute('aria-label','صفحه قبل');
   const numbers=[...new Set([1,state.page-1,state.page,state.page+1,state.total_pages].filter(n=>n>0&&n<=state.total_pages))].sort((a,b)=>a-b);
   numbers.forEach((n,i)=>{if(i&&n-numbers[i-1]>1)nav.append(document.createTextNode('…'));const b=button(n.toLocaleString('fa-IR'),()=>pager.go(n),state.loading);if(n===state.page){b.className='selected';b.setAttribute('aria-current','page');}nav.append(b);});
   nav.append(button('←',()=>pager.go(state.page+1),state.loading||state.page===state.total_pages));nav.lastChild.setAttribute('aria-label','صفحه بعد');
   const meta=document.createElement('div');meta.className='pagination-meta';meta.setAttribute('role','status');meta.textContent=`صفحه ${state.page.toLocaleString('fa-IR')} از ${state.total_pages.toLocaleString('fa-IR')} · ${state.total.toLocaleString('fa-IR')} مورد${state.loading?' · در حال دریافت…':''}`;
   const form=document.createElement('form'),input=document.createElement('input');input.type='number';input.min=1;input.max=state.total_pages;input.required=true;input.inputMode='numeric';input.setAttribute('aria-label','شماره صفحه');const go=button('برو',()=>{},state.loading);go.type='submit';form.append(document.createTextNode('رفتن به '),input,go);form.onsubmit=e=>{e.preventDefault();pager.go(Number(input.value));};meta.append(form);host.append(nav,meta);
  });
  pagers.set(scope,pager);pager.open();
 }
 document.querySelectorAll('[data-target]').forEach(b=>b.addEventListener('click',()=>start(b.dataset.target)));
 start(document.querySelector('.section.active')?.id);
 document.addEventListener('crm-list-changed',()=>pagers.forEach(p=>p.check()));
 window.addEventListener('pagehide',event=>{if(!event.persisted)pagers.forEach(p=>p.destroy());});
})();
