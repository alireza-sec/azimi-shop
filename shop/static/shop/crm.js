/* Progressive enhancement: add products without leaving the CRM product list. */
(()=>{
 const dialog=document.getElementById('crm-product-dialog');
 if(!dialog||!dialog.showModal)return;
 const body=dialog.querySelector('.crm-product-body');
 const status=dialog.querySelector('.crm-product-status');
 const retry=dialog.querySelector('[data-retry-product]');
 let loaded=false,saving=false,opener=null,controller=null,closing=false;
 const reduced=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
 const showError=message=>{status.textContent=message;status.hidden=false;};
 const close=()=>{
  if(saving||closing)return;
  closing=true;controller?.abort();dialog.classList.add('closing');
  setTimeout(()=>{dialog.close();dialog.classList.remove('closing');document.body.style.overflow='';closing=false;opener?.focus();},reduced()?0:220);
 };
 async function load(){
  status.hidden=true;retry.hidden=true;body.setAttribute('aria-busy','true');
  body.textContent='در حال آماده‌سازی فرم…';controller=new AbortController();
  try{
   const response=await fetch('/crm/product/add/',{headers:{'X-CRM-Modal':'product','Accept':'application/json'},credentials:'same-origin',signal:controller.signal});
   if(!response.ok||response.redirected)throw Error('فرم دریافت نشد. دسترسی یا اتصال خود را بررسی کنید.');
   const data=await response.json();body.innerHTML=data.html;loaded=true;
   body.querySelector('input:not([type=hidden]),select,textarea')?.focus({preventScroll:true});
  }catch(error){if(error.name!=='AbortError'){body.textContent='';showError(error.message);retry.hidden=false;}}
  finally{body.removeAttribute('aria-busy');}
 }
 document.querySelector('[data-add-product]')?.addEventListener('click',event=>{
  if((event.button!=null&&event.button!==0)||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  event.preventDefault();opener=event.currentTarget;dialog.showModal();document.body.style.overflow='hidden';
  if(!loaded)load();else body.querySelector('input:not([type=hidden]),select,textarea')?.focus({preventScroll:true});
 });
 dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
 dialog.addEventListener('click',event=>{
  if(event.target.closest('[data-close-product]'))close();
  if(event.target===dialog){const rect=dialog.getBoundingClientRect();if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)close();}
 });
 retry.addEventListener('click',load);
 dialog.addEventListener('submit',async event=>{
  if(event.target.id!=='crm-product-form')return;
  event.preventDefault();if(saving)return;
  const form=event.target,payload=new FormData(form),submit=form.querySelector('[type=submit]');
  saving=true;status.hidden=true;submit.textContent='در حال ذخیره…';
  form.querySelectorAll('input,select,textarea').forEach(field=>field.disabled=true);
  dialog.querySelectorAll('button').forEach(button=>button.disabled=true);form.setAttribute('aria-busy','true');
  try{
   const response=await fetch(form.action,{method:'POST',headers:{'X-CRM-Modal':'product','Accept':'application/json'},credentials:'same-origin',body:payload});
   if(response.redirected)throw Error('نشست شما پایان یافته است. دوباره وارد حساب مدیریت شوید.');
   const data=await response.json().catch(()=>{throw Error('ذخیره انجام نشد. اتصال و دسترسی خود را بررسی کنید.');});
   if(response.status===422){body.innerHTML=data.html;body.querySelector('[aria-invalid=true],.errorlist')?.focus();return;}
   if(!response.ok)throw Error('ذخیره محصول انجام نشد. دوباره تلاش کنید.');
   const rows=document.getElementById('crm-product-rows');rows.insertAdjacentHTML('afterbegin',data.row_html);rows.firstElementChild.classList.add('crm-new-row');
   document.getElementById('crm-product-count').textContent=data.product_count;
   loaded=false;saving=false;close();
   const toast=document.getElementById('crm-toast');toast.textContent='محصول با موفقیت اضافه شد.';toast.hidden=false;clearTimeout(toast.dismissTimer);toast.dismissTimer=setTimeout(()=>toast.hidden=true,3500);
  }catch(error){showError(error.message);}
  finally{saving=false;form.removeAttribute('aria-busy');form.querySelectorAll('input,select,textarea').forEach(field=>field.disabled=false);dialog.querySelectorAll('button').forEach(button=>button.disabled=false);if(submit.isConnected)submit.textContent='ذخیره محصول';}
 });
})();
