&lt;div align=&quot;center&quot;&gt;
  &lt;img src=&quot;mirzabenevis/assets/icon.png&quot; alt=&quot;MirzaBenevis&quot; width=&quot;88&quot; /&gt;
  &lt;h1&gt;میرزا بنویس (MirzaBenevis)&lt;/h1&gt;
  &lt;p dir=&quot;rtl&quot;&gt;&lt;strong&gt;نرم‌افزار دسکتاپ آفلاین و رایگان تبدیل گفتار فارسی به متن و زیرنویس برای ویندوز ۱۰ و ۱۱ (۶۴ بیتی)&lt;/strong&gt;&lt;/p&gt;

  &lt;p&gt;
    &lt;a href=&quot;https://github.com/aideephub/MirzaBenevis/releases/latest&quot;&gt;
      &lt;img src=&quot;https://img.shields.io/badge/دانلود_نسخه_آماده_ویندوز-v0.7.6_(~125_MB)-0D6E7A?style=for-the-badge&amp;logo=windows&quot; alt=&quot;Download Latest Release&quot; /&gt;
    &lt;/a&gt;
  &lt;/p&gt;

  &lt;p dir=&quot;rtl&quot;&gt;
    نسخه سبک و آماده اجرا (بدون نیاز به نصب پایتون یا کارت گرافیک) را مستقیم از بخش
    &lt;a href=&quot;https://github.com/aideephub/MirzaBenevis/releases/latest&quot;&gt;&lt;strong&gt;Releases (دانلود آخرین نسخه)&lt;/strong&gt;&lt;/a&gt;
    دریافت کنید.
  &lt;/p&gt;
  &lt;p&gt;
    &lt;a href=&quot;#english-overview&quot;&gt;English Overview&lt;/a&gt; ·
    &lt;a href=&quot;https://eitaa.com/AIDEEP&quot;&gt;کانال ایتا: لایه‌های عمیق هوش مصنوعی&lt;/a&gt;
  &lt;/p&gt;
&lt;/div&gt;

&lt;div dir=&quot;rtl&quot;&gt;

## راهنمای ویدیویی سریع (در ۳ قسمت کوتاه)

برای آشنایی کامل با محیط برنامه و ترفندهای ویرایش حرفه‌ای، این سه ویدیوی کوتاه را ببینید.

### قسمت ۱: شروع سریع در ۲ دقیقه (بدون نصب و بدون کارت گرافیک)

در این ویدیو می‌بینید چطور فایل زیپ را باز کنید، هشدار اولیه ویندوز را رد کنید و اولین فایل صوتی یا ویدیویی خود را کاملاً آفلاین به زیرنویس و متن پاراگراف‌بندی‌شده تبدیل کنید.

&lt;!-- VIDEO_1_HERE: ویدیوی قسمت اول را در ویرایشگر گیت‌هاب اینجا بکشید و رها کنید --&gt;

### قسمت ۲: ویرایش هوشمند رایگان، واژه‌نامه اختصاصی و پردازش دسته‌ای

در این ویدیو با دکمه «کپی برای AI ▾» جهت ویراستاری رایگان در ChatGPT و Gemini و Claude، تعریف واژه‌نامه اختصاصی و تبدیل هم‌زمان چند فایل آشنا می‌شوید.

&lt;!-- VIDEO_2_HERE: ویدیوی قسمت دوم را در ویرایشگر گیت‌هاب اینجا بکشید و رها کنید --&gt;

### قسمت ۳: حالت حرفه‌ای (اتصال به API، ویراستار محلی، Diff Viewer و افزودن مدل جدید)

در این ویدیو اتصال مستقیم به سرویس‌های OpenRouter و DeepSeek و Ollama، بررسی خط‌به‌خط تغییرات و افزودن مدل‌های اختیاری Whisper و Gemma را می‌بینید.

&lt;!-- VIDEO_3_HERE: ویدیوی قسمت سوم را در ویرایشگر گیت‌هاب اینجا بکشید و رها کنید --&gt;

## طریقه نصب و اجرای سریع

فایل `MirzaBenevis-v0.7.6-win64-lean.zip` را از بخش [Releases](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Faideephub%2FMirzaBenevis%2Freleases%2Flatest) دانلود کرده و در یک پوشه دلخواه اکسترکت کنید، سپس روی `MirzaBenevis.exe` کلیک کنید.

نکته مهم درباره هشدار اولیه ویندوز (SmartScreen): به دلیل متن‌باز و رایگان بودن برنامه و نداشتن امضای دیجیتال تجاری، ممکن است در اولین اجرا پنجره *Windows protected your PC* نمایش داده شود که در این صورت روی **More info** و سپس **Run anyway** کلیک کنید.

سیستم‌عامل پشتیبانی‌شده فقط **ویندوز ۱۰ و ۱۱ (۶۴ بیتی)** است و نسخه‌های قدیمی‌تر یا ۳۲ بیتی پشتیبانی نمی‌شوند.

## ویژگی‌های اصلی نسخه ۰.۷.۶

- **موتور پیش‌فرض TinyASR فارسی (درون‌ساخت ~۳۸ مگابایت)**: تبدیل گفتار به متن کاملاً آفلاین و بسیار سریع روی CPU با مصرف رم زیر ۵۰ مگابایت و بدون نیاز به کارت گرافیک است. این موتور به صورت هم‌زمان فایل زیرنویس (`.raw.srt`) و متن پاراگراف‌بندی‌شده (`.raw.txt`) تولید می‌کند.
- **دکمه «کپی برای AI ▾»**: خروجی متن یا زیرنویس را همراه با پرامپت تخصصی ویرایش فارسی (و با حفظ دقیق زمان‌بندی SRT و اعمال واژه‌نامه اختصاصی) در کلیپ‌بورد کپی می‌کند تا مستقیم در ChatGPT، Gemini، Claude یا DeepSeek پیست کنید.
- **پردازش دسته‌ای شبانه (Batch) با ایزوله‌سازی خطا**: می‌توانید چندین فایل صوتی و ویدیویی را هم‌زمان اضافه کنید و اگر یکی از فایل‌ها خراب باشد، برنامه آن را ثبت کرده و تبدیل بقیه فایل‌ها را بدون توقف ادامه می‌دهد.
- **امکانات حرفه‌ای و کاملاً اختیاری**: در صورت نیاز می‌توانید مدل‌های Whisper و Givia (موتور CTranslate2)، ویراستار محلی Gemma 3 و Gemma 4 (از طریق `llama-server`) یا کلیدهای API (مانند OpenRouter، DeepSeek، Ollama و LiteLLM) را همراه با پنجره مقایسه تغییرات (Diff Viewer) فعال کنید.
- **رابط کاربری دوزبانه و بدون ردیابی**: رابط کاربری با فونت فارسی وزیرمتن، ۴ پالت رنگی در دو حالت روشن و تیره طراحی شده و تمام تنظیمات به صورت محلی در `%LOCALAPPDATA%\MirzaBenevis\` ذخیره می‌شود.

## پیش‌نیازهای سخت‌افزاری

- **حالت پیش‌فرض (نسخه سبک TinyASR)**: هر پردازنده ۶۴ بیتی امروزی و حداقل ۴ گیگابایت رم کافی است و هیچ نیازی به کارت گرافیک نیست.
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

## اجرا از سورس و ساخت نسخه ویندوز (برای توسعه‌دهندگان)

برای اجرای مستقیم از سورس روی ویندوز ۱۰ یا ۱۱ (۶۴ بیتی) مراحل زیر را در محیط مجازی پایتون اجرا کنید:

&lt;/div&gt;

```powershell
# 1. Lean install (TinyASR + full UI, no Whisper/CUDA bloat)
pip install -r requirements-lean.txt

# 2. Download TinyASR Persian model pack (~38 MB) and build bin\tinyasr.dll
powershell -ExecutionPolicy Bypass -File scripts\setup_tinyasr.ps1

# 3. Place a Windows static ffmpeg.exe in .\bin\ and launch
python main.py
```

&lt;div dir=&quot;rtl&quot;&gt;

برای ساخت نسخه قابل حمل ویندوز (ZIP آماده اجرا) از اسکریپت بسته‌بندی زیر استفاده کنید:

&lt;/div&gt;

```powershell
# Lean standalone release (TinyASR + ffmpeg only — recommended for public release)
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant lean

# Full CPU or CUDA variants (adds optional Whisper + llama-server)
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cpu
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Variant cuda
```

&lt;div dir=&quot;rtl&quot;&gt;

## مجوز، منابع و ارتباط با ما

پروژه میرزا بنویس انشعابی (Fork) از [pyTranscriber](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fraryelcostasouza%2FpyTranscriber) اثر Raryel C. Souza است و تحت مجوز متن‌باز **GPL-3.0-or-later** منتشر می‌شود. جزئیات کامل مجوزها و کتابخانه‌های شخص ثالث (از جمله Telegram TinyASR، Silero VAD و فونت وزیرمتن) در فایل‌های `LICENSE` و `THIRD_PARTY_LICENSES.md` درج شده است.

برای دریافت آخرین به‌روزرسانی‌ها و آموزش‌ها، عضو کانال **[لایه‌های عمیق هوش مصنوعی در ایتا](https://eitaa.com/AIDEEP)** شوید.

&lt;/div&gt;

---

&lt;div id=&quot;english-overview&quot; dir=&quot;ltr&quot;&gt;

## English Overview

**MirzaBenevis (میرزا بنویس)** is an offline-first Persian (Farsi) speech-to-text and optional AI proofreading desktop app for **Windows 10/11 (x64)**, forked from [pyTranscriber](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fraryelcostasouza%2FpyTranscriber) (`GPL-3.0-or-later`).

- **Download Ready-to-Run Windows Build (~125 MB)**: Grab `MirzaBenevis-v0.7.6-win64-lean.zip` from the [Latest Release](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Faideephub%2FMirzaBenevis%2Freleases%2Flatest), unzip, and run `MirzaBenevis.exe` (no Python or GPU required; on first launch click **More info** -> **Run anyway** if Windows SmartScreen appears).
- **Bundled CPU-Native TinyASR (~38 MB)**: Fast Persian ASR (~46 MB RAM) powered by `tinyasr.dll`, Silero VAD, and `tinypar` automatic paragraphing — emits both `.raw.srt` subtitles and `.raw.txt` paragraphed text in one pass.
- **One-Click `Copy for AI ▾`**: Copies your `.txt` or timestamp-locked `.srt` transcript with a tailored Persian proofreading prompt and Custom Glossary for ChatGPT, Gemini, Claude, or DeepSeek.
- **Extensible Power Features (100% Optional)**: Add CTranslate2 Whisper/Givia models, local GGUF LLMs (`llama-server` + Gemma 3/4), or OpenAI-compatible APIs (OpenRouter, DeepSeek, Ollama, LiteLLM) with an editable side-by-side **Diff Viewer** and fault-isolated multi-file batch processing.

&lt;/div&gt;
