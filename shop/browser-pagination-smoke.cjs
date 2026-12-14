// Start isolated headless Chrome on port 9223, then run with a local shop URL.
// API fixtures exercise the real templates and Vue code without creating store data.
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
 const base=process.argv[2]||'http://127.0.0.1:8001';
 const tabs=await fetch('http://127.0.0.1:9223/json').then(r=>r.json());
 const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
 let seq=0,version=1,changed=false;const pending=new Map(),errors=[],calls=[];
 const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++seq,{resolve,reject});ws.send(JSON.stringify({id:seq,method,params}));});
 const product=id=>({id,name:'محصول '+id,slug:'product-'+id,price:'1000',quantity:10,category:1,category_name:'دسته آزمایشی',images:[]});
 const category={id:1,name:'دسته آزمایشی',slug:'food',product_count:120};
 ws.onmessage=async event=>{
  const m=JSON.parse(event.data);if(pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);}
  if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails);
  if(m.method!=='Fetch.requestPaused')return;
  const url=new URL(m.params.request.url);calls.push(url.pathname+url.search);let data;
  if(url.hostname==='fonts.googleapis.com'){await send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'text/css'}],body:''});return;}
  if(url.pathname==='/crm/'&&process.argv[3]){await send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'text/html; charset=utf-8'}],body:fs.readFileSync(process.argv[3]).toString('base64')});return;}
  if(url.pathname.startsWith('/api/lists/')){
   const scope=url.pathname.split('/')[3],page=Number(url.searchParams.get('page')||1);
   if(url.searchParams.has('check'))data={changed};
   else{const results=scope.startsWith('crm-')?Array.from({length:20},(_,i)=>'<tr><td>ردیف '+((page-1)*20+i+1)+'</td><td>نمونه</td><td>فعال</td><td>۱۰۰۰</td><td></td><td></td></tr>'):scope==='products'?Array.from({length:12},(_,i)=>product((page-1)*12+i+1)):scope==='categories'?[category]:scope==='addresses'?[{id:1,label:'خانه',address:'نشانی نمونه',is_default:true}]:Array.from({length:12},(_,i)=>({id:(page-1)*12+i+1,status:'pending',total:'1000',created_at:new Date().toISOString(),items:[],history:[]}));data={snapshot:scope+'-'+version,page,total:scope==='categories'||scope==='addresses'?1:120,total_pages:scope==='categories'||scope==='addresses'?1:10,page_size:12,results};}
  }else if(url.pathname==='/api/store/')data={store:{name:'فروشگاه عظیمی',ordering_enabled:true},delivery_methods:[],banners:[]};
  else if(url.pathname==='/api/auth/me/')data={authenticated:true,username:'preview'};
  else if(url.pathname==='/api/cart/')data={items:[],total:0};
  else if(url.pathname==='/api/account/profile/')data={first_name:'آزمایشی',address:'',addresses:[]};
  else if(url.pathname.startsWith('/api/category/'))data=category;
  else if(url.pathname.startsWith('/api/products/product-'))data=product(Number(url.pathname.match(/product-(\d+)/)[1]));
  if(data===undefined)await send('Fetch.continueRequest',{requestId:m.params.requestId});
  else await send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'application/json'}],body:Buffer.from(JSON.stringify(data)).toString('base64')});
 };
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const wait=async expression=>{for(let i=0;i<80;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw Error('Timed out: '+expression);};
 try{
  await send('Runtime.enable');await send('Page.enable');await send('Fetch.enable',{patterns:[{urlPattern:'*/api/*',requestStage:'Request'},{urlPattern:'*/crm/',requestStage:'Request'},{urlPattern:'https://fonts.googleapis.com/*',requestStage:'Request'}]});
  for(const width of [390,1440]){
   await send('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<500});
   await send('Page.navigate',{url:base+'/home'});await wait(`document.querySelectorAll('.product-card').length===12&&!document.querySelector('[v-cloak]')`);
   assert.equal(await evaluate(`document.documentElement.scrollWidth<=innerWidth`),true);
   await evaluate(`document.querySelector('.pagination-bar button[aria-label="صفحه بعد"]').click()`);
   await wait(`document.querySelector('.product-card h3').innerText==='محصول 13'`);
   await evaluate(`document.querySelector('.pagination-bar button[aria-label="صفحه بعد"]').click()`);
   await wait(`document.querySelector('.product-card h3').innerText==='محصول 25'`);
   await evaluate(`document.querySelector('.pagination-bar button[aria-label="صفحه بعد"]').click()`);
   await wait(`document.querySelector('.product-card h3').innerText==='محصول 37'`);
   assert.deepEqual(await evaluate(`[...[...SnapshotPager.instances].find(p=>p.scope==='products').cache.keys()].sort()`),[3,4,5]);
   assert.equal(await evaluate(`document.querySelectorAll('.product-card').length`),12);
   changed=true;await evaluate(`[...SnapshotPager.instances].find(p=>p.scope==='products').check()`);
   await wait(`!!document.querySelector('.list-update-notice')`);assert.equal(await evaluate(`document.querySelector('.product-card h3').innerText`),'محصول 37');
   version++;changed=false;await evaluate(`document.querySelector('.list-update-notice button').click()`);await wait(`document.querySelector('.product-card h3').innerText==='محصول 1'&&!document.querySelector('.list-update-notice')`);
   await evaluate(`document.querySelector('.bottom-nav a[href="/categories"]').click()`);await wait(`!!document.querySelector('.category-grid-card')`);
   await evaluate(`document.querySelector('.category-grid-card').click()`);await wait(`!!document.querySelector('.categories-page .pagination-bar')`);
   await evaluate(`document.querySelector('.bottom-nav a[href="/orders"]').click()`);await wait(`document.querySelectorAll('.order').length===12`);
   await evaluate(`document.querySelector('.pagination-bar button[aria-label="صفحه بعد"]').click()`);await wait(`document.querySelector('.order b').innerText.includes('13')`);
   await evaluate(`document.querySelector('.bottom-nav a[href="/account"]').click()`);await wait(`!!document.querySelector('.account-menu')`);
   await evaluate(`document.querySelector('.account-menu a[href="/account/orders"]').click()`);await wait(`document.querySelectorAll('.account-content .order').length===12`);
   await evaluate(`document.querySelector('.account-content .pagination-bar button[aria-label="صفحه بعد"]').click()`);await wait(`document.querySelector('.account-content .order b').innerText.includes('25')`);
  }
  if(process.argv[3])for(const width of [390,1440]){
   await send('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<500});await send('Page.navigate',{url:base+'/crm/'});
   await wait(`document.readyState==='complete'&&!!document.querySelector('.nav [data-target="products"]')`);
   for(const section of ['products','orders','categories','users']){
    if(width<500)await evaluate(`document.querySelector('#menu').click()`);
    await evaluate(`document.querySelector('.nav [data-target="${section}"]').click()`);
    await wait(`document.querySelectorAll('#${section} [data-snapshot-list] tr').length===20`);
    await evaluate(`document.querySelector('#${section} .pagination-bar button[aria-label="صفحه بعد"]').click()`);
    await wait(`document.querySelector('#${section} [data-snapshot-list] td').innerText==='ردیف 21'`);
    changed=true;await evaluate(`[...SnapshotPager.instances].find(p=>p.scope==='crm-${section}').check()`);await wait(`!!document.querySelector('#${section} .list-update-notice')`);
    changed=false;version++;await evaluate(`document.querySelector('#${section} .list-update-notice button').click()`);await wait(`document.querySelector('#${section} [data-snapshot-list] td').innerText==='ردیف 1'`);
   }
   assert.equal(await evaluate(`document.documentElement.scrollWidth<=innerWidth`),true);
  }
  assert.deepEqual(errors,[]);console.log(JSON.stringify({phone:true,desktop:true,threePageCache:true,onePageInDOM:true,frozenUntilRefresh:true,categories:true,bothOrderScreens:true,runtimeErrors:errors}));
 }finally{await send('Fetch.disable');ws.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
