const ProductGallery = {
 props:['product'],data:()=>({selected:0,failed:false,startX:null}),
 computed:{photos(){const photos=[...(this.product.images||[])].sort((a,b)=>Number(b.is_cover)-Number(a.is_cover)||a.position-b.position);return photos.length?photos:(this.product.image_url?[{image_url:this.product.image_url,alt_text:this.product.name}]:[]);},current(){return this.photos[this.selected];}},
 watch:{selected(){this.failed=false;},'product.id'(){this.selected=0;this.failed=false;}},
 methods:{move(n){if(this.photos.length)this.selected=(this.selected+n+this.photos.length)%this.photos.length;},swipe(e){if(this.startX!==null&&Math.abs(e.clientX-this.startX)>45)this.move(e.clientX>this.startX?1:-1);this.startX=null;}},
 template:`<div class="product-gallery"><div class="gallery-stage" @pointerdown="startX=$event.clientX" @pointerup="swipe" @pointercancel="startX=null"><transition name="gallery-pop" mode="out-in"><img v-if="current&&!failed" :key="current.image_url" :src="current.image_url" :alt="current.alt_text||product.name" @error="failed=true"><span v-else key="placeholder" class="gallery-placeholder" aria-hidden="true">◈</span></transition></div><div class="gallery-thumbnails" v-if="photos.length>1" aria-label="تصاویر محصول"><button v-for="(photo,i) in photos" :key="photo.id||i" :class="{selected:i===selected}" @click="selected=i" :aria-label="'تصویر '+(i+1)" :aria-pressed="i===selected"><img :src="photo.image_url" :alt="photo.alt_text||product.name" loading="lazy"></button></div></div>`
};
const OrderTimeline = {
 props:['events'],
 methods:{label(s){return {pending:'ثبت سفارش',confirmed:'تأیید سفارش',processing:'آماده‌سازی',shipped:'ارسال سفارش',delivered:'تحویل سفارش',cancelled:'لغو سفارش'}[s]||s;}},
 template:`<details class="order-timeline" v-if="events?.length"><summary>روند سفارش</summary><ol><li v-for="(event,i) in events" :key="event.id" :style="{'--event-delay':Math.min(i,6)*40+'ms'}"><strong>{{ label(event.new_status) }}</strong><small>{{ new Date(event.created_at).toLocaleString('fa-IR') }}</small></li></ol></details>`
};
