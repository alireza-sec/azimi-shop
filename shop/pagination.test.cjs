const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const context={setTimeout,clearTimeout,AbortController};
vm.runInNewContext(fs.readFileSync(__dirname+'/static/shop/pagination.js','utf8'),context);
const Pager=vm.runInNewContext('SnapshotPager',context);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const response=(page=1,snapshot='original')=>({snapshot,page,total:120,total_pages:10,page_size:12,results:[{id:page,snapshot}]});

test('prefetches only neighbors and evicts page one when advancing beyond its window',async()=>{
 const calls=[];const pager=new Pager(async url=>{calls.push(url);return response(Number(new URL(url,'https://shop.test').searchParams.get('page')||1));},'products');
 try{
  await pager.open();await settle();assert.deepEqual([...pager.cache.keys()].sort(),[1,2]);assert.equal(calls.length,2);
  await pager.go(2);await settle();assert.deepEqual([...pager.cache.keys()].sort(),[1,2,3]);
  await pager.go(3);await settle();assert.deepEqual([...pager.cache.keys()].sort(),[2,3,4]);
  await pager.go(4);await settle();assert.deepEqual([...pager.cache.keys()].sort(),[3,4,5]);assert.equal(pager.state.results[0].id,4);
  await pager.go(10);await settle();assert.deepEqual([...pager.cache.keys()].sort((a,b)=>a-b),[9,10]);
 }finally{pager.destroy();}
});

test('rapid page jumps abort distant prefetches and late responses cannot repopulate evicted pages',async()=>{
 let release,signal;
 const pager=new Pager(async(url,options)=>{
  const page=Number(new URL(url,'https://shop.test').searchParams.get('page')||1);
  if(page===2){signal=options.signal;return new Promise(resolve=>release=()=>resolve(response(2)));}
  return response(page);
 },'products');
 try{await pager.open();await pager.go(5);assert.equal(signal.aborted,true);release();await settle();assert.equal(pager.state.page,5);assert.deepEqual([...pager.cache.keys()].sort(),[4,5,6]);assert(!pager.cache.has(2));}
 finally{pager.destroy();}
});

test('change detection never alters rows; accepting refresh replaces the snapshot atomically',async()=>{
 let version='original',changed=false;
 const pager=new Pager(async url=>url.includes('check=1')?{changed}:response(1,version),'orders');
 try{
  await pager.open();const original=pager.state.results;changed=true;await pager.check();assert.equal(pager.state.changed,true);assert.equal(pager.state.results,original);
  version='fresh';await pager.refresh();assert.equal(pager.state.snapshot,'fresh');assert.equal(pager.state.changed,false);assert.equal(pager.state.page,1);
 }finally{pager.destroy();}
});

test('offline refresh preserves the snapshot and explicit expiry requests user action',async()=>{
 let fail=false;
 const pager=new Pager(async url=>{if(fail){const error=Error('expired');error.expired=true;throw error;}return response();},'orders');
 try{await pager.open();const original=pager.state.results;fail=true;await pager.refresh();assert.equal(pager.state.results,original);assert.equal(pager.state.snapshot,'original');assert.equal(pager.state.changed,true);assert.equal(pager.state.expired,true);assert.equal(pager.state.loading,false);}
 finally{pager.destroy();}
});

test('server-filtered results bypass client filtering of an incomplete page',async()=>{
 const pager=new Pager(async()=>response(),'products');
 try{await pager.open({search:'rice',category:'food',sort:'asc'});await pager.go(2);await settle();await pager.open({search:'soap'});await settle();assert.equal(pager.state.page,1);assert(pager.cache.size<=3);assert.equal(pager.filters.search,'soap');}
 finally{pager.destroy();}
});

test('an offline refresh keeps an existing update notice available for retry',async()=>{
 let fail=false;
 const pager=new Pager(async url=>{if(fail)throw Error('offline');return url.includes('check=1')?{changed:true}:response();},'products');
 try{await pager.open();await pager.check();fail=true;await pager.refresh();assert.equal(pager.state.changed,true);assert.equal(pager.state.snapshot,'original');assert.equal(pager.state.error,'offline');}
 finally{pager.destroy();}
});
