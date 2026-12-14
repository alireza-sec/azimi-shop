// Optional live browser smoke test. Start a separate Chrome with
// --headless --remote-debugging-port=9223 --user-data-dir=<temporary-directory>
// then: node shop/browser-update-smoke.cjs http://127.0.0.1:8000
const assert = require('node:assert/strict');
(async () => {
 const base = process.argv[2] || 'http://127.0.0.1:8000';
 const tabs = await fetch('http://127.0.0.1:9223/json').then(r=>r.json());
 const target = tabs.find(t=>t.type==='page');
 const ws = new WebSocket(target.webSocketDebuggerUrl);
 await new Promise(resolve=>ws.onopen=resolve);
 let seq=0;const pending=new Map();const errors=[];
 const send=(method,params={})=>new Promise((resolve,reject)=>{
  const id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));
 });
 ws.onmessage=async event=>{
  const message=JSON.parse(event.data);
  if(pending.has(message.id)){
   const {resolve,reject}=pending.get(message.id);pending.delete(message.id);
   if(message.error)reject(Error(JSON.stringify(message.error)));else resolve(message.result);
  }
  if(message.method==='Runtime.exceptionThrown')errors.push(message.params.exceptionDetails.text);
  if(message.method==='Fetch.requestPaused')await send('Fetch.fulfillRequest',{
   requestId:message.params.requestId,responseCode:200,
   responseHeaders:[{name:'Content-Type',value:'application/json'},{name:'Cache-Control',value:'no-cache'}],
   body:Buffer.from(JSON.stringify({version:'browser-simulated-next-release',interval:5000})).toString('base64')
  });
 };
 const evaluate=async expression=>{
  const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
  if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;
 };
 const waitFor=async expression=>{
  for(let attempt=0;attempt<60;attempt++){
   if(await evaluate(expression))return;
   await new Promise(resolve=>setTimeout(resolve,250));
  }
  throw Error('Timed out waiting for '+expression);
 };
 try {
  await send('Runtime.enable');await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await send('Emulation.setTouchEmulationEnabled',{enabled:true});
  await send('Page.navigate',{url:base+'/home'});
  await waitFor(`document.querySelector('main .carousel') && !document.querySelector('[v-cloak]')`);
  const home=await evaluate(`document.querySelector('main .carousel').innerText`);
  assert(home.trim().length>0);
  await evaluate(`document.querySelector('.cart-trigger').click()`);
  await waitFor(`!!document.querySelector('form input')`);
  await evaluate(`(()=>{const input=document.querySelector('form input');input.value='unsaved-test';input.dispatchEvent(new Event('input',{bubbles:true}));})()`);
  await evaluate(`document.querySelector('.dialog .heading button').click()`);
  await send('Fetch.enable',{patterns:[{urlPattern:'*/api/frontend-version/*',requestStage:'Request'}]});
  await waitFor(`!!document.querySelector('.update-notice')`);
  const transition=await evaluate(`getComputedStyle(document.querySelector('.update-notice')).borderRadius`);
  assert.equal(transition,'22px');
  await evaluate(`document.querySelector('.update-actions .button').click()`);
  await waitFor(`document.querySelector('.update-copy strong').innerText.includes('ذخیره‌نشده')`);
  const text=await evaluate(`document.querySelector('.update-notice').innerText`);
  await evaluate(`document.querySelector('.update-actions .text-button').click()`);
  await waitFor(`document.querySelector('.update-copy strong').innerText.includes('نسخه تازه')`);
  await evaluate(`document.querySelector('.update-actions .text-button').click()`);
  await waitFor(`!document.querySelector('.update-notice')`);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({homeRendered:true,mobileNotice:true,unsavedConfirmation:true,dismissWorks:true,runtimeErrors:errors,notice:text}));
 } finally { await send('Fetch.disable');ws.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
