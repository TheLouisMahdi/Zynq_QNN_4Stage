# FPGA

- `source/hls`: کد اصلی شتاب‌دهنده؛ از `qnn_core.cpp` و `qnn_accel.cpp` شروع کن.
- `source/vivado`: اسکریپت‌های ساخت مدار و اتصال PS، DMA و شتاب‌دهنده.
- `source/tools`: بسته‌بندی مدل و تولید بردارهای Golden.
- `builds/system_p8_idx32`: خروجی فعال BIT، XSA و گزارش‌های پیاده‌سازی.
- `builds/hls_project_p8`: IP صادرشدهٔ HLS که پروژهٔ اصلی مصرف می‌کند.
- سایر پوشه‌های `builds`: آزمایش‌ها و خروجی‌های ساخت؛ نسخهٔ فعال نیستند.

پروژهٔ قابل بازکردن در [../vivado/main/zqnn_pl.xpr](../vivado/main/zqnn_pl.xpr) است.
تست‌های این بخش در [../tests/fpga](../tests/fpga) قرار دارند.
