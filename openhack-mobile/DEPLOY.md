# النشر على Cloudflare Pages — دليل خطوة بخطوة

النسخة المنشورة **صفحة ثابتة** لا تحتاج خادمًا: تقرأ ملف `data.json` الموجود في
`openhack-mobile/static/`، ويحدّثه سكربت `sync_data.py` داخل بيئة Arena دورياً
(كل 5 دقائق عند تغيّر البيانات) ويدفعه إلى فرع الجلسة.

---

## الطريقة الأولى (موصى بها): ربط المستودع — تحديث تلقائي

1. أنشئ حساباً على [dash.cloudflare.com](https://dash.cloudflare.com) (مجاني)
2. من القائمة: **Workers & Pages** → **Create** → **Pages** → **Connect to Git**
3. اختر مستودع **`khalidjakani/jakani`** (سيطلب إذن الوصول لحسابك على GitHub)
4. في إعدادات البناء (Build settings):
   | الحقل | القيمة |
   |---|---|
   | Production branch | `arena/7adad9bb-jakani` |
   | Build command | *(اتركه فارغاً)* |
   | Build output directory | `openhack-mobile/static` |
5. اضغط **Save and Deploy**
6. بعد دقيقة ستحصل على رابط دائم مثل:
   `https://xxxxx.pages.dev`

> كل دفع جديد للبيانات من Arena يعيد النشر تلقائياً (تحديث تلقائي).

## الطريقة الثانية: رفع يدوي (بدون ربط GitHub)

1. من GitHub: المستودع → الفرع `arena/7adad9bb-jakani` → **Code** → **Download ZIP**
2. فك الضغط، وداخل المجلد افتح `openhack-mobile/static`
3. من Cloudflare: **Workers & Pages** → **Create** → **Pages** → **Upload assets**
   → اسحب مجلد `static` كاملاً → **Deploy site**
4. للتحديث لاحقاً: أعد رفع المجلد بعد تنزيله مجدداً

---

## بعد النشر: التثبيت على الهاتف

1. افتح الرابط `….pages.dev` في متصفح هاتفك
2. قائمة المتصفح ← **«إضافة إلى الشاشة الرئيسية»** / **Install app**
3. يظهر OpenHack كتطبيق مستقل بأيقونته

## ملاحظات

- **البيانات**: تجريبية حتى تُضاف مفتاح API لـ OpenHack داخل Arena؛ بعدها تصبح
  حقيقية وتحدث تلقائياً عبر `sync_data.py`.
- **التعديلات** (فتح/حل/تجاهل نتيجة) تعمل من داخل Arena فقط؛ النسخة المنشورة
  للعرض.
- الملفات: `static/` = الواجهة كاملة، `data.json` = البيانات، `sync_data.py` =
  المزامن.
