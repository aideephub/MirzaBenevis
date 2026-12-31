# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Complete English and Persian (Farsi) UI translation strings."""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "bismillah_header": {
        "en": "In the name of God",
        "fa": "بسم الله الرحمن الرحیم",
    },
    "app_title": {
        "en": "MirzaBenevis",
        "fa": "میرزا بنویس",
    },
    "app_subtitle": {
        "en": "Offline Persian Speech-to-Text & Proofreading Studio",
        "fa": "استودیوی آفلاین تبدیل گفتار به متن و ویرایش هوشمند فارسی",
    },
    "settings": {"en": "Settings", "fa": "تنظیمات"},
    "about": {"en": "About", "fa": "درباره"},
    "dark_mode_btn": {"en": "Dark", "fa": "تیره"},
    "light_mode_btn": {"en": "Light", "fa": "روشن"},
    "theme_tooltip": {"en": "Switch color theme", "fa": "تغییر رنگ تم"},
    "manage_models": {"en": "Manage Models...", "fa": "مدیریت مدل‌ها..."},
    "system_details_btn": {"en": "System & Speed Guide", "fa": "جزئیات سخت‌افزار و سرعت"},
    "system_details_title": {
        "en": "System Compatibility & Expected Speed",
        "fa": "سازگاری سیستم و سرعت مورد انتظار",
    },
    "col_asr_title": {
        "en": "1. Audio / Video & Transcription",
        "fa": "۱. فایل صوتی / ویدیویی و تبدیل گفتار",
    },
    "col_llm_title": {
        "en": "2. AI Proofreading & Glossary",
        "fa": "۲. ویراستار هوشمند (LLM) و واژه‌نامه",
    },
    "drop_hint": {
        "en": "Drop audio, video, or existing .srt / .txt files here — or click to browse",
        "fa": "فایل صوتی، ویدیویی یا زیرنویس/متن (.srt / .txt) را اینجا رها کنید یا کلیک کنید",
    },
    "drop_formats": {
        "en": "MP3, WAV, M4A, MP4, MKV, OGG, FLAC, WEBM, SRT, TXT",
        "fa": "MP3, WAV, M4A, MP4, MKV, OGG, FLAC, WEBM, SRT, TXT",
    },
    "add_files": {"en": "Add Files", "fa": "افزودن فایل"},
    "remove_selected": {"en": "Remove", "fa": "حذف"},
    "clear_all": {"en": "Clear", "fa": "پاک کردن"},
    "model_label": {"en": "Transcription Model (ASR)", "fa": "مدل تبدیل گفتار به متن (ASR)"},
    "llm_model_label": {"en": "Proofreading Model (LLM)", "fa": "مدل ویراستار متن (LLM)"},
    "input_lang_label": {"en": "Input Audio Language", "fa": "زبان گفتار ورودی"},
    "output_lang_label": {"en": "Output Text Language", "fa": "زبان متن خروجی"},
    "lang_auto": {"en": "Auto-detect", "fa": "تشخیص خودکار"},
    "lang_same": {"en": "Same as input", "fa": "هم‌زبان با ورودی"},
    "lang_fa": {"en": "Persian (فارسی)", "fa": "فارسی (Persian)"},
    "lang_en": {"en": "English", "fa": "انگلیسی (English)"},
    "lang_ar": {"en": "Arabic (العربية)", "fa": "عربی (Arabic)"},
    "lang_tr": {"en": "Turkish (Türkçe)", "fa": "ترکی (Turkish)"},
    "lang_de": {"en": "German (Deutsch)", "fa": "آلمانی (German)"},
    "lang_fr": {"en": "French (Français)", "fa": "فرانسوی (French)"},
    "glossary_label": {
        "en": "Custom Glossary / Proper Names (Optional)",
        "fa": "واژه‌نامه اختصاصی و اسامی خاص (اختیاری)",
    },
    "glossary_placeholder": {
        "en": "e.g., MirzaBenevis, Givia, PyQt5, DeepSeek (comma-separated)",
        "fa": "مثلاً: میرزا بنویس، گیویا، دیپ‌سیک، هوش مصنوعی (با ویرگول جدا کنید)",
    },
    "glossary_hint": {
        "en": "Used by the LLM proofreader, «Copy for AI», and optional Whisper models for exact spelling.",
        "fa": "در ویراستار LLM، «کپی برای AI» و مدل اختیاری Whisper (برای املای دقیق اسامی خاص) استفاده می‌شود.",
    },
    "proofread_existing_btn": {
        "en": "Proofread Existing SRT / TXT...",
        "fa": "ویرایش فایل SRT / TXT موجود...",
    },
    "proofread_now_btn": {
        "en": "Proofread / Format Now",
        "fa": "ویرایش و پاراگراف‌بندی همین خروجی",
    },
    "copy_text_btn": {"en": "Copy Text", "fa": "کپی متن"},
    "copied_ok": {
        "en": "Transcript copied to clipboard!",
        "fa": "متن خروجی در حافظه کپی شد!",
    },
    "copy_for_ai_btn": {"en": "Copy for AI ▾", "fa": "کپی برای AI ▾"},
    "copy_for_ai_tooltip": {
        "en": (
            "Copies the transcript with a structured Persian proofreading prompt ready to paste into "
            "external AI chats (ChatGPT, Gemini, Claude, DeepSeek, etc.).\n"
            "SRT mode strictly preserves timestamps and segment lengths."
        ),
        "fa": (
            "خروجی را همراه با یک پرامپت حرفه‌ای ویرایش فارسی در حافظه کپی می‌کند تا مستقیماً در "
            "چت‌بات‌های بیرونی (ChatGPT، Gemini، Claude، DeepSeek و...) پیست کنید.\n"
            "در حالت SRT، زمان‌بندی‌ها و طول هر بخش کاملاً حفظ می‌شود."
        ),
    },
    "copy_for_ai_txt_action": {
        "en": "Full Text + Edit Prompt (TXT)",
        "fa": "متن کامل + پرامپت ویرایش (TXT)",
    },
    "copy_for_ai_srt_action": {
        "en": "Subtitles + Edit Prompt (SRT)",
        "fa": "زیرنویس + پرامپت ویرایش (SRT)",
    },
    "copied_ai_txt_ok": {
        "en": "Full text + proofreading prompt copied — ready to paste into any AI chat!",
        "fa": "متن کامل + پرامپت ویرایش در حافظه کپی شد — آماده پیست در چت هوش مصنوعی!",
    },
    "copied_ai_srt_ok": {
        "en": "SRT subtitles + timestamp-safe prompt copied — ready to paste into any AI chat!",
        "fa": "زیرنویس SRT + پرامپت حفظ زمان‌بندی در حافظه کپی شد — آماده پیست در چت هوش مصنوعی!",
    },
    "copied_ai_long_tip": {
        "en": "Copied ({chars:,} chars) — for long recordings, pasting in 2–3 chunks works best in free web chats.",
        "fa": "کپی شد ({chars:,} کاراکتر) — برای فایل‌های طولانی، در چت‌بات‌های رایگان بهتر است متن را در ۲ تا ۳ بخش پیست کنید.",
    },
    "live_ticker_prefix": {"en": "Live:", "fa": "پخش زنده:"},
    "no_models_installed": {
        "en": "No transcription models installed yet — click Manage Models to download or import",
        "fa": "هنوز مدل تبدیل گفتاری نصب نشده — از «مدیریت مدل‌ها» دانلود یا به‌صورت دستی اضافه کنید",
    },
    "no_llms_installed_inline": {
        "en": "No proofreading LLM installed or API configured — open Manage Models or Settings",
        "fa": "هیچ مدل ویراستاری نصب نشده یا API تنظیم نشده — از «مدیریت مدل‌ها» یا «تنظیمات» اضافه کنید",
    },
    "correct_with_llm": {
        "en": "Proofread with LLM (fix misheard words & format paragraphs)",
        "fa": "ویرایش هوشمند با LLM (اصلاح کلمات اشتباه‌شنیده‌شده و پاراگراف‌بندی)",
    },
    "enable_thinking_label": {
        "en": "Allow model thinking / reasoning (slower — off by default)",
        "fa": "فعال‌سازی تفکر عمیق مدل / Thinking (کندتر — پیش‌فرض خاموش)",
    },
    "export_paragraphed_txt": {
        "en": "Also export paragraphed plain text (.txt) alongside default .srt",
        "fa": "همراه با خروجی متن پاراگراف‌بندی‌شده (.txt) در کنار فایل زیرنویس .srt",
    },
    "import_glossary_btn": {"en": "Import .txt...", "fa": "ورود از .txt..."},
    "reproofread_now_btn": {
        "en": "Re-Proofread / Format",
        "fa": "ویرایش مجدد / پاراگراف‌بندی",
    },
    "punctuation_pass_label": {
        "en": "Nuanced editorial pass (add missing periods, commas & punctuation marks)",
        "fa": "ویرایش نگارشی تکمیلی (افزودن نقطه، ویرگول و علائم سجاوندی جامانده)",
    },
    "deterministic_zwnj_label": {
        "en": "Rule-based Persian ZWNJ normalizer (experimental — off by default)",
        "fa": "اصلاح خودکار نیم‌فاصله با الگوریتم ثابت (آزمایشی — پیش‌فرض خاموش)",
    },
    "llm_offload_label": {"en": "LLM GPU Offload", "fa": "توزیع پردازش ویراستار (GPU / RAM)"},
    "offload_auto": {"en": "Auto (Full GPU if available)", "fa": "خودکار (تمام لایه‌ها روی GPU در صورت وجود)"},
    "offload_hybrid_75": {"en": "Hybrid — 75% GPU + 25% RAM", "fa": "ترکیبی — ۷۵٪ GPU و ۲۵٪ رم سیستم"},
    "offload_hybrid_50": {"en": "Hybrid — 50% GPU + 50% RAM", "fa": "ترکیبی — ۵۰٪ GPU و ۵۰٪ رم سیستم"},
    "offload_hybrid_25": {"en": "Hybrid — 25% GPU + 75% RAM", "fa": "ترکیبی — ۲۵٪ GPU و ۷۵٪ رم سیستم"},
    "offload_cpu": {"en": "CPU Only (System RAM)", "fa": "فقط پردازنده مرکزی (CPU / RAM)"},
    "initial_prompt_hint": {
        "en": "Short 1–2 sentence topic/style primer sent to Whisper only (unlike the Glossary, which enforces exact spelling in both Whisper and the LLM).",
        "fa": "یک تا دو جمله کوتاه درباره موضوع و سبک فایل (فقط برای راهنمایی Whisper؛ متفاوت از واژه‌نامه اسامی خاص).",
    },
    "diff_dir_auto": {"en": "Auto", "fa": "خودکار"},
    "diff_dir_rtl": {"en": "RTL", "fa": "راست‌به‌چپ"},
    "diff_dir_ltr": {"en": "LTR", "fa": "چپ‌به‌راست"},
    "include_timestamps": {
        "en": "Include timestamps (SRT) — uncheck for paragraphed plain text (.txt)",
        "fa": "خروجی زیرنویس با زمان‌بندی (SRT) — بدون تیک برای متن پاراگراف‌بندی‌شده (.txt)",
    },
    "start_btn": {"en": "Start Transcription", "fa": "شروع تبدیل به متن"},
    "start_proofread_btn": {"en": "Start Proofreading", "fa": "شروع ویرایش متن"},
    "cancel_btn": {"en": "Cancel", "fa": "لغو"},
    "cancelling": {"en": "Cancelling...", "fa": "در حال لغو..."},
    "ready": {"en": "Ready — 100% offline", "fa": "آماده — کاملاً آفلاین"},
    "open_output_folder": {"en": "Open Output Folder", "fa": "باز کردن پوشه خروجی"},
    "review_diff": {"en": "Review & Edit Diff", "fa": "بررسی و ویرایش تغییرات"},
    "done_status": {
        "en": "Finished! Saved transcripts to output folder.",
        "fa": "انجام شد! فایل‌های خروجی ذخیره شدند.",
    },
    "completed_files_label": {
        "en": "Completed Files:",
        "fa": "فایل‌های تکمیل‌شده:",
    },
    "batch_summary_fmt": {
        "en": "Batch complete: {ok} succeeded · {failed} failed",
        "fa": "پردازش دسته‌ای پایان یافت: {ok} موفق · {failed} ناموفق",
    },
    "file_failed_prefix": {
        "en": "Failed:",
        "fa": "خطا:",
    },
    "llm_stats_fmt": {
        "en": "LLM: {changed} corrected · {unchanged} unchanged · {fallback} kept raw",
        "fa": "ویراستار: {changed} اصلاح‌شده · {unchanged} بدون تغییر · {fallback} بازگشت به خام",
    },
    "no_files_error": {
        "en": "Please add at least one audio, video, or SRT/TXT file first.",
        "fa": "لطفاً ابتدا حداقل یک فایل صوتی، ویدیویی یا SRT/TXT انتخاب کنید.",
    },
    "no_model_error": {
        "en": "No transcription model is installed or selected. Open Manage Models to download or import one.",
        "fa": "هیچ مدل تبدیل گفتاری نصب یا انتخاب نشده است. از «مدیریت مدل‌ها» یک مدل دانلود یا اضافه کنید.",
    },
    "no_llm_error": {
        "en": "LLM proofreading is enabled, but no local LLM is installed and no API is configured. Open Manage Models to download Gemma 3/4, or uncheck LLM proofreading.",
        "fa": "ویرایش هوشمند فعال است اما هیچ مدل ویراستاری نصب نشده و API هم تنظیم نشده است. از «مدیریت مدل‌ها» مدل Gemma 3 یا Gemma 4 دانلود کنید یا تیک ویرایش را بردارید.",
    },
    "unexpected_error": {
        "en": "Something went wrong. Details were saved to the log file in Settings.",
        "fa": "خطایی رخ داد. جزئیات فنی در فایل گزارش (Logs) ذخیره شده است.",
    },
    # Model Manager
    "mm_title": {"en": "Model Manager", "fa": "مدیریت مدل‌ها"},
    "mm_asr_tab": {"en": "Transcription Models (ASR)", "fa": "مدل‌های تبدیل گفتار (ASR)"},
    "mm_llm_tab": {"en": "Proofreading LLMs (GGUF)", "fa": "مدل‌های ویراستار متن (LLM)"},
    "mm_manual_tab": {"en": "Manual Download & Folder Guide", "fa": "راهنمای دانلود دستی و پوشه‌ها"},
    "mm_show_in_main": {"en": "Show in main window", "fa": "نمایش در صفحه اصلی"},
    "mm_installed": {"en": "Installed", "fa": "نصب‌شده"},
    "mm_installed_manual": {"en": "Installed (Manual)", "fa": "نصب‌شده (دستی)"},
    "mm_not_installed": {"en": "Not installed", "fa": "نصب‌نشده"},
    "mm_corrupt": {"en": "Incomplete / Corrupt", "fa": "ناقص / خراب"},
    "mm_update": {"en": "Update available", "fa": "به‌روزرسانی موجود"},
    "mm_download": {"en": "Download", "fa": "دانلود"},
    "mm_retry": {"en": "Resume / Retry", "fa": "ادامه / تلاش مجدد"},
    "mm_delete": {"en": "Delete", "fa": "حذف"},
    "mm_rescan": {"en": "Rescan Folders", "fa": "اسکن مجدد پوشه‌ها"},
    "mm_open_models_dir": {"en": "Open Models Folder", "fa": "باز کردن پوشه مدل‌ها"},
    "mm_import_ct2": {"en": "Import Local CT2 Folder from Disk...", "fa": "افزودن پوشه مدل گفتار محلی (CT2) از سیستم..."},
    "mm_import_gguf": {"en": "Import Local GGUF File from Disk...", "fa": "افزودن فایل مدل ویراستار محلی (GGUF) از سیستم..."},
    "mm_custom_models_title": {"en": "Imported Local Models", "fa": "مدل‌های افزوده‌شده از سیستم"},
    "mm_license_confirm_title": {"en": "Confirm Model License", "fa": "تأیید مجوز (لایسنس) مدل"},
    "mm_license_confirm_body": {
        "en": "Model: {name}\nSize: ~{size:.2f} GB\nLicense: {license}\nSource: {repo}\n\nProceed with resumable download from Hugging Face?",
        "fa": "مدل: {name}\nحجم تقریبی: {size:.2f} گیگابایت\nمجوز (License): {license}\nمنبع: {repo}\n\nآیا دانلود با قابلیت ادامه خودکار از Hugging Face آغاز شود؟",
    },
    "mm_delete_confirm": {
        "en": "Delete {name} from disk? You can download it again later.",
        "fa": "آیا مدل «{name}» از حافظه حذف شود؟ هر زمان بخواهید می‌توانید دوباره آن را دانلود کنید.",
    },
    "mm_specs_fmt": {
        "en": "Disk: {disk:.2f} GB · Est. VRAM: {vram:.1f} GB · RAM: {ram:.1f} GB · License: {lic}",
        "fa": "حجم: {disk:.2f} گیگابایت · VRAM پیشنهادی: {vram:.1f} گیگابایت · رم: {ram:.1f} گیگابایت · مجوز: {lic}",
    },
    "mm_online_warning": {
        "en": "Online — sends audio to Google servers (off by default)",
        "fa": "آنلاین — صدا را به سرورهای گوگل ارسال می‌کند (پیش‌فرض خاموش)",
    },
    "mm_enable_online": {
        "en": "Enable Online (sends audio to Google) & show in main window",
        "fa": "فعال‌سازی موتور آنلاین گوگل و نمایش در صفحه اصلی",
    },
    # Settings
    "settings_title": {"en": "Settings", "fa": "تنظیمات"},
    "ui_language_label": {"en": "Interface Language", "fa": "زبان رابط کاربری"},
    "output_folder_label": {"en": "Output Folder", "fa": "پوشه ذخیره خروجی‌ها"},
    "models_folder_label": {"en": "Models Storage Folder", "fa": "پوشه ذخیره مدل‌ها"},
    "browse": {"en": "Browse...", "fa": "انتخاب..."},
    "active_llm_label": {"en": "Active Proofreading LLM", "fa": "مدل ویراستار فعال"},
    "llm_behavior_title": {"en": "Proofreading Behavior", "fa": "رفتار ویراستار هوشمند"},
    "only_uncertain_label": {
        "en": "Only proofread low-confidence words (reduces over-correction, faster)",
        "fa": "فقط اصلاح کلمات کم‌اطمینان تشخیص گفتار (کاهش خطای ویرایش اضافه و سرعت بیشتر)",
    },
    "uncertain_threshold_label": {
        "en": "Word confidence threshold (0.40 – 0.95)",
        "fa": "آستانه اطمینان کلمه (۰.۴۰ تا ۰.۹۵)",
    },
    "paragraph_plain_label": {
        "en": "Format plain text (.txt) into clean Persian paragraphs",
        "fa": "پاراگراف‌بندی خودکار متن ساده (.txt) در حالت بدون زمان‌بندی",
    },
    "retry_on_reject_label": {
        "en": "Auto-retry rejected segments once with feedback (reduces raw fallbacks)",
        "fa": "تلاش مجدد هدفمند (۱ بار) در صورت رد شدن اصلاح (کاهش بازگشت به متن خام)",
    },
    "api_section_title": {
        "en": "External / Local API Proofreaders (OpenRouter, DeepSeek, Ollama, LiteLLM, Custom)",
        "fa": "ویراستارهای API (OpenRouter، DeepSeek، Ollama، LiteLLM و دلخواه)",
    },
    "api_enable_label": {
        "en": "Enable API proofreaders (saved profiles appear in main window dropdown)",
        "fa": "فعال‌سازی ویراستارهای API (پروفایل‌های ذخیره‌شده در منوی صفحه اصلی نمایش داده می‌شوند)",
    },
    "api_saved_profile_label": {"en": "Saved Profiles", "fa": "پروفایل‌های ذخیره‌شده"},
    "api_new_profile_item": {"en": "+ Add New API Profile...", "fa": "+ افزودن پروفایل API جدید..."},
    "api_profile_name_label": {"en": "Profile Name", "fa": "نام پروفایل"},
    "api_profile_name_placeholder": {
        "en": "e.g., OpenRouter DeepSeek, Local Ollama, My Proxy",
        "fa": "مثلاً: OpenRouter دیپ‌سیک، Ollama محلی، پروکسی شخصی",
    },
    "api_preset_label": {"en": "Provider Preset", "fa": "تنظیم آماده سرویس‌دهنده"},
    "api_base_url_label": {"en": "Base URL", "fa": "آدرس پایه (Base URL)"},
    "api_key_label": {"en": "API Key (leave empty for local Ollama)", "fa": "کلید API (برای Ollama محلی خالی بگذارید)"},
    "api_model_label": {"en": "Model Name", "fa": "نام مدل (Model Name)"},
    "api_fetch_models_btn": {"en": "Fetch Models", "fa": "دریافت زنده لیست مدل‌ها"},
    "api_model_filter_placeholder": {
        "en": "Filter models (e.g., deepseek free, gemma 12b)...",
        "fa": "جستجو در مدل‌ها (مثلاً deepseek free یا gemma 12b)...",
    },
    "api_fetching_models": {"en": "Fetching live model list...", "fa": "در حال دریافت زنده لیست مدل‌ها..."},
    "api_fetch_ok_fmt": {
        "en": "✓ Loaded {count} live models ({ms} ms)",
        "fa": "✓ {count} مدل به‌صورت زنده دریافت شد ({ms} میلی‌ثانیه)",
    },
    "api_fetch_err_fmt": {
        "en": "✗ Model fetch failed: {err}",
        "fa": "✗ خطا در دریافت لیست مدل‌ها: {err}",
    },
    "api_test_conn_btn": {"en": "Test Connection", "fa": "تست اتصال"},
    "api_testing_conn": {"en": "Testing API connection & model...", "fa": "در حال تست اتصال و پاسخ مدل..."},
    "api_test_ok_fmt": {
        "en": "✓ Connected ({ms} ms · {tokens} tok)",
        "fa": "✓ اتصال برقرار شد ({ms} میلی‌ثانیه · {tokens} توکن)",
    },
    "api_test_err_fmt": {
        "en": "✗ Connection failed ({ms} ms): {err}",
        "fa": "✗ خطا در اتصال ({ms} میلی‌ثانیه): {err}",
    },
    "api_save_profile_btn": {"en": "Save / Update Profile", "fa": "ذخیره / به‌روزرسانی پروفایل"},
    "api_delete_profile_btn": {"en": "Delete Profile", "fa": "حذف پروفایل"},
    "api_profile_saved_fmt": {
        "en": "✓ Profile «{name}» saved (will appear in main window dropdown).",
        "fa": "✓ پروفایل «{name}» ذخیره شد (در منوی صفحه اصلی نمایش داده می‌شود).",
    },
    "api_profile_deleted": {"en": "Profile removed.", "fa": "پروفایل حذف شد."},
    "api_profile_missing_fields": {
        "en": "Please enter Base URL and Model Name first.",
        "fa": "لطفاً ابتدا آدرس پایه (Base URL) و نام مدل را وارد کنید.",
    },
    "api_tokens_speed_fmt": {
        "en": "{tokens:,} tok · {tps:.1f} tok/s",
        "fa": "{tokens:,} توکن · {tps:.1f} توکن/ثانیه",
    },
    "api_tokens_only_fmt": {
        "en": "{tokens:,} tok",
        "fa": "{tokens:,} توکن",
    },
    "advanced_toggle_show": {"en": "▸ Advanced Settings", "fa": "◂ تنظیمات پیشرفته"},
    "advanced_toggle_hide": {"en": "▾ Advanced Settings", "fa": "▾ تنظیمات پیشرفته"},
    "initial_prompt_label": {
        "en": "Initial Prompt / Context (topic style)",
        "fa": "متن راهنما / زمینه (موضوع و سبک گفتار)",
    },
    "vad_filter_label": {
        "en": "Enable Silero VAD (reduces hallucinations on silence)",
        "fa": "فعال‌سازی فیلتر سکوت Silero VAD (جلوگیری از توهم در سکوت)",
    },
    "device_pref_label": {"en": "Compute Device", "fa": "سخت‌افزار پردازش"},
    "device_auto": {"en": "Auto (NVIDIA GPU if available, else CPU)", "fa": "خودکار (گرافیک NVIDIA در صورت وجود، وگرنه CPU)"},
    "device_cuda": {"en": "NVIDIA GPU (CUDA)", "fa": "کارت گرافیک NVIDIA (CUDA)"},
    "device_cpu": {"en": "CPU Only", "fa": "فقط پردازنده مرکزی (CPU)"},
    "bom_label": {
        "en": "Write UTF-8 BOM (recommended for Windows media players)",
        "fa": "ذخیره با UTF-8 BOM (پیشنهادی برای پخش‌کننده‌های ویندوز)",
    },
    "guard_min_ratio": {"en": "LLM min length ratio", "fa": "حداقل نسبت طول متن ویراستار"},
    "guard_max_ratio": {"en": "LLM max length ratio", "fa": "حداکثر نسبت طول متن ویراستار"},
    "guard_edit_ratio": {"en": "LLM max word edit ratio", "fa": "حداکثر تغییر کلمات مجاز"},
    "open_logs": {"en": "Open Logs Folder", "fa": "باز کردن پوشه گزارش‌ها (Logs)"},
    "save_btn": {"en": "Save", "fa": "ذخیره"},
    "close_btn": {"en": "Close", "fa": "بستن"},
    # Guided First-Run Setup Wizard
    "first_run_title": {
        "en": "Welcome to MirzaBenevis — Quick Setup",
        "fa": "به میرزا بنویس خوش آمدید — راه‌اندازی سریع",
    },
    "first_run_desc": {
        "en": "MirzaBenevis runs 100% offline on your PC. Review your detected hardware and choose what to download now (you can always add or remove models later):",
        "fa": "میرزا بنویس کاملاً آفلاین روی سیستم شما اجرا می‌شود. مشخصات سیستم خود را ببینید و مدل‌های مورد نیاز برای شروع را انتخاب کنید (هر زمان بخواهید می‌توانید مدل‌ها را اضافه یا حذف کنید):",
    },
    "first_run_speed_caveat": {
        "en": "Note: Speed estimates are approximate and depend on audio length, GPU driver, and model size.",
        "fa": "توجه: برآوردهای سرعت تقریبی هستند و به طول فایل، درایور گرافیک و اندازه مدل بستگی دارند.",
    },
    "first_run_required_title": {
        "en": "Required Minimum (Speech-to-Text Engine)",
        "fa": "حداقل مورد نیاز (موتور تبدیل گفتار به متن)",
    },
    "first_run_runtime_title": {
        "en": "Local Runtime Check (ffmpeg & llama-server)",
        "fa": "بررسی ابزارهای محلی (ffmpeg و llama-server)",
    },
    "first_run_optional_llm_title": {
        "en": "Optional: Local AI Proofreader (can be skipped or downloaded later)",
        "fa": "اختیاری: مدل ویراستار هوشمند محلی (می‌توانید فعلاً رد کنید و بعداً دانلود کنید)",
    },
    "first_run_no_llm": {
        "en": "Skip for now (0.00 GB — download later or use API)",
        "fa": "فعلاً دانلود نکن (۰ گیگابایت — بعداً دانلود یا از API استفاده می‌کنم)",
    },
    "first_run_total_fmt": {
        "en": "Total download size: ~{gb:.2f} GB",
        "fa": "حجم کل دانلود انتخابی: حدود {gb:.2f} گیگابایت",
    },
    "first_run_vpn_tip": {
        "en": "Connection tip: Downloads support automatic resume. If Hugging Face is slow or disconnected, toggle your VPN on/off and click «Resume / Retry» — your partial download is safely kept.",
        "fa": "نکته اتصال: دانلودها قابلیت ادامه خودکار (Resume) دارند. اگر دانلود از Hugging Face کند یا قطع شد، VPN خود را روشن/خاموش کنید و روی «ادامه / تلاش مجدد» بزنید؛ بخش دانلودشده حفظ می‌شود.",
    },
    "first_run_download_btn": {
        "en": "Download Selected (~{gb:.2f} GB)",
        "fa": "دانلود موارد انتخاب‌شده (~{gb:.2f} GB)",
    },
    "first_run_skip_btn": {"en": "Skip / Add Models Manually Later", "fa": "فعلاً رد شدن (یا افزودن دستی بعداً)"},
    # Diff Viewer
    "diff_title": {
        "en": "Review & Edit Transcript Diff",
        "fa": "بررسی و ویرایش تفاوت متن خام و اصلاح‌شده",
    },
    "diff_raw_col": {"en": "Raw ASR Transcript", "fa": "متن خام اولیه"},
    "diff_corrected_col": {"en": "Corrected (Editable)", "fa": "متن اصلاح‌شده (قابل ویرایش)"},
    "diff_use_raw": {"en": "Use Raw", "fa": "بازگشت به خام"},
    "diff_save_btn": {"en": "Save Edits to File", "fa": "ذخیره ویرایش‌ها در فایل"},
    "diff_saved_ok": {
        "en": "Updated corrected transcript saved (timestamps preserved).",
        "fa": "تغییرات شما با حفظ دقیق زمان‌بندی ذخیره شد.",
    },
    "diff_regen_txt_title": {
        "en": "Re-run Punctuation & Paragraphing?",
        "fa": "بازسازی متن پاراگراف‌بندی‌شده (.txt)؟",
    },
    "diff_regen_txt_body": {
        "en": "You edited {count} segment(s). Would you like the LLM to re-run Pass 2 (punctuation & paragraphing) on your updated transcript?",
        "fa": "شما {count} بخش را ویرایش کردید. آیا می‌خواهید ویراستار مرحله دوم (نشانه‌گذاری و پاراگراف‌بندی متن ساده .txt) را دوباره روی متن جدید اجرا کند؟",
    },
    # About
    "about_title": {"en": "About MirzaBenevis", "fa": "درباره میرزا بنویس"},
    "about_body": {
        "en": (
            "<h3>MirzaBenevis (میرزا بنویس) v{version}</h3>"
            "<p>An offline-first Persian speech-to-text & proofreading desktop application for Windows.</p>"
            "<p><b>Community & Updates:</b> <a href='{channel_url}'>{channel_name} (eitaa.com/AIDEEP)</a></p>"
            "<p><b>License:</b> GNU General Public License v3.0 (GPL-3.0)</p>"
            "<p><b>Upstream Attribution:</b> Forked from <a href='{upstream_url}'>pyTranscriber</a> "
            "by {upstream_author} (GPL v3).</p>"
        ),
        "fa": (
            "<h3>میرزا بنویس (MirzaBenevis) نسخه {version}</h3>"
            "<p>نرم‌افزار دسکتاپ آفلاین برای تبدیل گفتار فارسی به متن و زیرنویس همراه با ویراستار هوشمند محلی.</p>"
            "<p><b>کانال و ارتباط با ما:</b> <a href='{channel_url}'>{channel_name} (eitaa.com/AIDEEP)</a></p>"
            "<p><b>مجوز انتشار:</b> GNU General Public License v3.0 (GPL-3.0)</p>"
            "<p><b>بر پایه پروژه متن‌باز:</b> <a href='{upstream_url}'>pyTranscriber</a> "
            "اثر {upstream_author} (GPL v3).</p>"
        ),
    },
}


class Translator:
    """Simple, zero-compile bilingual translator supporting instant EN/FA switching."""

    def __init__(self, lang: str = "fa") -> None:
        self.lang = lang if lang in ("fa", "en") else "fa"

    @property
    def is_rtl(self) -> bool:
        return self.lang == "fa"

    def set_language(self, lang: str) -> None:
        self.lang = lang if lang in ("fa", "en") else "fa"

    def t(self, key: str, **kwargs) -> str:
        entry = STRINGS.get(key)
        if not entry:
            return key
        text = entry.get(self.lang) or entry.get("en") or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except Exception:
                return text
        return text
