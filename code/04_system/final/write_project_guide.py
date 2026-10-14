"""Generate Persian deployment guidance and a path-by-path workspace inventory."""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import ast
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'artifacts/reports/system/deployment_readiness_2026_10_13'
GUIDE = ROOT/'docs/guides/project_deployment_walkthrough_fa.txt'

PURPOSE = {
    'run_gui.py': 'ورودی خط فرمان داشبورد؛ انتخاب LIVE/DEMO، URL دوربین و شروع خودکار.',
    'run_gui.pyw': 'ورودی Windows بدون کنسول؛ همان main در run_gui.py را فراخوانی می‌کند.',
    'engineering_dashboard.py': 'رابط PySide6؛ تنظیم منبع، پیش‌نمایش، ROI، وضعیت اتصال، کلاس‌ها، امتیاز، روند، تاریخچه و فرمان Start/Stop.',
    'host_app.py': 'HostRuntime و DashboardState؛ هماهنگی worker دوربین/ROI، بارگذاری QCFG، session، نتیجه، stale و ثبت SQLite.',
    'host_protocol.py': 'ساخت/خواندن پیام ZQNN با هدر ۶۴ بایت، TCP پایدار، heartbeat، reconnect، credit و تطبیق request/session/frame.',
    'host_storage.py': 'صف و writer جداگانه SQLite؛ نگهداری session/result/event و اعلام خطای نوشتن یا overflow.',
    'vision_pipeline.py': 'خواندن دوربین محلی/شبکه، latest frame، قطع و وصل، تشخیص چهره، crop RGB 64×64 و کنترل کیفیت تصویر.',
    'demo_backend.py': 'backend صریح شبیه‌سازی رابط با logits ثابت؛ روی برد اجرا نمی‌شود و تشخیص آموخته‌شده نیست.',
    'model_bundle.py': 'بازسازی QCFG مورد انتظار از manifest و weights و بررسی برابری کامل؛ جلوگیری از مخلوط شدن نسخه‌های مدل.',
    'golden_int8.py': 'مرجع عددی نرم‌افزار INT8 برای تبدیل ورودی و محاسبات شبکه با قرارداد rounding/quantization شتاب‌دهنده.',
    'model_pipeline.py': 'TinyFatigueCNN، آموزش PyTorch، split مستقل از subject، calibration، export INT8 و گزارش Float/INT8؛ مدل‌های TFLite قبلی را تبدیل نمی‌کند.',
    'collect_dataset.py': 'گرفتن ROI از منبع تصویر با همین پیش‌پردازش و ذخیره PNG/index/metadata برای آموزش بعدی.',
    'prepare_dataset.py': 'تبدیل manifest ویدئوهای دارای label/subject به dataset تصویر و index، با کنترل داده ورودی.',
    'metrics.py': 'محاسبه accuracy، precision/recall/F1 و confusion matrix؛ ذخیره گزارش کیفیت مدل.',
    'requirements.txt': 'وابستگی‌های Python؛ torch برای آموزش/توسعه است، inference فعلی LIVE روی FPGA انجام می‌شود.',
    'project_config.json': 'تنظیم Host، دوربین، IP/port، queue، کیفیت، SQLite و مسیرهای مدل؛ URL دوربین واقعی هنوز وارد نشده است.',
    'main.c': 'ماشین وضعیت ARM؛ دریافت CONFIG/START/ROI/STOP، زمان‌بندی job و مدیریت خطا/بازیابی و تولید نتیجه.',
    'network_protocol.c': 'parser افزایشی TCP و encoding/decoding قرارداد پیام و صف‌های پاسخ/وضعیت.',
    'accelerator_runtime.c': 'درایور REAL یا STUB شتاب‌دهنده؛ AXI DMA، cache، IRQ، loading مدل، watchdog، reset و recovery.',
    'platform.c': 'بستر اجرا؛ در ساخت برد cache/timebase/GIC و lwIP Raw با static IP و callbackهای TCP؛ در ساخت محلی جایگزین میزبان.',
    'temporal.c': 'منطق زمانی فعلی روی ARM از سه احتمال شبکه: EMA سریع/کند، warmup، persistence، hysteresis، confidence و stale؛ معادل FatigueState قدیمی نیست.',
    'board_phy.c': 'تنظیم JL2121 با رجیسترهای استاندارد MDIO، حفظ delayهای strap و deadline پنج ثانیه؛ جلوگیری از مسیر Marvell نامتناسب.',
    'app_config.h': 'ثابت‌های سیستم: پیام، ورودی/خروجی، IP، timeout، صف و پارامترهای temporal.',
    'accelerator_runtime.h': 'API، enumها، نتیجه و وضعیت اجرای job/config/reset شتاب‌دهنده برای ARM.',
    'network_protocol.h': 'نوع پیام‌ها، ساختار هدر، parser و API صف/پیام مشترک ARM.',
    'platform.h': 'رابط زمان، شبکه، logging و سرویس بستر که main از آن استفاده می‌کند.',
    'temporal.h': 'ساختار state/config/result و API تصمیم زمانی ARM.',
    'lscript.ld': 'linker script ARM؛ محل code/data/heap/stack در حافظه DDR، ورودی ELF حدود 0x00100000.',
    'HARDWARE_BINDINGS.txt': 'نام درایورها و شناسه‌های IRQ، اتصال GP0/HP0، cache و PHY واقعی برد.',
    'stage2_server.c': 'سرور شبیه‌سازی C روی کامپیوتر برای interop؛ ELF برد نیست.',
    'qnn_core.cpp': 'محاسبات INT8 هسته ثابت Conv16/Conv32/Conv64/GAP/FC3 و unpack/config validation.',
    'qnn_core.hpp': 'ابعاد، قرارداد عددی و ساختارهای هسته؛ توپولوژی و ظرفیت قابل قبول.',
    'qnn_accel.cpp': 'top HLS با AXI4-Stream و AXI-Lite؛ فرمان load/infer و عبور داده به هسته.',
    'qnn_accel.hpp': 'نوع stream و قرارداد فرمان/وضعیت top شتاب‌دهنده.',
    'qnn_accel_tb.cpp': 'testbench HLS برای config، inference و خطاهای ورودی؛ ابزار توسعه، برنامه برد نیست.',
    'run_hls.tcl': 'ساخت پروژه HLS و export IP برای parallelism انتخاب‌شده؛ استفاده روزمره از BIT موجود نیاز به اجرای آن ندارد.',
    'run_cosim_p8.tcl': 'C/RTL co-simulation پیکربندی P8 برای شواهد تطابق عددی و cycle count.',
    'run_fault_csim_p8.tcl': 'C-simulation خطا در پروژه scratch مستقل؛ IP فریز‌شده را جایگزین نمی‌کند.',
    'common.tcl': 'توابع مشترک Vivado برای PS preset، DMA، clocks/reset، AXI، IRQ و implementation/export.',
    'build_system.tcl': 'ساخت block design PS+DMA+QNN و خروجی BIT/XSA؛ مسیر فعلی system_p8_idx32.',
    'build_dma_loopback.tcl': 'ساخت سخت‌افزار مستقل loopback برای عیب‌یابی DMA؛ کاربرد اصلی inference نیست.',
    'prepare_alinx_ps7_preset.py': 'آماده‌سازی preset PS7 سازگار با ALINX برای ساخت Vivado.',
    'pack_model.py': 'pack manifest و weights سازگار با TinyCNN به QCFG با descriptors/version/CRC؛ TFLite عمومی را نمی‌پذیرد.',
    'generate_test_vectors.py': 'ساخت مدل‌های random با seed مشخص و Golden A/B؛ نمونه عددی و فاقد آموزش تشخیص خستگی.',
    'dma_loopback_baremetal.c': 'برنامه مستقل ARM برای رفت و برگشت DMA بدون QNN؛ به جای ELF اصلی deploy نشود.',
    'rtl_stream_watchdog.sv': 'testbench RTL برای stream قطع/کوتاه، watchdog و reset؛ سخت‌افزار نهایی نیست.',
    'build_arm.py': 'ساخت واقعی Cortex-A9 با BSP تولیدشده از XSA، overlay PHY، GCC و لینک ELF و manifest هش‌ها.',
    'generate_arm_bsp.tcl': 'تولید headless BSP Standalone/lwIP و درایورهای XSA؛ نیازمند Vitis برای بازساخت.',
    'build_arm_vitis_2023_1.tcl': 'wrapper تاریخی؛ در حال حاضر به build_arm.py با ابزار 2023.2 واگذار می‌کند.',
    'patch_board_bsp.py': 'overlay قابل تکرار تشخیص/dispatch PHY JL2121 در BSP تولیدشده؛ SDK نصب‌شده را تغییر نمی‌دهد.',
    'launch_live.py': 'ورودی یک‌فرمانی: بررسی فایل‌های release/ELF/مدل، hw_server و JTAG، انتظار LAN و باز کردن LIVE با دوربین شبکه و autostart.',
    'inspect_legacy_models.py': 'بازکردن read-only فایل‌های TFLite پروژه v1.4 و گزارش shape/dtype/operator/hash؛ نیازمند TensorFlow فقط برای بازرسی.',
    'write_project_guide.py': 'تولید این راهنما و فهرست فایل/پوشه؛ عملیات read-only روی فایل‌های پروژه و نوشتن اسناد خروجی.',
    'run_final_system_jtag.tcl': 'ترتیب reset، program BIT، PS init، download ELF و run Core0؛ فایل‌های اصلی برای همین طراحی.',
    'run_dma_loopback_jtag.tcl': 'برنامه‌ریزی BIT/ELF loopback عیب‌یابی؛ مسیر اصلی اجرای دوربین نیست.',
    'activate_model_bundle.py': 'اعتبارسنجی و انتشار bundle سازگار immutable و تغییر اتمیک pointer Host؛ مدل demo را به عنوان trained نمی‌پذیرد.',
    'prepare_first_board_case.py': 'آماده‌کردن یک ROI واقعی UINT8 و logits Golden برای عیب‌یابی مهندسی؛ مدل نهایی را آموزش نمی‌دهد.',
    'evidence.py': 'اثر انگشت سورس، هش فایل و تطبیق شواهد با همین run؛ مانع قبول گزارش قدیمی به‌جای اجرای جدید.',
    'collect_hardware_evidence.py': 'جمع‌آوری timing/resource موجود Vivado/HLS؛ اندازه‌گیری زنده روی برد انجام نمی‌دهد.',
    'finalize_reports.py': 'تجمیع وضعیت نیازمندی‌ها از شواهد معتبر؛ موارد برد/کیفیت نامعلوم را BLOCKED نگه می‌دارد.',
    'record_power_measurement.py': 'ثبت اندازه‌گیری واقعی توان و تولید گزارش؛ مقدار ساختگی تولید نمی‌کند.',
    'package_offline.py': 'بسته ZIP آفلاین همراه BIT/XSA/ELF و سورس/اسناد/هش؛ PASS نرم‌افزار به معنی پذیرش نهایی خستگی نیست.',
    'run_release.py': 'اجرای یکپارچه بررسی‌های محلی Host/ARM/PL/قرارداد/RTL و ثبت run manifest؛ وظیفه توسعه‌دهنده.',
    'benchmark_board.py': 'ثبت latency/FPS/STOP و scope فیزیکی یا STUB؛ برای سنجش، نه اجرای اصلی روزمره.',
    'check_first_board_case.py': 'ارسال CONFIG و یک ROI و تطبیق logits Golden با نتیجه برد؛ ابزار تشخیص ایراد.',
    'performance_stub.py': 'اندازه‌گیری مسیر مصنوعی روی کامپیوتر؛ شواهد کارایی FPGA فیزیکی نیست.',
    'soak_stub.py': 'اجرای کوتاه پایداری synthetic؛ معادل soak طولانی روی برد نیست.',
    'fault_injection.py': 'بررسی خطا، timeout و reset با شواهد scope مشخص و C-sim در صورت وجود ابزار.',
    'rtl_stream_watchdog.py': 'اجرای testbench RTL و ثبت وضعیت stall/reset؛ نیازمند ابزار شبیه‌سازی.',
    'build_data_provider_dll.bat': 'ابزار مستقل DLL/PYD برای یک پروژه DATA PROVIDER خارجی؛ پیش‌نیاز Host/ARM/FPGA این پروژه نیست.',
    '.gitignore': 'الگوهای حذف خروجی‌ها و cache از کنترل نسخه؛ در runtime خوانده نمی‌شود.',
    'README.md': 'نقطه ورود اسناد و قراردادهای جاری؛ فایل اجرایی نیست.',
}


def classify(path: Path):
    rel = path.relative_to(ROOT).as_posix(); name = path.name; ext = path.suffix.lower()
    if '__pycache__' in path.parts or rel.startswith('artifacts/cache/'):
        return 'cache Python/ابزار؛ قابل بازتولید', 'کامپیوتر', 'deploy نشود', 'سرعت بارگذاری؛ خروجی مستقل ندارد'
    if rel.startswith('artifacts/backups/') or ext == '.zip' and not rel.startswith('artifacts/deployment/'):
        return 'آرشیو/پشتیبان تاریخی؛ بسته جاری نیست', 'آرشیو', 'deploy مستقل نشود', 'بازیابی/مقایسه نسخه قدیمی'
    if rel.startswith(('docs/', 'design/')) or name in {'.gitignore', 'README.md'}:
        return PURPOSE.get(name, 'سند '+name+'؛ موضوع از عنوان/نام و محتوای خود سند مشخص است'), 'خواننده/توسعه‌دهنده', 'deploy اجرایی ندارد', 'راهنما/تصمیم/شواهد؛ گزارش تاریخی را با نسخه جاری تطبیق بده'
    if rel.startswith('tools/'):
        return PURPOSE.get(name, 'ابزار مستقل '+name), 'کامپیوتر توسعه', 'با main pipeline اجرا نمی‌شود', 'خروجی ابزار مستقل'
    if rel.startswith('code/'):
        if name in PURPOSE:
            desc = PURPOSE[name]
        elif name.startswith('test_'):
            desc = 'بررسی توسعه‌دهنده برای '+name+'؛ اسامی caseهای واقعی در فهرست نمادهای همین فایل آمده است'
        elif 'hardware_mock' in path.parts or 'phy_mock' in path.parts:
            desc = 'shim درایور '+name+' برای ساخت محلی بدون برد؛ در build واقعی وارد نشود'
        elif name == 'Makefile': desc = 'قواعد build و اجرای بررسی‌های محلی همین پوشه'
        elif 'vectors' in path.parts:
            desc = 'بردار عددی '+name+' برای مدل seeded A/B؛ ورودی/خروجی مرجع در بررسی محلی'
        elif name == 'weights.bin': desc = 'وزن‌های INT8 و bias INT32 مدل جاری test-a؛ وزن‌های مدل‌های قبلی نیست'
        elif name == 'model_manifest.json': desc = 'تعریف shape/layers/scales/hash و ترتیب کلاس مدل مرتبط با همین پوشه'
        elif name.endswith('.qcfg'): desc = 'بسته load مدل TinyCNN؛ descriptors+weights+version+CRC؛ نسخه test_a/test_b بحسب پوشه'
        elif name == 'release_config.json': desc = 'قرارداد و هدف پذیرش نسخه: ابزار/پروتکل/DMA/مدل/کارایی؛ هدف‌های نوشته‌شده نتیجه اندازه‌گیری نیستند'
        elif name == 'artifact_hashes.json': desc = 'ثبت هش artifactهای قرارداد/مدل برای تطبیق نسخه'
        else: desc = 'فایل سورس/تنظیم '+name+' در '+path.parent.name
        if 'tests' in path.parts or 'tests_or_stubs' in path.parts or 'vectors' in path.parts:
            return desc, 'کامپیوتر توسعه/بررسی', 'در اجرای اصلی deploy نمی‌شود', 'PASS/FAIL یا داده مرجع؛ نتیجه فیزیکی نیست'
        if '02_arm_ps' in path.parts:
            return desc, 'ARM Core0 (پس از build)', 'C/H/LD به ELF لینک می‌شوند؛ TXT سند است', 'مدیریت داده/شبکه/تصمیم و درایور، نه اجرای Python روی ARM'
        if '03_fpga_pl' in path.parts:
            return desc, 'HLS/Vivado روی کامپیوتر توسعه', 'سورس به IP و سپس BIT تبدیل می‌شود؛ فایل C++ مستقیم روی برد کپی نمی‌شود', 'مدار inference ثابت فعلی یا بسته مدل'
        if '01_host' in path.parts:
            return desc, 'کامپیوتر Windows/Python', 'app/config کنار run_gui.py؛ model/tests فقط برای توسعه', 'دوربین/ROI/رابط/ارتباط؛ inference LIVE در PL'
        if ext in {'.qcfg', '.bin', '.json'}:
            return desc, 'Host -> TCP -> ARM -> PL بحسب نوع فایل', 'Host JSON می‌خواند و QCFG را می‌فرستد؛ weights جداگانه به برد کپی نمی‌شود', 'مدل test-a و قرارداد فعلی'
        return desc, 'کامپیوتر توسعه/راه‌اندازی', 'فقط ابزار مربوط را اجرا کن؛ launcher مسیر اصلی است', 'ساخت/بسته/بارگذاری/گزارش طبق شرح'
    if rel.startswith('artifacts/vitis/production_fsbl/'):
        return 'منبع FSBL تولیدشده برای بررسی مسیر SD؛ در مسیر JTAG انتخاب‌شده استفاده نمی‌شود', 'کامپیوتر توسعه', 'deploy نشود؛ BOOT.bin آماده نیست', 'نمونه تولیدی غیرفعال'
    if rel.startswith('models/reference/v1_4/'):
        legacy_roles = {'eye_model.tflite':'وزن/graph اصلی چشم، float32 32×32×1 به پنج کلاس',
                        'mouth_model.tflite':'وزن/graph اصلی دهان، float32 96×96×3 به شش کلاس',
                        'fatigue.py':'منطق کامل مرجع blink/PERCLOS/yawn/calibration و ترکیب سیگنال‌ها',
                        'inference.py':'پیش‌پردازش و interpreter مدل‌های چشم/دهان و تطبیق خروجی کلاس‌ها',
                        'vision.py':'landmark/ROI/pose/EAR/MAR مرجع، نه FaceROI فعلی',
                        'calibration.py':'profile و آستانه‌های کالیبراسیون شخصی مرجع',
                        'core_types.py':'ساختارهای EyePrediction/MouthPrediction/رویداد مرجع',
                        'config.py':'ثابت‌های مرجع؛ تنظیمات PL قدیمی داخل آن معتبر برای طرح جدید نیست',
                        'model_manifest.json':'manifest اصلی و hash مدل‌های قبلی',
                        'eye_thresholds.json':'آستانه‌های چشم مرجع', 'mouth_thresholds.json':'آستانه و گزارش قبلی بدون binding به hash مدل ارزیابی‌شده',
                        'provenance.json':'هش منبع و کپی برای حفظ نسخه بدون تغییر', 'REFERENCE_ONLY.txt':'حدود استفاده از کپی مرجع'}
        return legacy_roles.get(name, 'مرجع ادغام '+name), 'مرجع توسعه؛ در runtime فعال نیست', 'کپی مرجع فقط؛ روی ARM/PL فعلی deploy نشود', 'حفظ دقیق وزن/منطق قبلی برای تطبیق accelerator و port آینده'
    if rel.startswith('artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/'):
        if name == 'zqnn_arm_ps.elf':
            return 'برنامه واقعی ARM Cortex-A9 Standalone با lwIP و DMA/IRQ و PHY JL2121', 'ARM Core0/DDR', 'با XSCT dow از طریق JTAG؛ launcher انجام می‌دهد', 'سرور 192.168.1.10:5000 و ماشین وضعیت READY/RUNNING'
        if name == 'build_manifest.json': return 'شاهد build واقعی و hash ورودی/ELF', 'launcher/توسعه‌دهنده', 'کنار ELF نگه دار؛ اجرایی نیست', 'تطبیق build با فایل‌های تحویل'
        return 'محصول GCC/linker ARM '+name, 'کامپیوتر توسعه', 'فقط ELF نهایی بارگذاری می‌شود', 'object/map/log برای build و بررسی حافظه'
    if rel.startswith('artifacts/vitis/'):
        return 'خروجی تولیدی Vitis/BSP یا پروژه تاریخی؛ '+name, 'کامپیوتر توسعه', 'BSP/include/lib برای بازساخت؛ پروژه‌های قدیمی جداگانه deploy نشوند', 'درایور/کتابخانه/metadata ساخت، نه برنامه مستقل جدید'
    if rel.startswith('fpga/builds/system_p8_idx32/'):
        if name == 'zqnn_system_wrapper.bit': return 'BIT اصلی PS/DMA/QNN P8 idx32 @100MHz', 'PL روی برد', 'XSCT fpga -file؛ launcher انجام می‌دهد', 'مدار CNN فعلی با AXI Stream/DMA؛ فاقد اجرای مدل TFLite قبلی'
        if name == 'zqnn_system.xsa': return 'شرح سخت‌افزار فریز‌شده و BIT برای ساخت درایور/BSP', 'Vitis روی کامپیوتر', 'ورودی build، مستقیم اجرا نمی‌شود', 'BSP مطابق register/IRQ/memory map همین طراحی'
        if name == 'ps7_init.tcl': return 'تنظیم clocks/MIO/DDR PS مطابق همین XSA', 'XSCT -> PS registers', 'source سپس ps7_init و ps7_post_config؛ launcher انجام می‌دهد', 'DDR/MIO/clock آماده قبل از download ELF'
        active = 'خروجی ساخت Vivado طراحی اصلی P8 idx32'
    elif rel.startswith('fpga/builds/hls_project_p8/'):
        active = 'خروجی HLS اصلی P8؛ impl/ip ورودی ساخت Vivado/BSP است'
    elif rel.startswith('fpga/builds/dma_loopback/'):
        active = 'طرح loopback مستقل عیب‌یابی؛ برنامه اصلی دوربین نیست'
    elif rel.startswith('artifacts/fpga/'):
        active = 'خروجی/variant تاریخی یا بررسی FPGA؛ مسیر اصلی system_p8_idx32/hls_project_p8 است'
    elif rel.startswith('artifacts/deployment/'):
        return 'بسته تحویل/manifest/hash یا case عددی؛ '+name, 'کامپیوتر/اپراتور', 'ZIP را extract کن؛ فقط BIT/ELF از JTAG و QCFG از Host منتقل می‌شوند', 'بسته مهندسی آفلاین؛ پذیرش نهایی مدل قدیمی نیست'
    elif rel.startswith(('artifacts/reports/', 'artifacts/logs/')):
        return 'شاهد/گزارش/log '+name, 'خواننده/توسعه‌دهنده', 'deploy اجرایی ندارد', 'نتیجه بررسی طبق scope و نسخه ثبت‌شده؛ PASS محلی جای اجرای برد نیست'
    elif rel.startswith('artifacts/runtime/'):
        return 'داده زمان اجرا '+name, 'کامپیوتر Host', 'هنگام اجرا ساخته/به‌روزرسانی می‌شود؛ ورودی JTAG نیست', 'تاریخچه session/result/event در SQLite یا داده runtime'
    elif rel.startswith('artifacts/bin/'):
        return 'برنامه/محصول build بررسی محلی '+name, 'کامپیوتر توسعه', 'روی ARM/FPGA بارگذاری نشود', 'شبیه‌سازی یا بررسی host-native'
    elif rel.startswith('.Xil/') or name == 'vitis_hls.log':
        return 'cache/log ابزار Xilinx', 'کامپیوتر توسعه', 'deploy نشود', 'اطلاعات اجرای ابزار؛ محصول اصلی نیست'
    else:
        active = 'artifact تولیدشده '+name+'؛ اجرای اصلی از launcher و manifest انتخاب می‌شود'
    ext_roles = {'.v':'RTL Verilog', '.sv':'RTL/testbench SystemVerilog', '.vhd':'RTL VHDL',
                 '.xml':'metadata/IP/config', '.tcl':'اسکریپت تولیدی ابزار', '.dcp':'checkpoint synthesis/implementation',
                 '.rpt':'گزارش ابزار', '.log':'لاگ ابزار', '.jou':'journal دستورها', '.bd':'block design Vivado',
                 '.xpr':'پروژه Vivado', '.xdc':'قید timing/pin', '.c':'C تولیدشده/درایور', '.h':'header تولیدشده/درایور',
                 '.o':'object کامپایل', '.a':'کتابخانه static', '.bit':'BIT این variant', '.xsa':'hardware handoff این variant',
                 '.elf':'ELF این variant', '.json':'metadata/شاهد', '.bin':'داده باینری این variant',
                 '.dat':'داده داخلی ابزار', '.pb':'داده داخلی ابزار', '.wdb':'پایگاه waveform', '.zip':'بسته خروجی ابزار'}
    return active+'؛ '+ext_roles.get(ext, 'فایل داخلی ابزار با پسوند '+(ext or '(بدون پسوند)')), 'کامپیوتر توسعه', 'فایل تولیدی build؛ مستقل deploy نمی‌شود مگر BIT/ELF اصلی انتخاب‌شده', 'ورودی میانی/شواهد بازتولید؛ نقش دقیق داخلی بحسب سازنده ابزار'


def symbols(path: Path):
    if path.suffix not in {'.py', '.pyw'}: return ''
    try:
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        entries = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)): entries.append(node.name)
            elif isinstance(node, ast.ClassDef):
                entries.append(node.name+'['+', '.join(n.name for n in node.body if isinstance(n, ast.FunctionDef))+']')
        return '; '.join(entries)
    except (SyntaxError, UnicodeError, OSError): return ''


INTRO = '''راهنمای دقیق پروژه و اجرای روی برد — نسخه ۲۰۲۶/۱۰/۱۳
مسیر پروژه: D:/Zynq_QNN_Build_4Stage

وضعیت صریح تحویل
================
در این نسخه، خروجی نرم‌افزار/سخت‌افزار فعلی برای راه‌اندازی مهندسی آماده می‌شود؛
تشخیص خستگی مطابق مدل قبلی هنوز آماده نیست. مدل فعال test-a وزن‌های random seeded
دارد؛ کلاس‌های رابط به‌تنهایی نشان‌دهنده آموزش یا صحت تشخیص نیستند.
مدل‌های قبلی پیدا و با interpreter باز شدند و در مسیر اجرای برد فعال نشده‌اند.
این راهنما ترتیب فایل‌ها و deploy را مشخص می‌کند؛ از اپراتور اجرای دستی benchmark،
loopback یا Golden را در مسیر اصلی نمی‌خواهد. بررسی‌های محلی وظیفه توسعه‌دهنده است.
برد هنوز در دسترس نبوده؛ راه‌اندازی فیزیکی LAN/DDR/DMA/IRQ و دقت روی صحنه واقعی
تأیید نشده است. هیچ PASS محلی به عنوان PASS برد اعلام نمی‌شود.

۱. پوشه‌ها، محتویات و مسئولیت
============================
code/01_host/: Python روی کامپیوتر؛ app شامل رابط، شبکه، دوربین و ذخیره‌سازی؛
config تنظیم اجرا؛ model آموزش/دیتاست؛ golden مرجع عددی؛ tests بررسی‌های توسعه.
code/02_arm_ps/: C روی Cortex-A9 Core0؛ src پیاده‌سازی، include قرارداد API،
config سند binding، lscript.ld حافظه، tests_or_stubs مدل‌سازی محلی درایورها.
fpga/source/: hls هسته ثابت فعلی و wrapper؛ vivado ساخت PS/DMA/QNN؛
tools packing/بردارها؛ tests بررسی عددی/RTL و برنامه DMA loopback مستقل.
code/04_system/: config مدل/قرارداد فعال؛ final ساخت، JTAG، package و گزارش؛
tests یکپارچگی/سنجش. نام final به معنی تأیید مدل نهایی نیست.
docs/: guides راهنماها، prompts متن مراحل، migration تطبیق پروژه قبلی.
design/: architecture تصمیم‌ها، constraints کلاک، reports گزارش‌های تاریخ‌دار.
fpga/builds/system_p8_idx32/: طراحی اصلی و BIT/XSA/PS init معتبر.
fpga/builds/hls_project_p8/: IP اصلی؛ شامل driver و RTL تولیدی.
fpga/builds/system، system_p8، hls_project_p16/: variantهای قبلی؛
در اجرای اصلی انتخاب نشوند. dma_loopback فقط طرح عیب‌یابی مجزاست.
artifacts/vitis/arm_ps_p8_idx32/: BSP و برنامه ARM اصلی؛ فقط ELF نهایی بارگذاری می‌شود.
artifacts/vitis/production_fsbl/: منابع تولیدشده بررسی مسیر SD؛ در JTAG استفاده نمی‌شود.
artifacts/bin/: executableهای native بررسی روی کامپیوتر، نه ELF قابل استفاده روی برد.
artifacts/reports/ و artifacts/logs/: شواهد و لاگ‌ها؛ scope و hash مهم‌تر از صرف PASS است.
artifacts/deployment/: ZIP release آفلاین و case عددی مهندسی.
artifacts/runtime/: تاریخچه SQLite Host که هنگام اجرا تولید می‌شود.
artifacts/backups/: پشتیبان قبل از تغییر؛ code.zip/design.zip/01_host.zip آرشیو قدیمی‌اند.
models/reference/v1_4/: کپی دقیق مدل‌ها و منطق Python قبلی همراه provenance؛
  مرجع ادغام، بدون کد FPGA قبلی و در runtime فعلی غیرفعال.
artifacts/cache/، __pycache__/ و .Xil/: cache قابل تولید؛ پیش‌نیاز deploy نیستند.
tools/: ابزار مستقل DATA PROVIDER؛ بخشی از زنجیره اجرایی این سیستم نیست.
برای تک‌تک زیرپوشه‌ها و تعداد فایل‌ها: folder_inventory.txt در پوشه گزارش این بررسی.

۲. فایل‌های اصلی اجرا و شیوه deploy
=================================
PL: fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit
  از JTAG با fpga -file بارگذاری می‌شود؛ مدار QNN/DMA فعلی را می‌سازد.
PS: artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf
  از JTAG با dow و con روی ARM Core0 اجرا می‌شود؛ سرور TCP و مدیریت inference.
PS init: fpga/builds/system_p8_idx32/ps7_init.tcl
  قبل از download ELF تنظیم clocks/MIO/DDR را اعمال می‌کند.
XSA: fpga/builds/system_p8_idx32/zqnn_system.xsa
  ورودی ساخت BSP/ELF است؛ لازم نیست اپراتور آن را مثل برنامه اجرا کند.
Host: code/01_host/run_gui.py و app/ و config/
  روی کامپیوتر اجرا می‌شوند؛ رابط و تصویر روی کامپیوتر نمایش داده می‌شود.
مدل فعال: code/04_system/config/{model_manifest.json,weights.bin,config_v1.qcfg}
  Host manifest/weights را تطبیق می‌دهد و QCFG را از TCP به ARM و PL می‌فرستد.
  وزن‌ها جداگانه از JTAG بارگذاری نمی‌شوند. config_v2_test برای مسیر اصلی انتخاب نشود.
قرارداد: code/04_system/config/release_config.json
  نسخه و هدف‌ها را تعریف می‌کند؛ خود آن هدف‌ها دقت/سرعت اثبات‌شده نیستند.
ساخت کامل C/H/LD به ELF و HLS/Vivado به BIT انجام شده؛ کپی فایل C/Python به برد
جای build/loader نیست. برنامه‌های tests و loopback جزو startup اصلی نیستند.
برای شرح هر فایل دستی/منبع، بخش ۶ را بخوان؛ برای هر فایل تولیدی، file_inventory.csv/txt.

۳. اتصالات و اجرای مورد نظر برای فردا
====================================
مسیر فعلی: دوربین LAN -> کامپیوتر -> TCP/LAN -> PS -> DMA -> FPGA -> PS -> کامپیوتر.
دوربین شبکه می‌تواند با کامپیوتر و برد روی switch مشترک باشد. وجود RJ45 دوربین
به معنی این نیست که سرور فعلی برد، RTSP/HTTP یا ویدئوی فشرده را مستقیم decode می‌کند.
این نسخه decode دوربین و تشخیص/crop چهره را روی کامپیوتر انجام می‌دهد.
داده ارسالی به برد ROI خام RGB64×64×3 است؛ ویدئوی کامل به FPGA منتقل نمی‌شود.

قبل از روشن‌کردن:
  الف) منبع تغذیه مطابق برد/برچسب سازنده و programmer واقعی JTAG لازم است.
      USB-UART کابل لاگ است و جای programmer JTAG را نمی‌گیرد.
  ب) Ethernet برد را پیش از اجرای JTAG وصل کن تا PHY negotiation انجام شود.
  ج) IP برد در ELF فعلی 192.168.1.10/24 و پورت TCP 5000 است.
      NIC کامپیوتر متصل به برد مثلاً 192.168.1.20/24؛ تداخل IP نداشته باشد.
      آدرس دوربین باید از NIC مربوط قابل دسترسی باشد؛ اگر subnet دیگری دارد،
      اتصال/route آن باید جداگانه تنظیم شود. یک NIC را بدون دانستن subnet دوربین تغییر نده.
  د) JTAG cable/driver و Vitis 2023.2 نصب باشد؛ حالت boot طبق برد واقعی برای JTAG
      انتخاب شود. شماره/جهت DIP از مدل دیگر حدس زده نشده است.
  هـ) URL کامل stream دوربین هنوز ارائه نشده؛ صرف IP یا صفحه وب تنظیمات کافی نیست.
      CAMERA_STREAM_URL زیر placeholder است؛ آن را با URL واقعی HTTP/HTTPS/RTSP عوض کن.

فرمان اجرای یکپارچه، از ریشه پروژه پس از وجود مدل سازگار آموزش‌دیده:
  python code/04_system/final/launch_live.py --camera-url "CAMERA_STREAM_URL"

این فرمان قبل از هر عملیات برد، hash release و build/مدل را بررسی می‌کند؛ در صورت
لزوم hw_server محلی را باز می‌کند؛ سپس reset -> BIT -> PS init -> ELF -> run؛
منتظر listener می‌ماند و داشبورد را با دوربین LAN و شروع CONFIG/START خودکار باز می‌کند.
لاگ‌های برنامه‌ریزی: artifacts/logs/live_deployment/{jtag.log,hw_server.log}
این فرمان در وضعیت مدل فعلی عمداً با توضیح untrained متوقف می‌شود؛ مانع مدل را
با «همه چیز آماده است» پنهان نمی‌کند.

اگر فقط اجرای مهندسی همین مدل test-a را می‌خواهی، گزینه صریح آن:
  python code/04_system/final/launch_live.py --camera-url "CAMERA_STREAM_URL" --allow-untrained
خروجی این حالت کلاس/امتیازِ مدل تصادفی است و تشخیص خستگی نهایی محسوب نمی‌شود.
خواندن فایل‌ها بدون اتصال به هیچ برد/دوربین:
  python code/04_system/final/launch_live.py --preflight --allow-untrained
این فرمان صرفاً برای بررسی آماده‌سازی توسط توسعه‌دهنده است، مرحله الزامی اپراتور نیست.

JTAG حافظه ماندگار را پروگرام نمی‌کند؛ بعد از قطع برق لازم است launcher دوباره اجرا شود.
تنها روشن‌کردن تغذیه بدون launcher، برنامه را خودکار از Flash/SD بوت نمی‌کند.
BOOT.bin/rootfs بوت ماندگار نهایی برای این مسیر تحویل نشده است.

۴. ترتیب خودکار داده و نتیجه قابل انتظار
======================================
PS پس از init به READY می‌رسد و یک TCP client را می‌پذیرد.
Host QCFG معتبر را می‌فرستد؛ ARM نسخه/CRC/size را بررسی و از DMA به PL load می‌کند.
ACK موفق CONFIG سپس START session؛ یک frame درحال‌اجرا و credit کنترل‌شده.
دوربین decode -> تشخیص چهره -> margin/crop/resize RGB -> quality gate -> ROI.
ARM ROI را به INT8 تبدیل/آماده و buffer TX را flush می‌کند؛ DMA از DDR به PL می‌فرستد.
PL inference TinyCNN -> سه logit INT32؛ DMA نتیجه را به DDR برمی‌گرداند.
ARM cache نتیجه را invalidate، probability و temporal را محاسبه و RESULT را می‌فرستد.
Host نتیجه را با session/frame/age تطبیق می‌دهد؛ رابط و تاریخچه SQLite به‌روزرسانی می‌شوند.

آنچه روی کامپیوتر باید ببینی:
  تصویر دوربین، کادر چهره و ROI؛ network/session/config/model version؛
  سه کلاس alert/low_vigilant/drowsy، score/trend/confidence و FPS/latency دریافت‌شده.
  ابتدا WARMING_UP: حداقل ۳ ثانیه و ۴۵ نمونه معتبر؛ بعد persistence دو ثانیه.
  no-face/quality نامناسب/قطع دوربین: امتیاز جاری معتبر نمایش داده نمی‌شود.
  result قدیمی یا نبود نتیجه تازه بیش از ۵۰۰ ms: STALE و پاک‌شدن نمایش معتبر.
  timeout/خطای DMA: recovery یا ERROR؛ نتیجه قبلی به عنوان نتیجه جدید منتشر نمی‌شود.
  Stop: توقف session؛ برای اجرای بعدی Start Live. پس از قطع کامل ارتباط/خطای startup
  فعلی، Start Live ممکن است دوباره لازم شود؛ reconnect شبکه به‌تنهایی تضمین شروع
  مجدد session نیست. launcher با قطع برق مجدداً باید اجرا شود.
خروجی روی HDMI برد تولید نمی‌شود؛ در این BIT کنترل نمایش HDMI/دوربین MIPI وجود ندارد.
پنجره کوچک test-a (UNTRAINED) در metadata صریحاً مدل تصادفی را مشخص می‌کند.
مسیر تاریخچه: artifacts/runtime/host_history.sqlite3.

شواهد سرعت موجود:
  RTL CoSim inference حدود 6,035,879 cycle = 60.36 ms در 100 MHz.
  این مقدار زمان کل دوربین/شبکه/ARM نیست و هدف 50 ms را برآورده نمی‌کند.
  watchdog inference REAL برابر 100 ms و مهلت reset/config DMA برابر 50 ms است.
  FPS واقعی برد و مصرف توان/پایداری بلندمدت در دسترس نبودن برد اندازه‌گیری نشده‌اند.

۵. مدل قبلی و فاصله با هدف نهایی
==============================
مسیر مرجع: D:/project/projet/project v1.4/ps (بدون تغییر روی پروژه قبلی).
کپی مرجع مستقل داخل پروژه: models/reference/v1_4/؛ manifest و وزن‌ها و
fatigue/inference/vision/calibration/core_types/config اصلی همراه هش حفظ شده‌اند.
وجود این کپی به معنی پورت C یا اجرای مدل‌ها روی PL فعلی نیست.
eye_model.tflite: 74,484 bytes؛ ورودی float32 [1,32,32,1] خاکستری و normalize0..1؛
  خروجی float32 [1,5]: OPEN/PARTIAL/CLOSED/OCCLUDED/UNCERTAIN.
mouth_model.tflite: 1,314,800 bytes؛ ورودی float32 [1,96,96,3] RGB0..255؛
  خروجی float32 [1,6]: CLOSED/NORMAL_OPEN/TALKING/YAWNING/OCCLUDED/UNCERTAIN.
وزن و opهای واقعی با interpreter بدون delegate باز و hash با manifest قبلی تطبیق شدند.
اپراتورها شامل depthwise، sigmoid/multiply، و برای دهان residual add/hard-swish هستند؛
PL فعلی فقط شبکه ثابت سه کلاس را دارد. محدودیت فقط نام کلاس یا اندازه ورودی نیست.
QCFG فعلی حداکثر مدل ثابت و config کوچک را load می‌کند؛ TFLite یک فرمت دیگر است.
تغییر صرف manifest، padding وزن‌ها یا تغییر آستانه ARM، مدل قبلی را قابل اجرا نمی‌کند.
همه مدل قدیمی روی ARM/کامپیوتر اجرا و به نام شتاب‌دهنده گزارش نشده است.
گزارش thresholds قبلی یawn F1=0 دارد، اما hash مدل/اجرای مرتبط در آن ثبت نیست؛
پس آن گزارش هم اثبات دقت وزن‌های نصب‌شده نیست. دقت نهایی این وزن‌ها معلوم نشده است.

FatigueState قبلی ورودی EAR چپ/راست، MAR، MAR مرکزی، pose، کیفیت، احتمال‌های چشم/
دهان و زمان می‌گیرد؛ blink/PERCLOS/yawn/calibration و تصمیم را مدیریت می‌کند.
پروتکل فعلی صرفاً ROI صورت و metadata خود را می‌گیرد و این سیگنال‌ها را حمل نمی‌کند.
temporal.c فعلی EMA سه کلاس است و همان منطق کامل v1.4 نیست.

مقصد صریح انتخاب‌شده کاربر:
  FPGA = inference؛ PS/ARM = جابه‌جایی داده، مدیریت و ارتباط با کامپیوتر و تصمیم.
  FPGA پروژه قبلی وارد نمی‌شود؛ ARM32 برای اجرای کامل این مدل‌ها انتخاب نشده است.

کارهای باقی‌مانده برای نتیجه واقعاً مورد نظر (اجرا نشده):
  ۱) accelerator/export سازگار با graphهای چشم و دهان و عملگرهای واقعی آن‌ها؛
     برنامه‌ریزی حافظه وزن/activation و quantization همراه ورودی‌های نماینده.
  ۲) تولید IP/BIT/XSA جدید بر مبنای همان رابط DMA/PS تا حد امکان، با بررسی ظرفیت/
     timing؛ BIT فریز‌شده فعلی همچنان baseline است و این دو مدل را اجرا نمی‌کند.
  ۳) توسعه قرارداد Host/ARM برای ROI چشم چپ/راست/دهان، خروجی۵/۶ و ویژگی‌های لازم؛
     crop/landmark باید دقیقاً با preprocessing قبلی سازگار باشد.
  ۴) تطبیق درایور runtime/BSP/ELF با طراحی جدید؛ مدیریت چند inference در هر frame.
  ۵) port منطق لازم FatigueState به C روی ARM با state/session/time و رفتار gap.
  ۶) تطبیق داشبورد/تاریخچه با eye/mouth/PERCLOS/blink/yawn، حذف مدل تصادفی فعال.
  ۷) یک bundle هماهنگ وزن/descriptor/BIT/XSA/ELF/Host و راه‌اندازی خودکار همان نسخه.
این کارها صرف «دیپلوی فایل‌های موجود» نیست؛ هیچ کدام در گزارش آماده‌سازی قبلی به
عنوان ادغام این دو TFLite تأیید نشده بود. آماده‌سازی محلی قدیمی برای TinyCNN است.

نتیجه تحویل نهایی بعد از آن ادغام باید تصویر زنده + چشم/دهان + رویداد blink/yawn +
روند خستگی روی رابط کامپیوتر باشد، در حالی که inference واقعاً روی PL اجرا شود و
PS آن را مدیریت کند. نسخه جاری هنوز چنین نتیجه‌ای را تحویل نمی‌دهد.

۶. شرح تک‌تک فایل‌های دستی و ورودی‌های داده
=========================================
در هر ردیف نقش، محل استفاده، deploy و خروجی آمده است. نمادهای Python از AST خود
فایل استخراج شده‌اند. فایل‌های vendor/generated جداگانه در inventory نام‌به‌نام
ثبت شده‌اند؛ نقش آن‌ها از مسیر/پسوند طبقه‌بندی شده، همه خطوط SDK جداگانه ممیزی نشده.
'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Enumerate a snapshot, including previously generated reports. Output paths
    # are created before enumeration so the inventory lists its own artifacts.
    targets = [OUT/'file_inventory.csv', OUT/'file_inventory.txt', OUT/'folder_inventory.txt', OUT/'inventory_summary.json', GUIDE]
    for target in targets:
        if not target.exists(): target.touch()
    paths = sorted(p for p in ROOT.rglob('*') if p.is_file() and not p.is_symlink())
    rows = []
    for path in paths:
        role, location, deploy, expected = classify(path)
        rel = path.relative_to(ROOT).as_posix()
        rows.append({'path': rel, 'role': role, 'runs_on': location, 'deployment': deploy,
                     'expected_result': expected, 'bytes_at_scan': path.stat().st_size})
    with targets[0].open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    with targets[1].open('w', encoding='utf-8') as file:
        file.write('فهرست تک‌تک فایل‌های snapshot؛ نقش فایل‌های generated بر اساس مسیر/پسوند است.\n'
                   'اندازه‌ها مربوط به زمان scan هستند؛ لاگ‌ها و خود inventory بعداً تغییر می‌کنند.\n\n')
        for row in rows:
            file.write(row['path']+'\n  نقش: '+row['role']+'\n  محل: '+row['runs_on']+
                       '\n  دیپلوی: '+row['deployment']+'\n  انتظار: '+row['expected_result']+'\n\n')
    folders = sorted({p.parent for p in paths} | {p for p in ROOT.rglob('*') if p.is_dir() and not p.is_symlink()})
    counts = Counter(p.parent for p in paths)
    (OUT/'folder_inventory.txt').write_text('\n'.join(
        (p.relative_to(ROOT).as_posix() or '.')+f' | فایل مستقیم: {counts[p]}' for p in folders)+'\n', encoding='utf-8')
    authored = [p for p in paths if p.relative_to(ROOT).parts[0] in {'code','docs','design','tools'} and
                '__pycache__' not in p.parts and p.suffix not in {'.pyc','.zip','.o','.exe'}]
    sections = [INTRO]
    for path in authored:
        role, location, deploy, expected = classify(path)
        sections.append('\n'+path.relative_to(ROOT).as_posix()+'\n  کار: '+role+'\n  محل استفاده: '+location+
                        '\n  دیپلوی: '+deploy+'\n  نتیجه: '+expected+'\n')
        names = symbols(path)
        if names: sections.append('  نمادهای واقعی: '+names+'\n')
    sections.append('''
۷. مرجع وضعیت و استفاده از اسناد
==============================
این راهنما برای topology و مدل واقعی بررسی‌شده در ۲۰۲۶/۱۰/۱۳ نوشته شده است.
اسناد قدیمی‌تر ممکن است ترتیب دکمه‌های قدیمی یا فرض TinyCNN نهایی را داشته باشند.
مرجع فایل‌های عملیاتی package_manifest.json و REAL build_manifest.json است.
شواهد محلی جاری: artifacts/reports/system/run_manifest.json و logs/.
شواهد مدل قبلی: artifacts/reports/system/deployment_readiness_2026_10_13/legacy_model_inspection.json.
فهرست تمامی فایل‌ها: همین پوشه گزارش /file_inventory.csv و file_inventory.txt.
فهرست تمامی پوشه‌ها: همین پوشه گزارش /folder_inventory.txt.
Generatedهای درونی ابزار هدف deploy جداگانه ندارند؛ فقط فایل‌های اصلی انتخاب‌شده
در بخش۲ بارگذاری می‌شوند. نقش opaqueهای vendor به صورت خانواده ابزار شرح داده شده.

مرجع سازنده برد، PHY و strap delay (بخش ۳.۴):
https://doc.platan.ru/pdf/datasheets/alinx/AX7Z020B.pdf
مرجع vendor:
https://github.com/alinxalinx/AX7Z020B_2023.1
اطلاعات توان/boot برد واقعی باید با همان revision و برچسب سازنده تطبیق کند.
''')
    GUIDE.write_text(''.join(sections), encoding='utf-8')
    summary = {'files_at_scan': len(paths), 'folders_at_scan': len(folders),
               'authored_or_input_files_documented': len(authored), 'source_modified_by_inventory': False,
               'classification': 'authored semantic descriptions; generated/vendor by path and extension',
               'guide': GUIDE.relative_to(ROOT).as_posix(), 'hardware_execution': 'NOT_RUN',
               'legacy_models_on_current_accelerator': 'INCOMPATIBLE_NOT_INTEGRATED'}
    (OUT/'inventory_summary.json').write_text(json.dumps(summary, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__': main()
