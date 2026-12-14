const AddressBook = {
 props: { addresses: { type: Array, default: () => [] }, api: Function },
 emits: ['changed'],
 components:{ListPagination},
 mounted(){this.pager=Vue.markRaw(new SnapshotPager(this.api,'addresses',state=>{this.listState=state;}));this.pager.open();},
 beforeUnmount(){this.pager?.destroy();},
 computed:{visibleAddresses(){return this.listState?.results||this.addresses;},addressCount(){return this.listState?.total??this.addresses.length;}},
 data: () => ({ listState:null,editor: null, saving: false, error: '' }),
 methods: {
  edit(address) { this.error=''; this.editor=address?{...address}:{label:'',recipient_name:'',recipient_phone:'',city:'',postal_code:'',address:'',is_default:!this.addressCount}; },
  async save() {
   if(this.saving)return;
   this.saving=true;this.error='';
   try {
    const {id,label,address,is_default,recipient_name,recipient_phone,city,postal_code}=this.editor;
    const list=await this.api(`/api/account/addresses/${id?id+'/':''}?compact=1`,{method:id?'PATCH':'POST',body:JSON.stringify({label,address,is_default,recipient_name,recipient_phone,city,postal_code})});
    this.$emit('changed',list);await this.pager.refresh();this.editor=null;
   } catch(e) { this.error=e.message; } finally { this.saving=false; }
  },
  async setDefault(address) {
   if(this.saving||address.is_default)return;
   this.saving=true;this.error='';
   try {
    const list=await this.api(`/api/account/addresses/${address.id}/?compact=1`,{method:'PATCH',body:JSON.stringify({is_default:true})});
    this.$emit('changed',list);await this.pager.refresh();
   } catch(e) { this.error=e.message; } finally { this.saving=false; }
  }
 },
 template:`<div class="address-book"><transition name="account-screen" mode="out-in"><div v-if="!editor" key="address-list"><div class="heading address-list-heading"><p class="muted">آدرس‌های ذخیره‌شده شما</p><button class="button" @click="edit()" :disabled="saving">+ افزودن آدرس</button></div><p class="error" role="alert" v-if="error">{{ error }}</p><div class="empty" v-if="!addressCount"><span class="avatar">⌖</span><h3>هنوز آدرسی ثبت نکرده‌اید</h3><p class="muted">اولین آدرس شما، آدرس پیش‌فرض ارسال خواهد بود.</p></div><article class="address-card list-page-motion" :class="{'is-default':item.is_default}" v-for="(item,i) in visibleAddresses" :key="item.id"><div class="heading"><h3>{{ item.label||'آدرس '+(i+1) }}</h3><span class="stock" v-if="item.is_default">آدرس پیش‌فرض</span></div><p class="address-text">{{ item.recipient_name }} {{ item.city }}<br>{{ item.address }}<br>{{ item.postal_code }} {{ item.recipient_phone }}</p><div class="address-card-actions"><button @click="edit(item)" :disabled="saving">ویرایش آدرس</button><button class="text-button" v-if="!item.is_default" @click="setDefault(item)" :disabled="saving">{{ saving?'لطفاً صبر کنید...':'انتخاب به‌عنوان پیش‌فرض' }}</button><small v-else>برای ارسال سفارش‌های بعدی</small></div></article><list-pagination :state="listState" @page="pager.go($event)" @refresh="pager.refresh()"></list-pagination></div><form v-else key="address-editor" class="account-form" @submit.prevent="save"><button type="button" class="text-button address-editor-back" :disabled="saving" @click="editor=null;error=''">→ بازگشت به آدرس‌ها</button><h3>{{ editor.id?'ویرایش آدرس':'افزودن آدرس جدید' }}</h3><p class="error" role="alert" v-if="error">{{ error }}</p><label>عنوان آدرس <small>(اختیاری)</small><input v-model.trim="editor.label" maxlength="80" placeholder="مثلاً خانه یا محل کار" :disabled="saving"></label><div class="account-form-row"><label>نام گیرنده<input v-model.trim="editor.recipient_name" autocomplete="name" maxlength="150" :disabled="saving"></label><label>شماره گیرنده<input v-model.trim="editor.recipient_phone" type="tel" autocomplete="tel" maxlength="30" :disabled="saving"></label></div><div class="account-form-row"><label>شهر<input v-model.trim="editor.city" autocomplete="address-level2" maxlength="100" :disabled="saving"></label><label>کد پستی<input v-model.trim="editor.postal_code" autocomplete="postal-code" maxlength="20" inputmode="numeric" :disabled="saving"></label></div><label>آدرس ارسال<textarea v-model.trim="editor.address" rows="5" autocomplete="street-address" maxlength="2000" placeholder="شهر، خیابان، کوچه، پلاک و واحد" :disabled="saving" required></textarea></label><label class="address-default-choice"><input type="checkbox" v-model="editor.is_default" :disabled="saving||!addressCount||visibleAddresses.some(a=>a.id===editor.id&&a.is_default)"><span>استفاده به‌عنوان آدرس پیش‌فرض</span></label><p class="note">پیش از ثبت هر سفارش می‌توانید آدرس ارسال آن را در سبد تغییر دهید.</p><div class="account-form-actions"><button class="button" :disabled="saving">{{ saving?'در حال ذخیره...':'ذخیره آدرس' }}</button></div></form></transition></div>`
};
