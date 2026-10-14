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
