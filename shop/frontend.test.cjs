// Run with: node --test shop/frontend.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
let app;
const context={Vue:{markRaw:v=>v,createApp(options){app=options;return {mount(){}};}},URLSearchParams,URL};
context.AbortController=AbortController;
context.setTimeout=()=>1;
context.clearTimeout=()=>{};
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/pagination.js`,'utf8'),context);
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/addresses.js`,'utf8'),context);
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/commerce.js`,'utf8'),context);
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/account.js`,'utf8'),context);
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/updates.js`,'utf8'),context);
vm.runInNewContext(fs.readFileSync(`${__dirname}/static/shop/app.js`,'utf8'),context);
function store(){const state=app.data();for(const [name,fn] of Object.entries(app.methods))state[name]=fn.bind(state);Object.defineProperty(state,'previewCategories',{get:()=>app.computed.previewCategories.call(state)});return state;}
const sample=[
 {id:1,slug:'rice',name:'برنج ایرانی',description:'یک کیلو',category:1,category_name:'مواد غذایی',price:'200',compare_at_price:'250'},
 {id:2,slug:'tea',name:'چای',description:'ایرانی',category:1,category_name:'مواد غذایی',price:'100'},
 {id:3,slug:'soap',name:'صابون',description:'خانواده',category:2,category_name:'بهداشت',price:'50'}
];
test('search normalizes Persian letters, combines words and respects category and sorting',()=>{
 const state=store();state.products=sample;state.categories=[{id:1,slug:'food'},{id:2,slug:'care'}];
 state.query='ايراني';assert.equal(app.computed.filtered.call(state).length,2);
 state.query='ایرانی برنج';assert.equal(app.computed.filtered.call(state)[0].id,1);
 state.query='';state.category='food';state.sort='asc';assert.deepEqual(Array.from(app.computed.filtered.call(state),p=>p.id),[2,1]);
 state.category='care';assert.equal(app.computed.filtered.call(state)[0].id,3);
});
test('detail and related products use stable product slugs and exclude the current product',()=>{
 const state=store();state.products=sample;state.slug='rice';state.product=app.computed.product.call(state);
 assert.equal(state.product.id,1);assert.deepEqual(Array.from(app.computed.related.call(state),p=>p.id),[2]);
 assert.equal(state.link({slug:'برنج'}),'/product/'+encodeURIComponent('برنج'));
});
test('carousel wraps in both directions and cart counts quantities',()=>{
 const state=store();state.featured=sample;state.move(-1);assert.equal(state.slide,2);state.move(1);assert.equal(state.slide,0);
 state.cart.items=[{quantity:2},{quantity:3}];assert.equal(app.computed.cartCount.call(state),5);
});
test('adding before login preserves product and quantity for continuation',async()=>{
 const state=store();await state.add(sample[0],2);assert.equal(state.modal,'auth');assert.equal(state.pendingAdd.quantity,2);assert.equal(state.pendingAdd.product.id,1);
});

test('account deep links select sections and invalid sections fall back to overview',()=>{
 context.window={scrollTo(){}};
 context.location={pathname:'/account/address',search:''};
 const state=store();state.route();assert.equal(state.page,'account');assert.equal(state.accountSection,'address');
 context.location.pathname='/account/info';state.route();assert.equal(state.accountSection,'info');
 context.location.pathname='/account/unknown';state.route();assert.equal(state.accountSection,'overview');
});

test('saved profile persists through API and prefills checkout',async()=>{
 const state=store();state.show=()=>{};
 state.api=async(url,options)=>{assert.equal(url,'/api/account/profile/?compact=1');assert.equal(options.method,'PATCH');return {first_name:'Ali',phone:'09120000000',address:'Tehran'};};
 await state.saveProfile({address:'Tehran'});assert.equal(state.profile.address,'Tehran');assert.equal(state.checkout.shipping_address,'Tehran');assert.equal(state.checkout.phone,'09120000000');assert.equal(state.profileSaving,false);
});

test('switching the default address reloads only the default address for checkout',async()=>{
 const state=store();state.show=()=>{};state.profile.first_name='Ali';
 const addresses=[{id:1,address:'Home',is_default:false},{id:2,address:'Work',is_default:true}];
 state.api=async()=>({first_name:'Ali',default_address:addresses[1],addresses:[addresses[1]]});await state.applyAddresses(addresses);assert.equal(state.checkout.shipping_address,'Work');assert.equal(state.profile.addresses.length,1);assert.equal(state.profile.first_name,'Ali');
});

test('history navigation retains filters and product return links without a hash',()=>{
 context.window={scrollTo(){}};
 context.location=new URL('https://shop.test/search?q=rice&category=food&sort=asc');
 const visits=[];
 context.history={pushState(_state,_title,path){visits.push(path);context.location=new URL(path,context.location.origin);},replaceState(_state,_title,path){context.location=new URL(path,context.location.origin);}};
 const state=store();state.route();assert.equal(state.query,'rice');assert.equal(state.category,'food');assert.equal(state.sort,'asc');
 state.navigate('/product/rice');assert.equal(state.page,'product');assert.equal(state.returnRoute,'/search?q=rice&category=food&sort=asc');
 state.navigate(state.returnRoute);assert.equal(state.page,'search');assert.equal(state.query,'rice');
 state.query='tea';state.filters();assert.equal(context.location.search,'?q=tea&category=food&sort=asc');assert.equal(context.location.hash,'');
 state.navigate('/admin/');assert.equal(state.page,'search');assert.equal(visits.length,2);
});

test('ordinary app clicks are intercepted but modified, external and admin links remain native',()=>{
 const state=store();context.location=new URL('https://shop.test/home');const navigated=[];state.navigate=path=>navigated.push(path);
 const click=(href,extra={})=>{const anchor={href,target:'',hasAttribute(){return false;}};const event={button:0,target:{closest(){return anchor;}},preventDefault(){this.prevented=true;},...extra};state.handleNavigation(event);return event;};
 assert.equal(click('https://shop.test/account/address').prevented,true);
 assert.equal(click('https://shop.test/search',{ctrlKey:true}).prevented,undefined);
 assert.equal(click('https://elsewhere.test/search').prevented,undefined);
 assert.equal(click('https://shop.test/admin/').prevented,undefined);
 assert.deepEqual(navigated,['/account/address']);
});

test('back and forward events update the active screen and listener is removed on unmount',async()=>{
 const state=store();const handlers={};context.location=new URL('https://shop.test/home');
 context.window={scrollTo(){},addEventListener(name,handler){handlers[name]=handler;},removeEventListener(name,handler){if(handlers[name]===handler)delete handlers[name];}};
 context.clearTimeout=()=>{};state.load=async()=>{};state.loadMe=async()=>{};
 await app.mounted.call(state);assert.equal(typeof handlers.popstate,'function');
 context.location=new URL('https://shop.test/account/info');handlers.popstate();assert.equal(state.accountSection,'info');
 context.location=new URL('https://shop.test/categories?category=food');handlers.popstate();assert.equal(state.page,'categories');assert.equal(state.category,'food');
 app.beforeUnmount.call(state);assert.equal(handlers.popstate,undefined);
});

test('mobile nav taps without a mouse button stay inside the app and animate',()=>{
 const state=store();context.location=new URL('https://shop.test/home');context.window={matchMedia:()=>({matches:false})};
 const paths=[];state.navigate=path=>paths.push(path);const animations=[];
 const tab={href:'https://shop.test/search',target:'',hasAttribute:()=>false,getAnimations:()=>[],animate:(frames,options)=>animations.push({frames,options})};
 const event={target:{closest:()=>tab},preventDefault(){this.defaultPrevented=true;}};
 state.handleNavTap(event);assert.equal(event.defaultPrevented,true);assert.deepEqual(paths,['/search']);assert.equal(animations[0].options.id,'nav-tap');
 // The app's bubbling handler must not navigate for a second time.
 state.handleNavigation(event);assert.equal(paths.length,1);
 context.window.matchMedia=()=>({matches:true});const reduced={...event,defaultPrevented:false};state.handleNavTap(reduced);assert.equal(animations.length,1);
});

test('a short cart tap opens immediately and plays feedback after release',()=>{
 const state=store();const animations=[];
 context.window={matchMedia:()=>({matches:false})};
 const event={currentTarget:{getAnimations:()=>[],animate:(frames,options)=>{assert.equal(state.modal,'cart');animations.push(options);}}};
 state.user={username:'Ali'};state.openCart(event);assert.equal(state.modal,'cart');assert.equal(animations[0].id,'cart-tap');
 state.user=null;state.openCart();assert.equal(state.modal,'auth');
 context.window.matchMedia=()=>({matches:true});state.user={username:'Ali'};state.openCart(event);assert.equal(state.modal,'cart');assert.equal(animations.length,1);
});

const updateComponent=vm.runInNewContext('AppUpdates',context);
function updater(){const state=updateComponent.data();for(const [name,fn] of Object.entries(updateComponent.methods))state[name]=fn.bind(state);return state;}
test('update checks detect new releases without reloading and recover from offline errors',async()=>{
 const state=updater();state.running='old';let reloads=0;
 context.document={visibilityState:'visible',querySelector:()=>null};context.window={location:{reload(){reloads++;}}};
 context.fetch=async(url,options)=>{assert.equal(url,'/api/frontend-version/');assert.equal(options.cache,'no-cache');return {ok:true,json:async()=>({version:'new'})};};
 await state.check();assert.equal(state.available,'new');assert.equal(reloads,0);assert.equal(updateComponent.computed.visible.call(state),true);
 state.dismiss();assert.equal(updateComponent.computed.visible.call(state),false);
 context.fetch=async()=>{throw Error('offline');};await state.check();assert.equal(state.checking,false);assert.equal(reloads,0);
});
test('updates preserve edited forms until confirmation and block reload while saving',()=>{
 const state=updater();let reloads=0;context.window={location:{reload(){reloads++;}}};context.document={querySelector:()=>null};
 state.dirty=true;state.reload();assert.equal(state.confirming,true);assert.equal(reloads,0);
 state.busy=true;state.reload(true);assert.equal(reloads,0);assert.equal(state.waiting,true);
 state.busy=false;context.document.querySelector=()=>({disabled:true});state.reload(true);assert.equal(reloads,0);
 context.document.querySelector=()=>null;state.reload(true);assert.equal(reloads,1);
});
test('hidden tabs skip polling requests and update listeners clean up on unmount',async()=>{
 const state=updater();state.running='old';let fetches=0;const handlers={};
 context.fetch=async()=>{fetches++;};context.document={visibilityState:'hidden',getElementById:()=>({textContent:JSON.stringify({version:'old',interval:5000})}),addEventListener:(n,fn)=>handlers[n]=fn,removeEventListener:(n)=>delete handlers[n]};
 context.window={addEventListener:(n,fn)=>handlers[n]=fn,removeEventListener:(n)=>delete handlers[n]};
 updateComponent.mounted.call(state);assert.equal(state.interval,5000);assert.equal(typeof handlers.visibilitychange,'function');
 handlers.input({target:{closest:()=>({})}});assert.equal(state.dirty,true);
 await state.check();assert.equal(fetches,0);
 updateComponent.beforeUnmount.call(state);assert.equal(Object.keys(handlers).length,0);assert.equal(state.stopped,true);
});

test('configured banners override automatic product suggestions with clean target URLs',()=>{
 const state=store();state.products=sample;state.banners=[{id:1,title:'New collection',subtitle:'Fresh picks',image_url:'image.jpg',category_slug:'food'}];
 const slides=app.computed.featured.call(state);assert.equal(slides.length,1);assert.equal(slides[0].name,'New collection');assert.equal(state.featuredLink(slides[0]),'/categories?category=food');
 state.banners=[];assert.equal(app.computed.featured.call(state).length,3);
});

test('delivery fees and structured default recipient information prefill checkout',()=>{
 const state=store();state.cart.total='2000';state.deliveryMethods=[{id:3,fee:'500',kind:'delivery'}];state.checkout.delivery_method_id=3;
 state.selectedDelivery=app.computed.selectedDelivery.call(state);assert.equal(app.computed.checkoutTotal.call(state),2500);
 state.profile={first_name:'Ali',phone:'old',addresses:[{id:1,is_default:true,address:'Street',city:'Tehran',recipient_name:'Recipient',recipient_phone:'0912',postal_code:'12345'}]};
 state.prefillAddress();assert.equal(state.checkout.phone,'0912');assert.equal(state.checkout.recipient_name,'Recipient');assert.equal(state.checkout.postal_code,'12345');assert.equal(state.checkout.delivery_method_id,3);
});

test('gallery cover selection and switching retain the fallback for existing products',()=>{
 const gallery=vm.runInNewContext('ProductGallery',context);const state={...gallery.data(),product:{name:'Rice',image_url:'legacy.jpg',images:[{id:1,image_url:'one.jpg',is_cover:false,position:0},{id:2,image_url:'cover.jpg',is_cover:true,position:1}]}};
 state.photos=gallery.computed.photos.call(state);assert.equal(state.photos[0].image_url,'cover.jpg');gallery.methods.move.call(state,1);assert.equal(state.selected,1);gallery.methods.move.call(state,1);assert.equal(state.selected,0);
 state.product.images=[];assert.equal(gallery.computed.photos.call(state)[0].image_url,'legacy.jpg');
});

test('parent category filtering includes descendants without looping over malformed trees',()=>{
 const state=store();state.categories=[{id:1,slug:'food',parent:null},{id:2,slug:'rice',parent:1},{id:3,slug:'small',parent:2}];state.products=[{id:10,category:3,name:'Rice',description:'',category_name:'Rice'}];state.category='food';
 assert.equal(state.categoryIds('food').size,3);assert.equal(app.computed.filtered.call(state).length,1);state.categories[0].parent=3;assert.equal(state.categoryIds('food').size,3);
});

test('search begins idle, ignores whitespace, and clearing removes stale filters',()=>{
 const state=store();assert.equal(app.computed.hasSearchQuery.call(state),false);
 state.query='  \u200c  ';assert.equal(app.computed.hasSearchQuery.call(state),false);
 state.query='برنج';assert.equal(app.computed.hasSearchQuery.call(state),true);
 state.category='food';state.sort='asc';let updates=0;state.filters=()=>updates++;
 state.clearSearch();assert.equal(state.query,'');assert.equal(state.category,'');assert.equal(state.sort,'newest');assert.equal(updates,1);
});

test('category grid placeholders are replaced by real category records',()=>{
 const state=store();const placeholders=app.computed.categoryTiles.call(state);
 assert.equal(placeholders.length,6);assert(placeholders.every(c=>c.placeholder));
 state.category=placeholders[0].slug;assert.equal(app.computed.selectedCategory.call(state).id,placeholders[0].id);assert.equal(state.categoryLink(placeholders[0]),'/categories?category=preview-category-1');
 state.categories=[{id:1,slug:'food',name:'Food'}];state.category='food';
 assert.equal(app.computed.categoryTiles.call(state)[0].id,1);assert.equal(app.computed.selectedCategory.call(state).name,'Food');
});

test('order refresh keeps the popup pending, prevents duplicate requests, and closes after success',async()=>{
 const timer=context.setTimeout;context.setTimeout=(fn,ms)=>{if(ms<1000)queueMicrotask(fn);return 1;};
 try{const state=store();let complete,calls=0;state.api=()=>{calls++;return new Promise(resolve=>complete=resolve);};
 const request=state.refreshOrders();assert.equal(state.ordersLoading,true);assert.equal(state.ordersRefreshing,true);
 await state.refreshOrders();assert.equal(calls,1);complete({snapshot:'orders-test',page:1,total:1,total_pages:1,results:[{id:42}]});await request;
 assert.equal(state.orders[0].id,42);assert.equal(state.ordersRefreshing,false);assert.equal(state.ordersLoading,false);
 }finally{context.setTimeout=timer;}
});

test('order refresh closes on failure and reports a timeout without losing existing orders',async()=>{
 const timer=context.setTimeout;context.setTimeout=(fn,ms)=>{if(ms<1000)queueMicrotask(fn);return 1;};
 try{const state=store();state.orders=[{id:7}];state.show=()=>{};state.api=async()=>{const error=Error('timeout');error.name='AbortError';throw error;};
 await state.refreshOrders();assert.equal(state.ordersRefreshing,false);assert.equal(state.ordersLoading,false);assert.equal(state.orders[0].id,7);assert(state.ordersError.includes('طول کشید'));
 }finally{context.setTimeout=timer;}
});
