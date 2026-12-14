// Read-only browser integration check using isolated, intercepted catalog data.
// Start a separate Chrome with --headless --remote-debugging-port=9223
// and a temporary --user-data-dir, then run this file with the local shop URL.
const assert = require('node:assert/strict');
(async()=>{
 const base=process.argv[2]||'http://127.0.0.1:8000';
 const tabs=await fetch('http://127.0.0.1:9223/json').then(r=>r.json());
 const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise(r=>ws.onopen=r);
 let seq=0;const pending=new Map();const errors=[];
 const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++seq,{resolve,reject});ws.send(JSON.stringify({id:seq,method,params}));});
 const photos=[{id:1,image_url:'https://example.test/cover.svg',alt_text:'Cover',position:0,is_cover:true},{id:2,image_url:'https://example.test/detail.svg',alt_text:'Detail',position:1,is_cover:false}];
 const product={id:777,name:'برنج آزمایشی',slug:'browser-rice',description:'نمونه برای بررسی رابط کاربری',price:'1000',quantity:10,sku:'TEST-R1',unit:'بسته',category:888,category_name:'مواد غذایی',images:photos,image_url:''};
 const address={id:1,label:'خانه',address:'خیابان نمونه',city:'تهران',postal_code:'12345',recipient_name:'گیرنده آزمایشی',recipient_phone:'09120000000',is_default:true};
 const fixtures={
  '/api/products/':[product],'/api/categories/':[{id:888,name:'مواد غذایی',slug:'food',parent:null}],
  '/api/store/':{store:{name:'فروشگاه آزمایشی',ordering_enabled:true,minimum_order_amount:'0',phone:'09120000000',address:'نشانی فروشگاه',announcement:'به فروشگاه خوش آمدید'},delivery_methods:[{id:3,name:'ارسال فروشگاه',kind:'delivery',fee:'500',instructions:'ارسال روز بعد'},{id:4,name:'تحویل حضوری',kind:'pickup',fee:'0',instructions:'از فروشگاه تحویل بگیرید'}],banners:[{id:1,title:'پیشنهاد ویژه',subtitle:'انتخاب فروشگاه',product_slug:product.slug,image_url:photos[0].image_url}]},
  '/api/auth/me/':{authenticated:true,username:'browser-customer'},
  '/api/cart/':{items:[{id:1,product,quantity:2,subtotal:'2000'}],total:'2000'},
  '/api/account/profile/':{first_name:'نام',last_name:'آزمایشی',phone:'09120000000',address:address.address,addresses:[address]},
  '/api/orders/':[{id:1,total:'2500',status:'confirmed',created_at:new Date().toISOString(),items:[{product_name:product.name,quantity:2,subtotal:'2000',unit:'بسته'}],delivery_name:'ارسال فروشگاه',delivery_fee:'500',history:[{id:1,new_status:'pending',created_at:new Date().toISOString()},{id:2,new_status:'confirmed',created_at:new Date().toISOString()}]}]
 };
 ws.onmessage=async e=>{
  const m=JSON.parse(e.data);
  if(pending.has(m.id)){const {resolve,reject}=pending.get(m.id);pending.delete(m.id);m.error?reject(Error(JSON.stringify(m.error))):resolve(m.result);}
  if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);
  if(m.method==='Fetch.requestPaused'){
   const url=new URL(m.params.request.url);let data=fixtures[url.pathname];
   if(url.pathname.startsWith('/api/lists/')){const scope=url.pathname.split('/')[3],results=scope==='products'?[product]:scope==='categories'?[{id:888,name:'مواد غذایی',slug:'food',parent:null}]:scope==='addresses'?[address]:fixtures['/api/orders/'];data=url.searchParams.has('check')?{changed:false}:{snapshot:scope+'-fixture',page:1,total:results.length,total_pages:1,results};}
   if(url.pathname==='/api/products/'+product.slug+'/')data=product;
   if(url.hostname==='example.test')await send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'image/svg+xml'}],body:Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200"><rect width="200" height="200" fill="#c9b7df"/></svg>').toString('base64')});
   else if(data!==undefined)await send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'application/json'}],body:Buffer.from(JSON.stringify(data)).toString('base64')});
   else await send('Fetch.continueRequest',{requestId:m.params.requestId});
  }
 };
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
 const wait=async expression=>{for(let i=0;i<60;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,200));}throw Error('Timed out: '+expression);};
 try{
  await send('Runtime.enable');await send('Page.enable');
  await send('Fetch.enable',{patterns:[{urlPattern:'*/api/*',requestStage:'Request'},{urlPattern:'https://example.test/*',requestStage:'Request'}]});
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await send('Page.navigate',{url:base+'/home'});
  await wait(`document.querySelector('.slide h2')?.innerText==='پیشنهاد ویژه'`);
  await evaluate(`window.commerceNavigationToken='same-app-instance'`);
  await evaluate(`document.querySelector('.slide a').click()`);
  await wait(`document.querySelectorAll('.gallery-thumbnails button').length===2`);
  await evaluate(`document.querySelectorAll('.gallery-thumbnails button')[1].click()`);
  await wait(`document.querySelector('.gallery-stage img')?.src.endsWith('detail.svg')`);
  await evaluate(`document.querySelector('.cart-trigger').click()`);
  await wait(`document.querySelectorAll('.delivery-option').length===2`);
  const total=await evaluate(`document.querySelector('.checkout-total').innerText`);
  assert(total.includes('۲٬۵۰۰'));
  await evaluate(`document.querySelectorAll('.delivery-option input')[1].click()`);
  await wait(`document.querySelector('.dialog form .note:last-of-type')?.innerText.includes('تحویل حضوری')`);
  assert.equal(await evaluate(`document.querySelector('textarea[autocomplete="street-address"]')===null`),true);
  await evaluate(`document.querySelector('.dialog .heading button').click();document.querySelector('.bottom-nav a[href="/account"]').click()`);
  await wait(`!!document.querySelector('.account-menu a[href="/account/orders"]')`);
  await evaluate(`document.querySelector('.account-menu a[href="/account/orders"]').click()`);
  await wait(`!!document.querySelector('.order-timeline')`);
  await evaluate(`document.querySelector('.order-timeline summary').click()`);
  assert.equal(await evaluate(`document.querySelectorAll('.order-timeline li').length`),2);
  await evaluate(`document.querySelector('.account-back').click()`);
  await wait(`!!document.querySelector('.account-menu a[href="/account/address"]')&&!document.querySelector('.account-detail-open')`);
  await evaluate(`document.querySelector('.account-menu a[href="/account/address"]').click()`);
  await wait(`!!document.querySelector('.address-card-actions button')`);
  await evaluate(`document.querySelector('.address-card-actions button').click()`);
  await wait(`!!document.querySelector('input[autocomplete="postal-code"]')`);
  assert.equal(await evaluate(`document.querySelector('input[autocomplete="postal-code"]').value`),'12345');
  await send('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});
  const layout=await evaluate(`({columns:getComputedStyle(document.querySelector('.account-layout')).gridTemplateColumns,sidebar:getComputedStyle(document.querySelector('.account-sidebar')).display,overflow:document.documentElement.scrollWidth>innerWidth})`);
  assert.equal(layout.sidebar,'block');assert.equal(layout.overflow,false);assert(layout.columns.startsWith('280px'));
  assert.deepEqual(errors,[]);
  assert.equal(await evaluate(`window.commerceNavigationToken`),'same-app-instance','Internal links must not reload the document');
  console.log(JSON.stringify({banner:true,gallery:true,deliveryTotal:true,pickup:true,timeline:true,addressFields:true,desktopLayout:layout,runtimeErrors:errors}));
 }finally{await send('Fetch.disable');ws.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
