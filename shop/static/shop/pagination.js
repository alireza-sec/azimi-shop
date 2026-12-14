/* One rendered page; at most previous/current/next retained, including during races. */
class SnapshotPager {
 constructor(api, scope, publish=()=>{}) {
  this.api=api;this.scope=scope;this.publish=publish;this.cache=new Map();this.pending=new Map();this.epoch=0;
  this.state={page:1,requestedPage:1,total_pages:1,total:0,results:[],loading:false,error:'',changed:false,expired:false};
  SnapshotPager.instances.add(this);
 }
 emit(patch={}){Object.assign(this.state,patch);this.publish({...this.state});}
 async request(url, options={}){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
  this.controllers.add(controller);
  try{return await this.api(url,{...options,signal:controller.signal});}
  finally{clearTimeout(timer);this.controllers.delete(controller);}
 }
 async open(filters={}, force=false){
  if(this.state.snapshot&&JSON.stringify(filters)===JSON.stringify(this.filters)&&!force)return;
  this.cancel();this.controllers=new Set();this.filters={...filters};const epoch=this.epoch;
  if(!force){this.cache.clear();this.emit({snapshot:null,results:[],total:0,page:1,total_pages:1});}
  this.emit({loading:true,error:''});
  try{
   const data=await this.request(`/api/lists/${this.scope}/`,{method:'POST',body:JSON.stringify(filters)});
   if(epoch!==this.epoch)return;
   this.cache.clear();this.pending.clear();this.cache.set(1,data.results);
   this.emit({...data,requestedPage:1,loading:false,changed:false,expired:false});this.prefetch();
  }catch(e){if(epoch===this.epoch)this.emit({loading:false,expired:this.state.expired||!!e.expired,changed:this.state.changed||!!e.expired,error:e.name==='AbortError'?'دریافت فهرست طول کشید؛ دوباره تلاش کنید.':e.message});}
 }
 cancel(){this.epoch++;this.controllers?.forEach(c=>c.abort());this.pending.clear();}
 trim(page){
  for(const n of this.cache.keys())if(Math.abs(n-page)>1)this.cache.delete(n);
  // Abort prefetches outside the new window. Late responses also check the window.
  for(const [n,task] of this.pending)if(Math.abs(n-page)>1){task.controller.abort();this.pending.delete(n);}
 }
 async fetchPage(number){
  if(this.cache.has(number))return this.cache.get(number);
  if(this.pending.has(number))return this.pending.get(number).promise;
  const epoch=this.epoch,snapshot=this.state.snapshot,controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),20000);this.controllers.add(controller);
  const task={controller};
  task.promise=(async()=>{
   try{
    const data=await this.api(`/api/lists/${this.scope}/${snapshot}/?page=${number}`,{signal:controller.signal});
    if(epoch===this.epoch&&Math.abs(number-this.target)<=1)this.cache.set(number,data.results);
    return data.results;
   }finally{clearTimeout(timer);this.controllers.delete(controller);if(this.pending.get(number)===task)this.pending.delete(number);}
  })();
  this.pending.set(number,task);return task.promise;
 }
 async go(number){
  number=Number(number);if(!Number.isInteger(number)||number<1||number>this.state.total_pages||!this.state.snapshot)return;
  const epoch=this.epoch;this.target=number;this.trim(number);this.emit({requestedPage:number,loading:true,error:''});
  try{
   const rows=await this.fetchPage(number);
   if(epoch!==this.epoch||number!==this.target)return;
   this.emit({page:number,results:rows,loading:false});this.prefetch();
  }catch(e){if(epoch===this.epoch&&number===this.target)this.emit({loading:false,expired:this.state.expired||!!e.expired,changed:this.state.changed||!!e.expired,error:e.name==='AbortError'?'دریافت صفحه طول کشید؛ دوباره تلاش کنید.':e.message});}
 }
 prefetch(){
  this.target=this.state.page;this.trim(this.target);
  for(const number of [this.target-1,this.target+1])if(number>=1&&number<=this.state.total_pages)this.fetchPage(number).catch(()=>{});
 }
 async check(){
  if(!this.state.snapshot||this.state.loading||this.checking||this.state.changed)return;
  this.checking=true;const epoch=this.epoch;
  try{const data=await this.request(`/api/lists/${this.scope}/${this.state.snapshot}/?check=1`);if(epoch===this.epoch&&data.changed)this.emit({changed:true});}
  catch(e){if(epoch===this.epoch&&e.expired)this.emit({changed:true,expired:true});}
  finally{this.checking=false;}
 }
 refresh(){return this.open(this.filters||{},true);}
 destroy(){this.cancel();this.cache.clear();SnapshotPager.instances.delete(this);}
}
SnapshotPager.instances=new Set();
if(typeof window!=='undefined'){
 const check=()=>{if(!document.hidden&&navigator.onLine!==false)SnapshotPager.instances.forEach(p=>p.check());};
 setInterval(check,30000);window.addEventListener('focus',check);window.addEventListener('online',check);document.addEventListener('visibilitychange',check);
}
const ListPagination={
 props:['state'],emits:['page','refresh'],data:()=>({jump:''}),
 computed:{numbers(){const s=this.state,values=[1,s.page-1,s.page,s.page+1,s.total_pages];return [...new Set(values.filter(n=>n>0&&n<=s.total_pages))].sort((a,b)=>a-b);}},
 template:`<div v-if="state" class="list-pagination"><transition name="list-notice"><div v-if="state.changed" class="list-update-notice" role="status"><span>{{ state.expired?'نسخه این فهرست منقضی شده است.':'اطلاعات تازه‌ای برای این فهرست موجود است.' }}</span><button type="button" :disabled="state.loading" @click="$emit('refresh')">دریافت نسخه تازه</button></div></transition><transition name="list-notice"><div v-if="state.loading" class="list-loading" role="status"><span class="list-loading-dots" aria-hidden="true"><i></i><i></i><i></i></span>در حال دریافت فهرست…</div></transition><p v-if="state.error" class="error" role="alert">{{ state.error }} <button type="button" :disabled="state.loading" @click="state.expired||!state.snapshot?$emit('refresh'):$emit('page',state.requestedPage||state.page)">تلاش دوباره</button></p><nav v-if="state.total_pages>1" class="pagination-bar" aria-label="صفحه‌بندی" :aria-busy="state.loading"><button type="button" :disabled="state.page===1||state.loading" @click="$emit('page',state.page-1)" aria-label="صفحه قبل">→</button><template v-for="(n,i) in numbers" :key="n"><span v-if="i&&n-numbers[i-1]>1" aria-hidden="true">…</span><button type="button" :disabled="state.loading" :class="{selected:n===state.page}" :aria-current="n===state.page?'page':undefined" @click="$emit('page',n)">{{ n.toLocaleString('fa-IR') }}</button></template><button type="button" :disabled="state.page===state.total_pages||state.loading" @click="$emit('page',state.page+1)" aria-label="صفحه بعد">←</button></nav><div v-if="state.total_pages>1" class="pagination-meta"><span role="status">صفحه {{ state.page.toLocaleString('fa-IR') }} از {{ state.total_pages.toLocaleString('fa-IR') }} · {{ state.total.toLocaleString('fa-IR') }} مورد{{ state.loading?' · در حال دریافت…':'' }}</span><form @submit.prevent="$emit('page',Number(jump));jump=''"><label>رفتن به <input v-model="jump" type="number" min="1" :max="state.total_pages" inputmode="numeric" aria-label="شماره صفحه" required></label><button :disabled="state.loading">برو</button></form></div></div>`
};
