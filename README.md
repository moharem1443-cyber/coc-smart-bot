# Smart Clicker – نقر تلقائي ذكي لـ Clash of Clans

يشتغل على **المحاكي (BlueStacks / LDPlayer / Nox) أو جوال أندرويد** عبر ADB.
Gemini يقرأ الشاشة (يحدد الأزرار والغنائم ونقاط النزول)، فلا يحتاج إحداثيات ثابتة.

## المميزات
- نقر تلقائي عادي مع عشوائية في الوقت والمكان.
- بوت ذكي: بحث عن مباراة ← قراءة الغنائم ← تخطي إذا أقل من حدّك ← نزول القوات ← إنهاء ← اختيار مكافأة **عشوائية** ← العودة.
- حد أدنى للذهب/الإكسير/الإكسير الأسود (مثلاً 1,000,000 ذهب).
- عدة مفاتيح Gemini تتبدل تلقائياً عند الوصول للحد.

## التثبيت
1. ثبّت Python 3.10+ و [platform-tools (adb)](https://developer.android.com/tools/releases/platform-tools).
2. فعّل ADB: في BlueStacks ← الإعدادات ← متقدم ← Android Debug Bridge. (للجوال: خيارات المطور ← USB debugging).
3. مفتاح Gemini مجاني: https://aistudio.google.com/apikey (أنشئ أكثر من مفتاح بحسابات مختلفة).
4. ```
   pip install -r requirements.txt
   adb connect 127.0.0.1:5555   # للمحاكي (المنفذ يختلف حسب المحاكي)
   python main.py
   ```
5. اضغط «تحديث الأجهزة»، الصق المفاتيح، اضبط الحد الأدنى، ثم «تشغيل».

## الرفع على GitHub
```
git init
git add .
git commit -m "Smart Clicker"
git branch -M main
git remote add origin https://github.com/USERNAME/coc-smart-bot.git
git push -u origin main
```
- `config.json` (فيه مفاتيحك) موجود في `.gitignore`، **لا ترفعه أبداً**.
- لبناء ملف exe: تبويب Actions ← Build Windows exe ← Run workflow.

## تنبيه
Supercell تمنع البرامج الآلية في شروط الخدمة، وقد يؤدي استخدامها إلى **حظر الحساب**. جرّب على حساب ثانوي.
البرنامج يعتمد على رؤية Gemini فقد يخطئ أحياناً؛ فعّل «حفظ لقطات التشخيص» لمعرفة السبب.
