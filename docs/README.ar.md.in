# ArchiveProof

<p align="center"><img src="docs/banner.svg" alt="ArchiveProof banner"></p>

[English](README.md)

**اكتشف المحتويات غير الآمنة في الملف المضغوط قبل فكّه.**

يفحص ArchiveProof v0.1.0 بنية ملف واحد بصيغة ZIP أو TAR أو wheel قبل فكّ الضغط في خطوة منفصلة ضمن التكامل المستمر. يمكنك تشغيله من سطر الأوامر أو طلب تشغيل المهارة صراحةً. يستهدف Python 3.11 ويستخدم مكتبته القياسية فقط.

## تثبيت سريع

```bash
npx skills add QidarSarhan/archiveproof
```

## تجربة ببيانات اصطناعية

شغّل كل أمر على حدة من جذر المستودع. في Windows استبدل `python3 -I` بـ `py -3 -I`.

```sh
python3 -I skills/archiveproof/scripts/archiveproof.py demo
python3 -I skills/archiveproof/scripts/archiveproof.py demo --stage baseline --json
```

تحتوي العيّنتان على النص الخيالي نفسه في `sample.txt`. تسمح أذونات Unix في العيّنة الافتراضية بالكتابة للجميع، لذا يُتوقع أن تظهر المخالفة R004 عند الفهرس 0 وأن ينتهي الأمر بالرمز 4. أذونات العيّنة المرجعية هي 0644، ويُتوقع أن يكتمل فحصها بلا مخالفات برمز خروج 0. في 22 ديسمبر 2026 أعطت التجربتان هاتين النتيجتين على Windows مع Python 3.14، وانتهت كل منهما في أقل من ثانية. [المخرجات المتوقعة](docs/demo/archiveproof-output.txt)

## فحص ملف إصدار

ابنِ تطبيقك أولًا وضع ملفه المضغوط في `release/bundle.zip`. لا تتضمن النسخة الجديدة من المستودع هذا الملف. يمكنك تشغيل أمر `explain` بشكل مستقل.

```sh
python3 -I skills/archiveproof/scripts/archiveproof.py scan --root release --json -- bundle.zip
python3 -I skills/archiveproof/scripts/archiveproof.py explain R004
```

اختر مجلدًا محليًا تتحكم فيه ولا تسمح لجهات غير موثوقة بالكتابة فيه أثناء الفحص. يعني رمز الخروج 0 اكتمال الفحص بلا مخالفات غير مستثناة وفق السياسة المحددة. تدل الرموز 1–7 على منع المتابعة بموجب السياسة، والرموز 253 و254 و255 على خطأ في المدخلات أو الاستخدام أو خطأ داخلي على الترتيب. لا يفكّ الفاحص ضغط الملفات. [أمثلة GitHub Actions وGitLab CI](docs/ci.md)

في بيئة الوكيل، اطلب صراحةً من `$archiveproof` تشغيل التجربة أو فحص ملف الإصدار المحدد أو شرح القاعدة R004.

لم يُتحقق بعد من تشغيل Python وسلوك المحلّل والتوافق مع المنصات والوكلاء وملاءمة الحدود الافتراضية. [المستودع](https://github.com/QidarSarhan/archiveproof) مرخّص بموجب Apache-2.0. لم يُتحقق من توافر الاسم كعلامة تجارية.

[دليل سطر الأوامر](skills/archiveproof/references/input-format.md) · [القواعد](skills/archiveproof/references/rules.md) · [الحدود](skills/archiveproof/references/limits.md) · [مخطط التقرير](skills/archiveproof/docs/schema.json)
