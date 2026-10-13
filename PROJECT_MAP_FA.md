# نقشهٔ پروژه — از اینجا شروع کنید

تاریخ بررسی: ۲۰۲۶/۱۰/۱۳. این نقشه از تنظیمات و اسکریپت‌های فعلی استخراج شده است. برای اجرای دارای `--config` سفارشی، مدل را باید از همان فایل تنظیمات دنبال کرد.

## سه مقصد اصلی

| کاری که می‌خواهید انجام دهید | نقطهٔ شروع |
|---|---|
| اجرای سیستم روی برد | [راهنمای دیپلوی](docs/guides/board_deployment_safe.txt) و [اسکریپت اجرا](tools/deploy_board.ps1) |
| دیدن مدار در Vivado | [پروژهٔ اصلی zqnn_pl.xpr](artifacts/fpga/generated/system_p8_idx32/vivado_project/zqnn_pl.xpr) |
| فهمیدن مدل فعال | [تنظیمات Host](code/01_host/config/project_config.json) ← [مانیفست مدل](code/04_system/config/model_manifest.json) |

## باز کردن پروژه در Vivado

راه مستقیم: در پوشهٔ `D:\Zynq_QNN_Build_4Stage` روی [OPEN_VIVADO.cmd](OPEN_VIVADO.cmd) دوبارکلیک کنید؛ پروژه و Block Design خودکار باز می‌شوند.


۱. Vivado 2023.2 را باز کنید و **Open Project** را بزنید.

۲. این فایل را انتخاب کنید:

```text
D:\Zynq_QNN_Build_4Stage\artifacts\fpga\generated\system_p8_idx32\vivado_project\zqnn_pl.xpr
```

۳. در بخش **IP Integrator → Open Block Design**، طرح `zqnn_system` را باز کنید. فایل اصلی آن [zqnn_system.bd](artifacts/fpga/generated/system_p8_idx32/vivado_project/zqnn_pl.srcs/sources_1/bd/zqnn_system/zqnn_system.bd) است.

۴. مسیر داده را دنبال کنید: پردازندهٔ Zynq/DDR → AXI DMA → `qnn_accel_0` → AXI DMA → DDR. کنترل شتاب‌دهنده و DMA از AXI-Lite انجام می‌شود.

نام `zqnn_pl.xpr` در چند پوشه تکرار شده؛ **پوشهٔ `system_p8_idx32` ملاک مسیر دیپلوی فعلی است**. پروژه‌های `system` و `system_p8` در مسیر پیش‌فرض لانچر نیستند. پروژهٔ `dma_loopback` برای بررسی DMA است و شتاب‌دهندهٔ کامل را نمایندگی نمی‌کند.

باز کردن پروژه برای مشاهده به معنی نیاز به ساخت مجدد نیست؛ لانچر از BIT و ELF موجود استفاده می‌کند.

## چهار بخش سیستم

```text
لپ‌تاپ: دوربین، آماده‌سازی تصویر و نمایش
  code/01_host
       │ TCP / Ethernet : 192.168.1.10:5000
       ▼
ARM Cortex-A9: دریافت، DMA و مدیریت نتیجه
  code/02_arm_ps
       │ DDR / AXI DMA / AXI-Lite
       ▼
FPGA PL: محاسبات شبکهٔ کوانتیزه
  code/03_fpga_pl

ساخت، بارگذاری JTAG و یکپارچه‌سازی این سه بخش
  code/04_system
```

| بخش | فایل‌های مهم | کاربرد |
|---|---|---|
| Host | [host_app.py](code/01_host/app/host_app.py)، [engineering_dashboard.py](code/01_host/app/engineering_dashboard.py)، [vision_pipeline.py](code/01_host/app/vision_pipeline.py) | ارتباط با برد، داشبورد و تصویر |
| مدل | [model_pipeline.py](code/01_host/model/model_pipeline.py)، [eye_mouth_pipeline.py](code/01_host/model/eye_mouth_pipeline.py) | آماده‌سازی و آموزش مدل‌ها |
| ARM | [main.c](code/02_arm_ps/src/main.c)، [network_protocol.c](code/02_arm_ps/src/network_protocol.c)، [accelerator_runtime.c](code/02_arm_ps/src/accelerator_runtime.c) | برنامهٔ پردازنده، شبکه و DMA |
| HLS | [qnn_accel.cpp](code/03_fpga_pl/hls/qnn_accel.cpp)، [qnn_core.cpp](code/03_fpga_pl/hls/qnn_core.cpp) | رابط و محاسبات شتاب‌دهنده |
| Vivado | [build_system.tcl](code/03_fpga_pl/vivado/build_system.tcl)، [common.tcl](code/03_fpga_pl/vivado/common.tcl) | ساخت و اتصال مدار |
| دیپلوی | [launch_live.py](code/04_system/final/launch_live.py)، [run_final_system_jtag.tcl](code/04_system/final/run_final_system_jtag.tcl) | بررسی فایل، بارگذاری برد، شروع Host |

## مجموعه‌ای که لانچر پیش‌فرض مصرف می‌کند

| نوع | فایل |
|---|---|
| سخت‌افزار FPGA | [zqnn_system_wrapper.bit](artifacts/fpga/generated/system_p8_idx32/zqnn_system_wrapper.bit) |
| توصیف سخت‌افزار برای ساخت ARM | [zqnn_system.xsa](artifacts/fpga/generated/system_p8_idx32/zqnn_system.xsa) |
| راه‌اندازی PS و DDR | [ps7_init.tcl](artifacts/fpga/generated/system_p8_idx32/ps7_init.tcl) |
| برنامهٔ ARM | [zqnn_arm_ps.elf](artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf) |
| تنظیمات مدل ارسالی به برد | [config_v1.qcfg](code/04_system/config/config_v1.qcfg) |
| مشخصات مدل | [model_manifest.json](code/04_system/config/model_manifest.json) |
| تنظیمات سیستم | [release_config.json](code/04_system/config/release_config.json) |

این فایل‌ها باید با هم سازگار بمانند. در این معماری مدل با QCFG به شتاب‌دهنده ارسال می‌شود؛ وجود یک مدل جدید در پوشهٔ artifacts به‌تنهایی آن را فعال نمی‌کند.

## مدل‌های مختلف چه معنایی دارند؟

| مدل/مسیر | وضعیت طبق فایل‌های فعلی |
|---|---|
| `test-a` در `code/04_system/config` | مدل پیش‌فرض Host؛ آزمایشی و آموزش‌ندیده، با سه خروجی `alert / low_vigilant / drowsy` |
| `artifacts/model_bundles/eye_mouth_v6_5197710707d3db19` | بستهٔ انتخاب‌شدهٔ مرحلهٔ اول؛ pointer آن `activated=false` و `deployment_ready=false` دارد |
| `artifacts/model_bundles/eye_mouth_v9_calibrated_8bbf714e3275cfa4` | کاندید کالیبره؛ pointer آن `activated=false` و `live_pipeline_ready=false` دارد و کالیبراسیون neutral لازم دارد |
| `artifacts/model_candidates` | آزمایش‌ها و کاندیدهای آموزش؛ مرجع تشخیص مدل فعال نیست |
| `artifacts/models/pretrained_eye_mouth` | مدل‌های دمو روی CPU لپ‌تاپ؛ ورودی [run_pretrained_demo.py](code/01_host/run_pretrained_demo.py) |
| `code/03_fpga_pl/tests/vectors/model_a` و `model_b` | ورودی‌ها و مدل‌های تست شتاب‌دهنده |

مرجع وضعیت کاندیدها: [مرحلهٔ اول](artifacts/deployment/eye_mouth_stage1/candidate_pointer.json) و [کالیبره](artifacts/deployment/eye_mouth_calibrated/candidate_pointer.json). فعال‌سازی مدل از طریق [activate_model_bundle.py](code/04_system/final/activate_model_bundle.py) تنظیمات Host را تغییر می‌دهد؛ پیش از آن باید سازگاری و آمادگی مسیر تصویر/خروجی بررسی شود.

## کدام پوشه‌ها برای کار روزانه‌اند؟

| پوشه | نقش |
|---|---|
| `code` | کد قابل ویرایش و تست‌های هر مرحله |
| `docs/guides` | دستور اجرای کاربر و راهنماهای فنی |
| `design` | معماری، قراردادها و تصمیم‌های مهندسی |
| `artifacts/fpga/generated` | خروجی HLS/Vivado، چند نسل ساخت و آزمایش |
| `artifacts/vitis` | پروژه‌ها، BSP و خروجی کامپایل ARM |
| `artifacts/reports/system` | نتایج بررسی‌ها، تست‌ها و گزارش‌ها |
| `artifacts/logs/live_deployment` | لاگ اجرای لانچر و JTAG |
| `artifacts/runtime` | داده‌های زمان اجرا |
| `artifacts/backups` | نسخه‌های پشتیبان |
| `.Xil`، پوشه‌های `.cache`، `.gen` و `.runs` داخل پروژه‌های Vivado | داده‌های ابزار و فایل‌های تولیدشده؛ نقطهٔ شروع فهم کد نیستند |

## اجرای مجدد و بررسی وضعیت

از ریشهٔ پروژه، فقط بررسی آفلاین فایل‌ها:

```powershell
python code/04_system/final/launch_live.py --camera 0 --allow-untrained --preflight
```

برای اجرای برد، با برق/JTAG/Ethernet متصل، طبق راهنمای دیپلوی در PowerShell ادمین:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\deploy_board.ps1
```

اسکریپت اجرای برد تنظیمات Ethernet را تغییر می‌دهد و سیستم را از طریق JTAG بارگذاری می‌کند. بعد از خاموش‌شدن برد، بارگذاری JTAG باید تکرار شود.

**وضعیت شواهد:** شما گفته‌اید دیپلوی انجام شده است. لاگ موجود `artifacts/logs/live_deployment/jtag.log` هنگام این بررسی با خطای `no targets found` تمام می‌شود؛ بنابراین این فایل شاهد اجرای موفق اخیر نیست. مدل پیش‌فرض از تنظیمات قابل تشخیص است، اما مدل واقعاً بارگذاری‌شده در یک اجرای سفارشی و موفق باید از تنظیمات و لاگ همان اجرا مشخص شود.

## اگر می‌خواهید چیزی را تغییر دهید

- ظاهر داشبورد یا تصویر: `code/01_host/app`.
- آموزش یا انتخاب مدل: `code/01_host/model` و مانیفست/تنظیمات مدل.
- شبکه یا DMA روی پردازنده: `code/02_arm_ps/src`؛ خروجی باید با [build_arm.py](code/04_system/final/build_arm.py) دوباره ساخته شود.
- محاسبات FPGA: `code/03_fpga_pl/hls`؛ زنجیرهٔ ساخت HLS → Vivado → XSA → ARM و بستهٔ دیپلوی باید هماهنگ شود.
- صرفاً اجرای خروجی موجود: راهنمای دیپلوی و لانچر.

برای ادامهٔ مطالعه، [راهنمای کامل](docs/guides/project_master_walkthrough.txt) و [دستورهای ساخت](docs/guides/final_run_instructions.txt) را ببینید.

این نقشه فایل‌های پروژه را جابه‌جا یا حذف نمی‌کند. پس از تغییر مدل فعال یا مسیر لانچر، بخش وضعیت و فایل‌های مصرف‌شده را به‌روز کنید.
