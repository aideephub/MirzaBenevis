<p align="center">
  <img src="mirzabenevis/assets/banner.jpg" alt="MirzaBenevis" width="100%" />
</p>

<h3 align="center">
  <a href="https://github.com/aideephub/MirzaBenevis/releases/download/v0.7.6/MirzaBenevis-v0.7.6-win64-lean.zip">دانلود مستقیم نسخه آماده ویندوز ۶۴ بیتی — v0.7.6 (حدود ۱۲۵ مگابایت)</a>
</h3>

<p align="center">
  <a href="https://github.com/aideephub/MirzaBenevis/releases/latest">Releases</a> ·
  <a href="LICENSE">GPL-3.0 License</a> ·
  <a href="https://eitaa.com/AIDEEP">کانال ایتا (AIDEEP)</a> ·
  <a href="#english-overview">English</a>
</p>

# میرزا بنویس (MirzaBenevis)

نرم‌افزار دسکتاپ رایگان و کاملاً آفلاین برای تبدیل گفتار فارسی به متن و زیرنویس در ویندوز ۱۰ و ۱۱ (۶۴ بیتی) — بدون نیاز به نصب پایتون یا کارت گرافیک.

برای دریافت مستقیم نسخه آماده اجرا (حدود ۱۲۵ مگابایت)، به بخش [دانلود آخرین نسخه (Releases)](https://github.com/aideephub/MirzaBenevis/releases/latest) بروید. همچنین برای اخبار، نسخه‌های جدید و آموزش‌ها می‌توانید عضو کانال [لایه‌های عمیق هوش مصنوعی در ایتا](https://eitaa.com/AIDEEP) شوید.

## راهنمای ویدیویی برنامه (۳ قسمت کوتاه)

برای یادگیری سریع کار با برنامه و ترفندهای ویرایش متن، این سه ویدیوی کوتاه را ببینید.

### قسمت ۱: شروع سریع در ۲ دقیقه (بدون نصب و بدون کارت گرافیک)

در این ویدیو مراحل باز کردن فایل زیپ، رد کردن هشدار اولیه ویندوز و تبدیل اولین فایل صوتی یا ویدیویی به زیرنویس و متن پاراگراف‌بندی‌شده را می‌بینید.

<div align="center">
  <video src="https://github.com/user-attachments/assets/413d684f-29be-426b-8e15-32ac3869419e" controls></video>
</div>



### قسمت ۲: ویرایش هوشمند رایگان، واژه‌نامه اختصاصی و پردازش دسته‌ای

در این ویدیو با دکمه «کپی برای AI ▾» جهت ویرایش رایگان در ChatGPT، Gemini و Claude، تعریف واژه‌نامه اختصاصی و تبدیل هم‌زمان چند فایل آشنا می‌شوید.

<div align="center">
  <video src="https://github.com/user-attachments/assets/30216fde-0958-4c3d-98a1-87cd627f98d9" controls></video>
</div>


### قسمت ۳: حالت حرفه‌ای (اتصال به API، ویراستار محلی، Diff Viewer و افزودن مدل)

در این ویدیو اتصال به سرویس‌های OpenRouter، DeepSeek و Ollama، مقایسه خط‌به‌خط تغییرات و افزودن مدل‌های اختیاری Whisper و Gemma را می‌بینید.

<div align="center">
  <video src="https://github.com/user-attachments/assets/c593e20d-d897-4106-8632-9e91fc71a360" controls></video>
</div>


## طریقه نصب و اجرای سریع

فایل `MirzaBenevis-v0.7.6-win64-lean.zip` را از صفحه [Releases](https://github.com/aideephub/MirzaBenevis/releases/latest) دانلود کنید، در یک پوشه دلخواه اکسترکت کنید و روی `MirzaBenevis.exe` کلیک کنید.

نکته درباره هشدار اولیه ویندوز (SmartScreen): به دلیل متن‌باز و رایگان بودن برنامه و نداشتن امضای دیجیتال تجاری، ممکن است در اولین اجرا پنجره *Windows protected your PC* نمایش داده شود که در این صورت روی **More info** و سپس **Run anyway** کلیک کنید.

سیستم‌عامل پشتیبانی‌شده فقط **ویندوز ۱۰ و ۱۱ (۶۴ بیتی)** است و نسخه‌های قدیمی‌تر یا ۳۲ بیتی پشتیبانی نمی‌شوند.

## ویژگی‌های اصلی نسخه ۰.۷.۶

- **موتور پیش‌فرض TinyASR فارسی (درون‌ساخت ~۳۸ مگابایت)**: تبدیل گفتار به متن کاملاً آفلاین و سریع روی CPU با مصرف رم زیر ۵۰ مگابایت و بدون نیاز به کارت گرافیک است و هم‌زمان فایل زیرنویس (`.raw.srt`) و متن پاراگراف‌بندی‌شده (`.raw.txt`) تولید می‌کند.
- **دکمه «کپی برای AI ▾»**: خروجی متن یا زیرنویس را همراه با پرامپت تخصصی ویرایش فارسی (با حفظ دقیق زمان‌بندی SRT و اعمال واژه‌نامه اختصاصی) در کلیپ‌بورد کپی می‌کند تا مستقیم در ChatGPT، Gemini، Claude یا DeepSeek پیست کنید.
- **پردازش دسته‌ای شبانه (Batch) با ایزوله‌سازی خطا**: می‌توانید چندین فایل صوتی و ویدیویی را هم‌زمان اضافه کنید و در صورت خراب بودن یکی از فایل‌ها، برنامه آن را ثبت کرده و تبدیل بقیه فایل‌ها را بدون توقف ادامه می‌دهد.
- **امکانات حرفه‌ای و کاملاً اختیاری**: در صورت نیاز می‌توانید مدل‌های Whisper و Givia (موتور CTranslate2)، ویراستار محلی Gemma 3 و Gemma 4 (با `llama-server`) یا کلیدهای API (مانند OpenRouter، DeepSeek، Ollama و LiteLLM) را همراه با پنجره مقایسه تغییرات (Diff Viewer) فعال کنید.
- **رابط کاربری دوزبانه و بدون ردیابی**: رابط کاربری با فونت فارسی وزیرمتن، ۴ پالت رنگی در دو حالت روشن و تیره طراحی شده و تمام تنظیمات به صورت محلی در `%LOCALAPPDATA%\MirzaBenevis\` ذخیره می‌شود.

## پیش‌نیازهای سخت‌افزاری

- **حالت پیش‌فرض (نسخه سبک TinyASR)**: هر پردازنده ۶۴ بیتی امروزی و حداقل ۴ گیگابایت رم کافی است و نیازی به کارت گرافیک نیست.
- **حالت حرفه‌ای (مدل‌های اختیاری Givia / Whisper یا Gemma محلی)**: بین ۸ تا ۱۶ گیگابایت رم توصیه می‌شود و برای سرعت بالا داشتن کارت گرافیک NVIDIA با ۶ تا ۱۲ گیگابایت VRAM مفید است.

## مدل‌های پشتیبانی‌شده

### مدل‌های تبدیل گفتار به متن (ASR)

| مدل | موتور | حجم | مجوز | توضیحات |
|---|---|---|---|---|
| مدل TinyASR فارسی (پیش‌فرض و درون‌ساخت) | `tinyasr.dll` (CPU) | ~۳۸ مگابایت | GPL-3.0-or-later | آماده اجرا روی CPU با پاراگراف‌بندی خودکار و زیرنویس |
| مدل فارسی Whisper Large-v3 Turbo (givia CT2) | `faster-whisper` (اختیاری) | ~۰.۷۸ گیگابایت | CC-BY-4.0 | گزینه اختیاری با شتاب‌دهی GPU و پشتیبانی واژه‌نامه |
| مدل‌های OpenAI Whisper (Turbo / Small / Base) | `faster-whisper` (اختیاری) | ۰.۱۴ تا ۱.۵۴ گیگابایت | MIT | مدل‌های چندزبانه اختیاری |
| افزودن پوشه مدل محلی (CT2) | `faster-whisper` (اختیاری) | متغیر | متغیر | امکان وارد کردن هر مدل محلی CTranslate2 |

### مدل‌های اختیاری ویرایش متن (LLM محلی یا API)

| مدل یا سرویس | منبع / ارائه‌دهنده | حجم | مجوز |
|---|---|---|---|
| مدل Gemma 3 4B (Q4_K_M) | `unsloth/gemma-3-4b-it-GGUF` | ~۲.۴۹ گیگابایت | Gemma Terms |
| مدل Gemma 4 E4B (Q4_K_M) | `unsloth/gemma-4-E4B-it-GGUF` | ~۴.۹۸ گیگابایت | Apache-2.0 |
| مدل Gemma 4 12B (Q4_K_M) | `unsloth/gemma-4-12b-it-GGUF` | ~۷.۳۰ گیگابایت | Apache-2.0 |
| سرویس‌های API ابری و محلی | OpenRouter، DeepSeek، Ollama، LiteLLM، Custom | بدون نیاز به دانلود | تنظیم‌شده توسط کاربر |

## اجرا از سورس و ساخت نسخه ویندوز

برای اجرای مستقیم از سورس روی ویندوز ۱۰ یا ۱۱ (۶۴ بیتی) مراحل زیر را در محیط مجازی پایتون اجرا کنید:

```powershell
# 1. Lean install (TinyASR + full UI, no Whisper/CUDA bloat)
pip install -r requirements-lean.txt

# 2. Download TinyASR Persian model pack (~38 MB) and build bin\tinyasr.dll
powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1

# 3. Place a Windows static ffmpeg.exe in .\bin\ and launch
python main.py
```

برای ساخت نسخه قابل حمل ویندوز (ZIP آماده اجرا) از اسکریپت بسته‌بندی زیر استفاده کنید:

```powershell
# Lean standalone release (TinyASR + ffmpeg only — recommended for public release)
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant lean

# Full CPU or CUDA variants (adds optional Whisper + llama-server)
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cpu
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cuda
```

## مجوز و منابع

پروژه میرزا بنویس انشعابی (Fork) از [pyTranscriber](https://github.com/raryelcostasouza/pyTranscriber) اثر Raryel C. Souza است و تحت مجوز متن‌باز **GPL-3.0-or-later** منتشر می‌شود. جزئیات کامل مجوزها و کتابخانه‌های شخص ثالث (از جمله Telegram TinyASR، Silero VAD و فونت وزیرمتن) در فایل‌های `LICENSE` و `THIRD_PARTY_LICENSES.md` درج شده است.

برای دریافت آخرین به‌روزرسانی‌ها و آموزش‌ها، عضو کانال [لایه‌های عمیق هوش مصنوعی در ایتا](https://eitaa.com/AIDEEP) شوید.

## English Overview

**MirzaBenevis (میرزا بنویس)** is an offline-first Persian (Farsi) speech-to-text and optional AI proofreading desktop app for **Windows 10/11 (x64)**, forked from [pyTranscriber](https://github.com/raryelcostasouza/pyTranscriber) (`GPL-3.0-or-later`).

- **Ready-to-Run Windows Build (~125 MB)**: Download `MirzaBenevis-v0.7.6-win64-lean.zip` from [Latest Release](https://github.com/aideephub/MirzaBenevis/releases/latest), unzip, and run `MirzaBenevis.exe` (no Python or GPU required; on first launch click **More info** -> **Run anyway** if Windows SmartScreen appears).
- **Bundled CPU-Native TinyASR (~38 MB)**: Fast Persian ASR (~46 MB RAM) powered by `tinyasr.dll`, Silero VAD, and `tinypar` automatic paragraphing — generates both `.raw.srt` subtitles and `.raw.txt` paragraphed text in one pass.
- **One-Click `Copy for AI ▾`**: Copies your `.txt` or timestamp-locked `.srt` output with a Persian proofreading prompt and Custom Glossary for ChatGPT, Gemini, Claude, or DeepSeek.
- **Optional Power Features**: Add CTranslate2 Whisper/Givia models, local GGUF LLMs (`llama-server` + Gemma 3/4), or OpenAI-compatible APIs (OpenRouter, DeepSeek, Ollama, LiteLLM) with an editable side-by-side **Diff Viewer** and fault-isolated batch processing.
