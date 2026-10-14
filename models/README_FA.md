# مدل‌ها

| مسیر | محتوا |
|---|---|
| `training/model` | آموزش، ارزیابی، آماده‌سازی داده و خروجی کوانتیزه |
| `training/golden` | مرجع محاسبات INT8 برای بررسی خروجی مدل |
| `bundles` | بسته‌های مدل با مانیفست و هش؛ نسخه‌های v6 و v9 اینجا هستند |
| `candidates` | آزمایش‌های آموزش و کاندیدهای انتخاب |
| `pretrained` | مدل‌های آمادهٔ دمو روی CPU لپ‌تاپ |
| `reference` | منابع، مدل‌ها و کدهای واردشده برای بررسی |

مدل فعال را [تنظیمات Host](../code/01_host/config/project_config.json) تعیین می‌کند.
پیش‌فرض `test-a` و فایل‌های قراردادی آن در `code/04_system/config` است؛ وجود مدل جدید در bundles آن را فعال نمی‌کند.
مدل‌های آمادهٔ CPU مستقیماً جایگزین QCFG شتاب‌دهنده نیستند.

برای دیدن دستورهای آموزش، از ریشهٔ پروژه اجرا کن:

```powershell
python models/training/model/model_pipeline.py --help
python models/training/model/eye_mouth_pipeline.py --help
```
