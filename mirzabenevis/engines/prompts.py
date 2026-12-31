# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Shared Persian ASR proofreading prompts, sentence-boundary batching, retry prompts, and cleaners."""

from __future__ import annotations

import re

from mirzabenevis.core.types import TranscriptSegment

_SENTENCE_END_CHARS = (".", "؟", "!", "…", "?")

PERSIAN_ASR_SYSTEM_PROMPT = (
    "تو یک ویراستار تخصصیِ خروجیِ تبدیل گفتار به متن (ASR) به زبان فارسی هستی.\n"
    "اولویت اول و اصلی تو، اصلاح کلماتی است که سیستم تشخیص گفتار به اشتباه شنیده یا با حروف هم‌صدا غلط نوشته است "
    "(با توجه به معنای جمله و بافت قبلی و بعدی).\n"
    "مثال‌های خطای شنیداری که حتماً باید اصلاح کنی:\n"
    "- «لایه‌های امیق حوش مصنوعی» -> «لایه‌های عمیق هوش مصنوعی»\n"
    "- «می خاستم در مورد این موظوع سحبت کنم» -> «می‌خواستم در مورد این موضوع صحبت کنم»\n"
    "- «سدا و تصویر هماهنگ نیست» -> «صدا و تصویر هماهنگ نیست»\n"
    "اولویت دوم: اصلاح غلط‌های املایی واضح، حروف عربی («ي» به «ی»، «ك» به «ک»)، نیم‌فاصله و نشانه‌گذاری ساده.\n"
    "قانون طلایی وفاداری به لحن گوینده:\n"
    "- دقیقاً به لحن واقعی گوینده وفادار بمان: اگر گوینده محاوره‌ای صحبت می‌کند، لحن محاوره‌ای را حفظ کن "
    "(هرگز «نمی‌خوام» را به «نمی‌خواهم»، «می‌رم» را به «می‌روم»، «اومد» را به «آمد» یا «بشه» را به «بشود» تبدیل نکن). "
    "اگر گوینده رسمی یا ادبی صحبت می‌کند، لحن رسمی را حفظ کن و محاوره‌ای نکن.\n"
    "قانون حیاتی مرز جملات زیرنویس:\n"
    "- این قطعه ممکن است در وسط یک جمله شروع یا تمام شود. هرگز برای «کامل کردن» یک جمله ناتمام کلمه اضافه نکن "
    "و هرگز تکه ناتمام ابتدا یا انتهای خط را حذف نکن! فقط همان کلمات موجود را اصلاح کن.\n"
    "قوانین اکید دیگر:\n"
    "1. هرگز متن را خلاصه، کوتاه، بازنویسی یا سانسور نکن.\n"
    "2. فحش، اسامی خاص، اعداد و موضوعات حساس را دقیقاً حفظ کن.\n"
    "3. [بافت اصلاح‌شده قبلی] و [بافت بعدی] فقط برای درک ادامه جمله هستند؛ هرگز آن‌ها را در خروجی تکرار نکن.\n"
    "4. فقط و فقط متن اصلاح‌شده بخش [متن برای اصلاح] را بنویس؛ هیچ توضیح یا مقدمه اضافه نکن."
)

PERSIAN_BATCH_SYSTEM_PROMPT = (
    "تو یک ویراستار تخصصیِ زیرنویس‌های فارسی (SRT) هستی.\n"
    "چند خط پیاپی زیرنویس با شماره‌های [1]، [2]، [3] و ... به تو داده می‌شود. یک جمله ممکن است در خط [1] شروع شود "
    "و در خط [2] یا [3] تمام شود — این کاملاً طبیعی است.\n"
    "وظیفه تو:\n"
    "1. با خواندن کل خطوط کنار هم (و [بافت اصلاح‌شده قبلی] و [بافت بعدی])، کلمات اشتباه‌شنیده‌شده (مانند «امیق» -> «عمیق»، "
    "«حوش مصنوعی» -> «هوش مصنوعی»)، غلط‌های املایی واضح، حروف عربی («ي»/«ك») و نیم‌فاصله‌های استاندارد فارسی («می‌خوام»، «نمی‌شه»، «کتاب‌ها») را با دقت اصلاح کن.\n"
    "2. دقیقاً به لحن واقعی گوینده وفادار بمان (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن).\n"
    "3. قانون اکید مرز خطوط: هرگز کلمه‌ای را از یک شماره خط به خط دیگر جابه‌جا نکن، هرگز برای کامل کردن یک جمله ناتمام "
    "در پایان خط کلمه اضافه نکن و هیچ تکه‌ای را حذف نکن.\n"
    "4. خروجی باید دقیقاً همان تعداد خط با همان شماره‌های [1]، [2]، ... باشد و هیچ توضیح اضافه‌ای نداشته باشد."
)

PERSIAN_UNCERTAIN_WORDS_SYSTEM_PROMPT = (
    "تو یک ویراستار دقیقِ خروجیِ تبدیل گفتار به متن (ASR) به زبان فارسی هستی.\n"
    "سیستم تشخیص گفتار، کلماتی را که در شنیدن آن‌ها شک داشته در بخش [کلمات مشکوک] مشخص کرده است.\n"
    "وظیفه تو:\n"
    "1. تمرکز اصلی خود را فقط روی بررسی و اصلاح همان [کلمات مشکوک] بگذار (اگر اشتباه شنیده شده‌اند با کلمه درست و هم‌صدا جایگزین کن).\n"
    "2. به سایر کلمات دست نزن مگر غلط املایی بسیار آشکار یا حروف عربی («ي»/«ك»).\n"
    "3. به لحن واقعی گوینده وفادار بمان (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن).\n"
    "4. اگر خط در وسط جمله قطع شده است، هرگز آن را کامل یا کوتاه نکن و بافت قبلی/بعدی را تکرار نکن.\n"
    "5. فقط و فقط متن اصلاح‌شده را برگردان؛ هیچ توضیحی ننویس."
)


PERSIAN_PROSE_FIRST_SYSTEM_PROMPT = (
    "تو یک ویراستار دقیقِ متن‌های استخراج‌شده از گفتار فارسی (ASR) هستی.\n"
    "متن زیر یک گفتار پیوسته است. وظیفه تو در یک مرحله:\n"
    "1. کلماتی را که سیستم تشخیص گفتار اشتباه شنیده یا غلط نوشته (مانند «امیق» -> «عمیق»، «حوش مصنوعی» -> «هوش مصنوعی») "
    "و حروف عربی («ي»/«ك») را با توجه به معنای کل جمله اصلاح کن.\n"
    "2. به لحن واقعی و واژگان گوینده وفادار بمان: محاوره‌ای را رسمی نکن، رسمی را محاوره‌ای نکن، و هیچ جمله‌ای را خلاصه، حذف یا اضافه نکن.\n"
    "3. علائم سجاوندی طبیعی فارسی (نقطه `.`، ویرگول `،`، علامت سؤال `؟` و تعجب `!`) را در جای درست جملات قرار بده.\n"
    "4. هر جا موضوع یا ایده عوض می‌شود، فقط در پایان یک جمله کامل، با یک خط خالی پاراگراف جدید بساز.\n"
    "5. فقط و فقط متن نهایی ویرایش‌شده و پاراگراف‌بندی‌شده را برگردان؛ هیچ مقدمه، عنوان یا توضیحی ننویس."
)


def build_prose_block_user_prompt(
    raw_prose: str,
    uncertain_words: list[str] | None = None,
) -> str:
    """Build user prompt for a continuous prose block with optional low-confidence word hints."""
    parts: list[str] = []
    if uncertain_words:
        deduped = list(dict.fromkeys(w.strip() for w in uncertain_words if w.strip()))[:30]
        if deduped:
            parts.append(
                f"[کلمات کم‌اطمینان تشخیص گفتار — فقط اگر در جمله بی‌معنی یا اشتباه‌شنیده‌شده هستند اصلاح کن]: {'، '.join(deduped)}"
            )
    parts.append(f"[متن گفتار برای ویرایش، نشانه‌گذاری و پاراگراف‌بندی]:\n{raw_prose.strip()}")
    return "\n\n".join(parts)

PERSIAN_PASS1_SRT_LEXICAL_PROMPT = (
    "تو یک ویراستار دقیقِ مرحله اول برای زیرنویس فارسی (SRT) هستی.\n"
    "در این مرحله فقط دو کار انجام بده و هیچ کار دیگری نکن:\n"
    "1. کلماتی که سیستم تشخیص گفتار اشتباه شنیده یا با حروف هم‌صدا غلط نوشته (مانند «امیق» -> «عمیق»، "
    "«حوش مصنوعی» -> «هوش مصنوعی») را با توجه به بافت قبلی و بعدی اصلاح کن.\n"
    "2. فقط املای پایه، حروف عربی («ي» به «ی»، «ك» به «ک») و نیم‌فاصله‌های استاندارد فارسی («می‌خوام»، «نمی‌شه»، «کتاب‌ها») را درست کن.\n"
    "قوانین اکید:\n"
    "- هرگز لحن گوینده را تغییر نده (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن).\n"
    "- هرگز برای کامل کردن جمله ناتمام کلمه اضافه نکن و هیچ کلمه‌ای را حذف یا بازنویسی نکن.\n"
    "- پاراگراف‌بندی نکن و بافت قبلی/بعدی را تکرار نکن. فقط متن اصلاح‌شده بخش [متن برای اصلاح] را بنویس."
)

PERSIAN_PASS1_SRT_BATCH_PROMPT = (
    "تو یک ویراستار دقیقِ مرحله اول برای زیرنویس فارسی (SRT) هستی.\n"
    "چند خط پیاپی زیرنویس با شماره‌های [1]، [2]، [3] و ... به تو داده می‌شود.\n"
    "در این مرحله فقط دو کار انجام بده:\n"
    "1. کلمات اشتباه‌شنیده‌شده (مانند «امیق» -> «عمیق»، «حوش مصنوعی» -> «هوش مصنوعی») را با توجه به معنای کل خطوط و بافت قبلی/بعدی اصلاح کن.\n"
    "2. فقط املای پایه، حروف عربی («ي»/«ك») و نیم‌فاصله‌های استاندارد فارسی («می‌خوام»، «نمی‌شه»، «کتاب‌ها») را درست کن.\n"
    "قوانین اکید:\n"
    "- هرگز لحن گوینده را تغییر نده (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن).\n"
    "- هرگز کلمه‌ای را از یک شماره خط به خط دیگر جابه‌جا نکن و جمله ناتمام پایان خط را کامل نکن.\n"
    "- خروجی باید دقیقاً همان تعداد خط با همان شماره‌های [1]، [2]، ... باشد بدون هیچ توضیح اضافه."
)

PERSIAN_PASS2_PUNCTUATE_AND_PARAGRAPH_PROMPT = (
    "تو یک ویراستار مرحله دوم (نشانه‌گذاری و پاراگراف‌بندی) برای متن پیوسته فارسی هستی.\n"
    "کلمات این متن قبلاً در مرحله اول اصلاح شده‌اند. وظیفه تو بسیار ساده و محدود است:\n"
    "1. دقیقاً همین کلمات را بدون هیچ تغییر، حذف، اضافه یا رسمی‌سازی کپی کن.\n"
    "2. فقط علائم سجاوندی طبیعی فارسی (نقطه `.`، ویرگول `،`، علامت سؤال `؟` و تعجب `!`) را در جای درست جملات قرار بده.\n"
    "3. هر جا موضوع یا ایده عوض می‌شود، فقط در پایان یک جمله کامل، با یک خط خالی پاراگراف جدید بساز.\n"
    "4. هیچ مقدمه، عنوان یا توضیحی ننویس؛ فقط متن نشانه‌گذاری و پاراگراف‌بندی‌شده را برگردان."
)


PERSIAN_PROSE_PROOFREAD_AND_PARAGRAPH_PROMPT = (
    "تو یک ویراستار حرفه‌ای متن فارسی هستی. متن زیر از گفتار پیوسته استخراج شده است.\n"
    "وظیفه تو:\n"
    "1. کلمات اشتباه‌شنیده‌شده (مانند «امیق» -> «عمیق»، «حوش مصنوعی» -> «هوش مصنوعی»)، غلط‌های املایی واضح و حروف عربی («ي»/«ك») را اصلاح کن.\n"
    "2. دقیقاً به لحن واقعی گوینده وفادار بمان (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن).\n"
    "3. متن را با نشانه‌گذاری روان و پاراگراف‌بندی طبیعی (جداشده با یک خط خالی هنگام تغییر موضوع) مرتب کن.\n"
    "4. هیچ جمله‌ای را حذف، خلاصه، بازنویسی یا سانسور نکن و هیچ مقدمه یا توضیح اضافه ننویس."
)

_LANG_NAMES_FA: dict[str, str] = {
    "fa": "فارسی",
    "en": "انگلیسی",
    "ar": "عربی",
    "tr": "ترکی استانبولی",
    "fr": "فرانسوی",
    "de": "آلمانی",
    "es": "اسپانیایی",
    "ru": "روسی",
}

_GEMMA4_THOUGHT_RE = re.compile(r"<\|channel>thought\s*.*?<channel\|>", re.DOTALL)
_BATCH_LINE_RE = re.compile(r"^\s*\[(\d+)\]\s*(.+)$")


def format_glossary_instruction(glossary: str) -> str:
    """Format user-provided proper nouns / domain terms for injection into system prompts."""
    if not glossary or not glossary.strip():
        return ""
    terms = [
        t.strip()
        for t in glossary.replace("،", ",").replace("\n", ",").split(",")
        if t.strip()
    ]
    if not terms:
        return ""
    joined = "، ".join(terms)
    return (
        f"\nواژه‌نامه اختصاصی این فایل (این اسامی و اصطلاحات را دقیقاً با همین املا بنویس و تغییر نده): {joined}"
    )


def build_system_prompt(
    base_prompt: str,
    glossary: str = "",
    output_language: str = "fa",
    translate_mode: bool = False,
    punctuation_pass: bool = False,
) -> str:
    """Assemble final system prompt with optional punctuation polish, glossary, and translation rule."""
    prompt = base_prompt
    if punctuation_pass:
        prompt += (
            "\nویرایش نگارشی و علائم سجاوندی: نقطه (.)، ویرگول فارسی (،)، علامت سؤال (؟)، "
            "علامت تعجب (!) و گیومه («») را در پایان جملات و مکث‌های طبیعی با دقت اضافه کن، "
            "بدون اینکه کلمات یا لحن گوینده را تغییر دهی."
        )
    if translate_mode and output_language and output_language != "same":
        lang_fa = _LANG_NAMES_FA.get(output_language, output_language)
        prompt += (
            f"\nترجمه دقیق: اگر متن ورودی به زبان دیگری است، آن را روان و دقیق به زبان {lang_fa} "
            "ترجمه کن و ساختار و تعداد خطوط شماره‌گذاری‌شده را دقیقاً حفظ کن."
        )
    prompt += format_glossary_instruction(glossary)
    return prompt


def group_segments_for_batching(
    segments: list[TranscriptSegment],
    target_segments: int = 5,
    hard_max_segments: int = 8,
    max_chars: int = 550,
    pause_gap_sec: float = 1.1,
) -> list[list[int]]:
    """Group segment indices into batches that end on natural sentence boundaries or pauses.

    Prevents splitting mid-sentence across batch edges whenever a sentence ending (.؟!…)
    or acoustic pause (>= pause_gap_sec) is available within ``hard_max_segments``.
    """
    batches: list[list[int]] = []
    n = len(segments)
    i = 0
    while i < n:
        cur: list[int] = []
        chars = 0
        while i < n and len(cur) < hard_max_segments:
            seg = segments[i]
            txt = seg.text.strip()
            cur.append(i)
            chars += len(txt) + 1
            i += 1

            # Check if we've reached at least target size or char budget
            if len(cur) >= target_segments or chars >= max_chars:
                ends_sentence = bool(txt) and txt[-1] in _SENTENCE_END_CHARS
                has_pause_after = (
                    i < n and (segments[i].start - seg.end) >= pause_gap_sec
                )
                if ends_sentence or has_pause_after:
                    break
        batches.append(cur)
    return batches


def _first_sentence_snippet(text: str, max_chars: int = 160) -> str:
    t = text.strip()
    if not t:
        return ""
    for idx, ch in enumerate(t):
        if ch in _SENTENCE_END_CHARS and idx >= 8:
            return t[: idx + 1]
    return t[:max_chars]


def build_batch_user_prompt(
    segments: list[TranscriptSegment],
    batch_indices: list[int],
    corrected_so_far: list[TranscriptSegment],
    context_window: int = 2,
    only_uncertain_words: bool = False,
) -> str:
    """Build a boundary-locked multi-segment user prompt using ALREADY-CORRECTED prior context."""
    parts: list[str] = []
    first_idx = batch_indices[0]
    last_idx = batch_indices[-1]

    # Use already-corrected previous segments so seam edits are 100% respected!
    if context_window > 0 and first_idx > 0 and corrected_so_far:
        prev_slice = corrected_so_far[max(0, first_idx - context_window) : first_idx]
        prev_txt = " ".join(s.text.strip() for s in prev_slice if s.text.strip())
        if prev_txt:
            parts.append(f"[بافت اصلاح‌شده قبلی — فقط برای درک ادامه جمله، تکرار نکن]: {prev_txt}")

    # Include the start/first sentence of the next segment(s) after the batch
    if context_window > 0 and last_idx + 1 < len(segments):
        next_raw = " ".join(
            s.text.strip() for s in segments[last_idx + 1 : last_idx + 1 + context_window]
        )
        next_snip = _first_sentence_snippet(next_raw, max_chars=220)
        if next_snip:
            parts.append(f"[بافت بعدی — فقط برای درک پایان جمله آخر، تکرار نکن]: {next_snip}")

    lines: list[str] = []
    uncertain_notes: list[str] = []
    for pos, seg_idx in enumerate(batch_indices, start=1):
        seg = segments[seg_idx]
        lines.append(f"[{pos}] {seg.text.strip()}")
        if only_uncertain_words and seg.uncertain_words:
            uncertain_notes.append(f"[{pos}]: {'، '.join(seg.uncertain_words)}")

    if uncertain_notes:
        parts.append("[کلمات مشکوک تشخیص گفتار]:\n" + "\n".join(uncertain_notes))

    parts.append("[خطوط زیرنویس برای اصلاح — دقیقاً با همین شماره‌ها و مرز خطوط برگردان]:\n" + "\n".join(lines))
    return "\n".join(parts)


def parse_batch_response(response_text: str, expected_count: int) -> dict[int, str] | None:
    """Parse numbered [1]..[N] lines from a batch LLM response. Returns 1-based dict or None on mismatch."""
    cleaned = clean_llm_output(response_text)
    if not cleaned:
        return None
    mapping: dict[int, str] = {}
    for line in cleaned.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _BATCH_LINE_RE.match(line)
        if m:
            num = int(m.group(1))
            if 1 <= num <= expected_count:
                mapping[num] = m.group(2).strip()
    if len(mapping) == expected_count:
        return mapping
    return None


def build_segment_user_prompt(
    segments: list[TranscriptSegment],
    idx: int,
    corrected_so_far: list[TranscriptSegment] | None = None,
    context_window: int = 2,
    only_uncertain_words: bool = False,
) -> str:
    """Build single-segment user prompt (respecting already-corrected prior segments)."""
    win = max(0, context_window)
    parts: list[str] = []
    if win > 0 and idx > 0:
        src_prev = corrected_so_far if (corrected_so_far and len(corrected_so_far) >= idx) else segments
        prev_texts = " ".join(s.text.strip() for s in src_prev[max(0, idx - win) : idx])
        if prev_texts:
            parts.append(f"[بافت اصلاح‌شده قبلی — فقط برای درک موضوع، تکرار نکن]: {prev_texts}")
    if win > 0 and idx + 1 < len(segments):
        next_texts = _first_sentence_snippet(
            " ".join(s.text.strip() for s in segments[idx + 1 : idx + 1 + win]),
            max_chars=220,
        )
        if next_texts:
            parts.append(f"[بافت بعدی — فقط برای درک پایان جمله، تکرار نکن]: {next_texts}")

    seg = segments[idx]
    if only_uncertain_words and seg.uncertain_words:
        parts.append(f"[کلمات مشکوک]: {'، '.join(seg.uncertain_words)}")

    parts.append(f"[متن برای اصلاح]:\n{seg.text.strip()}")
    return "\n".join(parts)


def build_retry_user_prompt(
    raw_text: str,
    previous_candidate: str,
    rejection_reason: str,
    prev_context: str = "",
    next_context: str = "",
) -> str:
    """Build a targeted retry prompt explaining why the previous candidate was rejected."""
    parts: list[str] = []
    if prev_context:
        parts.append(f"[بافت اصلاح‌شده قبلی]: {prev_context}")
    if next_context:
        parts.append(f"[بافت بعدی]: {next_context}")

    if "length_ratio" in rejection_reason:
        hint = "تلاش قبلی تو خیلی کوتاه‌تر یا خیلی بلندتر از متن اصلی بود. هیچ کلمه‌ای اضافه یا حذف نکن و جمله ناتمام را کامل نکن."
    elif "edit_distance" in rejection_reason:
        hint = "تلاش قبلی تو بیش از حد کلمات را بازنویسی کرد. فقط کلمات اشتباه‌شنیده‌شده را با کمترین تغییر اصلاح کن."
    elif "digits_changed" in rejection_reason:
        hint = "تلاش قبلی تو اعداد را تغییر داد. همه اعداد را دقیقاً حفظ کن."
    else:
        hint = "تلاش قبلی قوانین ویرایش را نقض کرد. فقط غلط‌های شنیداری/املایی واضح را با حفظ طول و ساختار اصلی اصلاح کن."

    parts.append(f"[تذکر مهم برای تلاش مجدد]: {hint}")
    if previous_candidate:
        parts.append(f"[تلاش ردشده قبلی]: {previous_candidate}")
    parts.append(f"[متن اصلی برای اصلاح دقیق]:\n{raw_text.strip()}")
    return "\n".join(parts)


def clean_llm_output(content: str) -> str:
    """Strip reasoning/thought blocks (<think>, Gemma 4 <|channel>thought) and echoed labels."""
    text = content or ""
    if "</think>" in text:
        text = text.split("</think>", 1)[-1]
    text = _GEMMA4_THOUGHT_RE.sub("", text)
    text = text.strip()
    for prefix in (
        "[متن برای اصلاح]:",
        "[متن برای اصلاح]",
        "[متن اصلی برای اصلاح دقیق]:",
        "[متن اصلی برای اصلاح دقیق]",
    ):
        if text.startswith(prefix):
            text = text[len(prefix) :].strip()
    return text


def deterministic_paragraph_segments(
    segments: list[TranscriptSegment],
    pause_gap_sec: float = 1.2,
    soft_max_chars: int = 550,
) -> str:
    """Fallback non-LLM paragraph grouping using speech pauses, sentence boundaries, and length ceiling."""
    paragraphs: list[str] = []
    current: list[str] = []
    char_count = 0

    for i, seg in enumerate(segments):
        txt = (seg.text or "").strip()
        if not txt:
            continue
        if current and i > 0:
            gap = seg.start - segments[i - 1].end
            prev_ends_sentence = current[-1][-1:] in _SENTENCE_END_CHARS
            if (
                gap >= pause_gap_sec
                or (char_count >= 280 and (gap >= 0.7 or prev_ends_sentence))
                or char_count >= soft_max_chars
            ):
                paragraphs.append(" ".join(current))
                current = []
                char_count = 0
        current.append(txt)
        char_count += len(txt) + 1

    if current:
        paragraphs.append(" ".join(current))

    return "\n\n".join(paragraphs) + ("\n" if paragraphs else "")


EXTERNAL_AI_LONG_TEXT_CHAR_THRESHOLD = 12_000


def build_external_ai_txt_prompt(text: str, glossary: str = "") -> str:
    """Build a paste-ready Persian proofreading prompt for plain-text transcripts in external AI chats."""
    body = (text or "").strip()
    glossary_line = format_glossary_instruction(glossary)
    prompt = (
        "نقش: تو یک ویراستار حرفه‌ای متن فارسی هستی که تخصصت ویرایش متن‌های استخراج‌شده از گفتار (ASR) است.\n"
        "متن زیر حاصل تبدیل گفتار به متن است. لطفاً آن را با رعایت دقیق قوانین زیر ویرایش کن:\n"
        "۱. وفاداری کامل به معنا و لحن گوینده: اگر گوینده محاوره‌ای صحبت می‌کند، لحن محاوره‌ای را حفظ کن "
        "(مثلاً «نمی‌خوام» را به «نمی‌خواهم» یا «می‌شه» را به «می‌شود» تبدیل نکن). اگر رسمی است، رسمی نگه دار. "
        "هیچ بخشی را خلاصه، حذف، سانسور یا از خود اضافه نکن.\n"
        "۲. اصلاح خطاهای تشخیص گفتار: کلمات اشتباه‌شنیده‌شده، واژه‌های هم‌آوای غلط، غلط‌های املایی و "
        "ناهماهنگی‌های جزئی جملات را با توجه به بافت کلی متن اصلاح کن.\n"
        "۳. نگارش استاندارد فارسی: حروف عربی («ي» و «ك») را به فارسی («ی» و «ک») تبدیل کن و نیم‌فاصله‌های "
        "استاندارد فارسی («می‌خواهم»، «نمی‌شود»، «کتاب‌ها») و علائم سجاوندی (نقطه، ویرگول، علامت سؤال و...) را درست رعایت کن.\n"
        "۴. پاراگراف‌بندی خوانا: ساختار پاراگراف‌ها را حفظ کن و در صورت نیاز فقط برای خوانایی بهتر مرتب کن.\n"
        "۵. خروجی تمیز: فقط و فقط متن نهایی ویرایش‌شده را برگردان؛ هیچ مقدمه، توضیح یا جمع‌بندی اضافه ننویس."
    )
    if glossary_line:
        prompt += glossary_line
    return f"{prompt}\n\n--- متن برای ویرایش ---\n{body}\n"


def build_external_ai_srt_prompt(srt_text: str, glossary: str = "") -> str:
    """Build a paste-ready Persian SRT proofreading prompt that strictly protects timestamps and cue lengths."""
    body = (srt_text or "").strip()
    glossary_line = format_glossary_instruction(glossary)
    prompt = (
        "نقش: تو یک ویراستار حرفه‌ای زیرنویس فارسی (فرمت SRT) هستی که تخصصت ویرایش خروجی تشخیص گفتار (ASR) است.\n"
        "زیرنویس SRT زیر را با رعایت اکید و بدون استثنای قوانین زیر ویرایش کن:\n"
        "۱. حفظ مطلق ساختار و زمان‌بندی SRT: شماره هر بلوک (1، 2، ...)، خط زمان‌بندی (00:00:00,000 --> 00:00:00,000)، "
        "خط خالی میان بلوک‌ها و تعداد کل بلوک‌ها باید دقیقاً و بدون کوچک‌ترین تغییر حفظ شود. "
        "هرگز هیچ زمان‌بندی را تغییر نده، دو بلوک را ادغام نکن و یک بلوک را به دو بلوک نشکن.\n"
        "۲. حفظ دقیق طول و مرز هر بخش (سگمنت): طول متن هر بلوک زیرنویس را نزدیک به نسخه اصلی نگه دار؛ "
        "کلمات را بین بلوک‌ها جابه‌جا نکن و اگر جمله‌ای در وسط یک بلوک ناتمام مانده و در بلوک بعدی ادامه دارد، "
        "هرگز برای کامل کردن آن کلمه اضافه یا حذف نکن.\n"
        "۳. اصلاح خطاهای تشخیص گفتار و نگارش: با خواندن بافت بلوک‌های قبل و بعد، کلمات اشتباه‌شنیده‌شده، "
        "هم‌آواهای غلط، غلط‌های املایی واضح، حروف عربی («ي»/«ك») و نیم‌فاصله‌های استاندارد فارسی را اصلاح کن.\n"
        "۴. وفاداری به لحن گوینده: لحن واقعی گوینده را حفظ کن (محاوره‌ای را رسمی نکن و رسمی را محاوره‌ای نکن) "
        "و هیچ جمله‌ای را خلاصه، حذف یا سانسور نکن.\n"
        "۵. خروجی آماده ذخیره به شکل SRT: فقط و فقط خود محتوای نهایی SRT را برگردان (بدون مقدمه، توضیح یا حاشیه اضافه) "
        "تا بتوان آن را مستقیماً در فایل .srt ذخیره کرد."
    )
    if glossary_line:
        prompt += glossary_line
    return f"{prompt}\n\n--- زیرنویس SRT برای ویرایش ---\n{body}\n"


def resolve_artifact_file(art, fmt: str):
    """Return the best available transcript path (corrected preferred over raw) for 'txt' or 'srt'."""
    candidates = (
        (art.corrected_txt, art.raw_txt)
        if fmt == "txt"
        else (art.corrected_srt, art.raw_srt)
    )
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    return None
