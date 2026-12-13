# دليل تثبيت وتشغيل نظام SMART GESTION (الإصدار النهائي v1.0.0)

## 1. نظرة عامة على البنية المعمارية
يعمل نظام **SMART GESTION** ببنية **خادم مركزي + حواسيب عميلة (Client / Server)**:
- **الحاسوب الرئيسي في المكتب (Central Server):** يُفضّل أن يعمل بنظام **Windows 10 أو Windows 11 Pro (64-bit)**، ويستضيف قاعدة البيانات المركزية **PostgreSQL 16** وخادم التطبيق **FastAPI (HTTPS :8443)** والنسخ الاحتياطي التلقائي المشفر.
- **الحواسيب الفرعية / نقاط البيع (Client PCs):** تعمل على أي نظام **Windows 7 / 8 / 8.1 / 10 / 11** سواءً **32-bit (x86)** أو **64-bit (x64)** عبر الملف التنفيذي المباشر `SmartGestion-Client-x86.exe` أو `SmartGestion-Client-x64.exe` **دون الحاجة لتثبيت Python أو PostgreSQL أو أي بيئة تطوير**.

> **ملاحظة تقنية هامة حول Windows 7 و Windows 8 / 8.1:**
> - **كحاسوب عميل (Client):** مدعوم بالكامل عبر `SmartGestion-Client-x86.exe` و `SmartGestion-Client-x64.exe`. يتطلب فقط وجود متصفح **Google Chrome 109** أو **Microsoft Edge 109** (آخر إصدار رسمي يدعم Windows 7/8.1) لفتح نافذة التطبيق المستقلة (`--app`) ودعم العمل بدون أنترنت (IndexedDB).
> - **كخادم مركزي (Central Server):** لا يُنصح باستضافة الخادم المركزي على Windows 7/8 لأن Python 3.9+ و PostgreSQL 16 أوقفا رسمياً دعم Windows 7/8. يجب وضع الخادم المركزي على حاسوب Windows 10 أو Windows 11.

---

## 2. تثبيت الخادم المركزي (الحاسوب الرئيسي — Windows 10 / 11)

### الخطوة 1: تثبيت المتطلبات الأساسية
1. ثبّت **PostgreSQL 16** (تأكد من إضافة مسار `C:\Program Files\PostgreSQL\16\bin` إلى متغير النظام `PATH` لكي يعمل `pg_dump` و `psql` في النسخ الاحتياطي والاستعادة).
2. ثبّت **Python 3.12** (مع تفعيل خيار `Add Python to PATH`).

### الخطوة 2: فك ضغط حزمة الخادم المركزي وإعداد قاعدة البيانات
1. فك ضغط حزمة **`SmartGestion-v1.0.0-Central-Server.tar.gz`** في المجلد `C:\SmartGestion`.
2. افتح `psql` أو `pgAdmin` وأنشئ قاعدة البيانات:
   ```sql
   CREATE USER smart_gestion WITH PASSWORD 'اختر_كلمة_مرور_قوية_هنا';
   CREATE DATABASE smart_gestion OWNER smart_gestion;
   ```
3. انسخ الملف `.env.example` إلى `.env` داخل `C:\SmartGestion\` وعدّل القيم التالية:
   ```env
   DATABASE_URL=postgresql+psycopg://smart_gestion:اختر_كلمة_مرور_قوية_هنا@127.0.0.1:5432/smart_gestion
   SECRET_KEY=ضع_مفتاحاً_عشوائياً_طويلاً_لا_يقل_عن_32_حرفاً
   ```
   *(ملاحظة أمنية: يبقى PostgreSQL مقيداً على `127.0.0.1` داخل الحاسوب الرئيسي ولا يُكشف أبداً للشبكة الخارجية).*

### الخطوة 3: تهيئة البيئة وتطبيق ترحيل الجداول (Migrations)
افتح موجه الأوامر (`cmd`) داخل `C:\SmartGestion\backend` ونفّذ لمرة واحدة:
```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\alembic upgrade head
```
*(أو يمكنك تشغيل `deploy\windows\build-backend-exe.bat` لتوليد حزمة تنفيذية مستقلة عبر PyInstaller).*

### الخطوة 4: تفعيل شهادة HTTPS وجدار الحماية والتشغيل التلقائي
افتح **PowerShell كمسؤول (Run as Administrator)** داخل `C:\SmartGestion\deploy\windows`:
1. **تثبيت عنوان IP محلي ثابت** للحاسوب الرئيسي (مثلاً `192.168.1.100`).
2. **توليد شهادة الأمان المحلية (HTTPS :8443):**
   ```powershell
   .\generate-lan-cert.ps1 -LanIp 192.168.1.100
   ```
3. **فتح منفذ الشبكة المحلية الخاصة فقط في جدار حماية ويندوز:**
   ```powershell
   .\configure-lan-firewall.ps1
   ```
4. **تفعيل التشغيل التلقائي والاستعادة الذاتية عند انقطاع الكهرباء أو إعادة تشغيل ويندوز:**
   ```powershell
   .\install-server-service.ps1
   ```

### الخطوة 5: تشغيل النظام على الحاسوب الرئيسي
اضغط مرتين على **`SmartGestion.exe`** في `C:\SmartGestion\` (أو `deploy\windows\start-prod-https.bat`). سيعمل الخادم في الخلفية تلقائياً وتفتح نافذة البرنامج مباشرة.
- **تغيير كلمات المرور الافتراضية فوراً بعد أول تسجيل دخول** من قائمة **المستخدمون والأدوار**.

---

## 3. تثبيت الحواسيب الفرعية (Client PCs — Windows 7 / 8 / 8.1 / 10 / 11)

1. انسخ حزمة العميل المناسبة إلى الحاسوب الفرعي:
   - **`SmartGestion-Client-x86.exe`** (يعمل على جميع أنظمة 32-bit و 64-bit).
   - **`SmartGestion-Client-x64.exe`** (مخصص لأنظمة 64-bit).
2. افتح الملف **`smart-gestion-client.ini`** الموجود بجانب الملف التنفيذي بواسطة المفكرة (Notepad) وضع عنوان الحاسوب الرئيسي:
   - **داخل المكتب (كابل Ethernet أو شبكة Wi-Fi محلية بدون أنترنت):**
     ```ini
     [network]
     server_url=https://192.168.1.100:8443
     ```
   - **خارج المكتب عبر الإنترنت (شبكة Tailscale VPN المشفرة):**
     ```ini
     [network]
     server_url=https://100.x.y.z:8443
     ```
3. ثبّت شهادة الجذر `smart-gestion-root-ca.cer` (المنسوخة من الحاسوب الرئيسي) ضمن **Trusted Root Certification Authorities** لتفادي تحذير المتصفح وتفعيل العمل بدون أنترنت.
4. اضغط مرتين على **`SmartGestion-Client-x86.exe`** أو **`SmartGestion-Client-x64.exe`** لفتح البرنامج والعمل مباشرة على نفس قاعدة البيانات المركزية.

---

## 4. العمل بدون أنترنت والمزامنة التلقائية
- عند انقطاع الشبكة أو الإنترنت، يستمر البرنامج في العمل محلياً ويحفظ المبيعات ودفعات الزبائن والمصاريف في قاعدة المتصفح المحلية الدائمة (`IndexedDB`).
- بمجرد عودة الاتصال بالخادم المركزي، تتم المزامنة تلقائياً (أو يدوياً من **الإعدادات ← المزامنة بدون أنترنت وحل التعارضات**) مع منع تكرار الفواتير نهائياً عبر مفاتيح `idempotency_key`.
