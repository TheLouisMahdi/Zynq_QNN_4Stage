# تست‌ها

| پوشه | دامنه |
|---|---|
| `host` | دوربین، داشبورد، پروتکل، ذخیره‌سازی و ابزار مدل |
| `arm` | پردازنده، درایورهای mock، TCP، DMA و بازیابی |
| `fpga` | هستهٔ عددی، بردارهای Golden و testbench |
| `system` | قراردادها، یکپارچگی، benchmark و اجرای مجموعهٔ تست |

از ریشهٔ پروژه اجرا کن:

```powershell
python tests/system/run_release.py
```

یا [../RUN_TESTS.cmd](../RUN_TESTS.cmd) را اجرا کن.
نتایج در [../artifacts/reports/system](../artifacts/reports/system) و لاگ‌ها در زیرپوشهٔ `logs` هستند.
PASS نرم‌افزاری و stub با آزمون فیزیکی برد فرق دارد؛ پذیرش فیزیکی ممکن است BLOCKED باقی بماند.

تست برنامه‌ریز JTAG: `python tests/system/test_program_board.py`، شامل کنترل فایل‌ها، قفل اجرا، timeout، توقف فرایندهای متعلق به اجرا، و ۱۶ سناریوی هدف/خطای شبیه‌سازی‌شده در XSCT است. مقداردهی فایل PS7 واقعی هم با رجیسترهای mock بررسی می‌شود؛ هیچ اتصالی به برد برقرار نمی‌شود. برای بخش Tcl به Vitis 2023.2 نیاز است.
