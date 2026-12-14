const AppUpdates = {
 props: ['busy'],
 data: () => ({ running: '', available: '', dismissed: '', confirming: false, dirty: false, waiting: false, interval: 60000 }),
 computed: { visible() { return !!this.available && this.available !== this.dismissed; } },
 mounted() {
  const config = JSON.parse(document.getElementById('frontend-release')?.textContent || '{}');
  this.running = config.version || '';
  this.interval = config.interval || 60000;
  this.wake = () => { if(document.visibilityState === 'visible') this.check(); };
  this.markDirty = event => { if(event.target.closest?.('form')) this.dirty = true; };
  document.addEventListener('visibilitychange', this.wake);
  document.addEventListener('input', this.markDirty);
  document.addEventListener('change', this.markDirty);
  window.addEventListener('focus', this.wake);
  window.addEventListener('online', this.wake);
  window.addEventListener('pageshow', this.wake);
  this.schedule();
 },
 beforeUnmount() {
  this.stopped = true;clearTimeout(this.timer);this.controller?.abort();
  document.removeEventListener('visibilitychange', this.wake);
  document.removeEventListener('input', this.markDirty);
  document.removeEventListener('change', this.markDirty);
  window.removeEventListener('focus', this.wake);
  window.removeEventListener('online', this.wake);
  window.removeEventListener('pageshow', this.wake);
 },
 methods: {
  schedule() { clearTimeout(this.timer);if(!this.stopped) this.timer = setTimeout(() => this.check(), this.interval); },
  async check() {
   if(this.checking || this.stopped) return;
   if(!this.running || document.visibilityState === 'hidden') { this.schedule();return; }
   clearTimeout(this.timer);this.checking=true;this.controller=new AbortController();
   const timeout=setTimeout(()=>this.controller.abort(),8000);
   try {
    const response=await fetch('/api/frontend-version/',{cache:'no-cache',credentials:'same-origin',signal:this.controller.signal});
    if(response.ok) {
     const release=await response.json();
     if(typeof release.version === 'string') {
      this.available=release.version!==this.running?release.version:'';
      if(!this.available)this.confirming=false;
     }
    }
   } catch { /* Offline clients keep working and retry on the next check. */ }
   finally { clearTimeout(timeout);this.checking=false;this.schedule(); }
  },
  reload(confirmed=false) {
   if(this.busy || document.querySelector('form .button:disabled')) { this.waiting=true;return; }
   this.waiting=false;
   if(this.dirty && !confirmed) { this.confirming=true;return; }
   window.location.reload();
  },
  dismiss() { this.dismissed=this.available;this.confirming=false;this.waiting=false; }
 },
 template:`<transition name="update-pop"><aside class="update-notice" v-if="visible" role="status" aria-live="polite" aria-label="به‌روزرسانی فروشگاه"><span class="update-icon" aria-hidden="true">↻</span><div class="update-copy"><strong>{{ confirming?'اطلاعات ذخیره‌نشده دارید':'نسخه تازه فروشگاه آماده است' }}</strong><p>{{ waiting?'لطفاً تا پایان ذخیره یا ثبت سفارش صبر کنید.':confirming?'با بارگذاری دوباره، تغییرات ذخیره‌نشده فرم‌ها از بین می‌روند.':'برای دیدن آخرین تغییرات، فروشگاه را به‌روزرسانی کنید.' }}</p><div class="update-actions"><button class="button" :disabled="busy" @click="reload(confirming)">{{ confirming?'بارگذاری دوباره':'به‌روزرسانی' }}</button><button class="text-button" @click="confirming?confirming=false:dismiss()">{{ confirming?'برگشت':'بعداً' }}</button></div></div></aside></transition>`
};
