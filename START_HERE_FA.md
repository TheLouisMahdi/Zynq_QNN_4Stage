# از اینجا شروع کن

| قصد تو | مسیر شروع |
|---|---|
| بازکردن مدار | [OPEN_VIVADO.cmd](OPEN_VIVADO.cmd) یا [پروژهٔ اصلی](vivado/main/zqnn_pl.xpr) |
| پیدا کردن کد FPGA | [fpga](fpga/README_FA.md) |
| اجرای تست‌ها | [tests](tests/README_FA.md) |
| شناخت مدل‌ها و آموزش | [models](models/README_FA.md) |
| پروگرام فقط با پاور و JTAG | [PROGRAM_BOARD.cmd](PROGRAM_BOARD.cmd) و [راهنما و خطاها](docs/guides/program_board_FA.md) |
| اجرای برد | [راهنمای دیپلوی](docs/guides/board_deployment_safe.txt) |
| فهم جریان کل سیستم | [نقشهٔ پروژه](PROJECT_MAP_FA.md) |

```text
vivado/     پروژه‌های قابل بازکردن در Vivado
fpga/       کد HLS، ساخت سخت‌افزار و خروجی‌های FPGA
models/     آموزش، Golden، مدل‌های آماده، بسته‌ها و کاندیدها
tests/      تست‌های Host، ARM، FPGA و کل سیستم
code/       برنامهٔ لپ‌تاپ، پردازندهٔ ARM و ابزارهای یکپارچه‌سازی
docs/       راهنماها و منابع
design/     معماری و تصمیم‌های طراحی
artifacts/  گزارش‌ها، لاگ‌ها، Vitis، بسته‌های دیپلوی و پشتیبان‌های تاریخی
tools/      ابزارهای اجرای پروژه
```

مدل پیش‌فرض هنوز `test-a` است. مدل‌های چشم و دهان کاندید هستند و خودکار فعال نشده‌اند.
آرشیوهای تاریخی ساختار زمان تهیهٔ خود را حفظ می‌کنند؛ برای اجرای امروز از مسیرهای همین راهنما استفاده کن.
