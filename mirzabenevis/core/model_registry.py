# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Verified catalog of offline Persian ASR models, local GGUF LLMs, and opt-in online fallback.

Every Hugging Face repository ID, filename, size, and license in this registry was
verified directly against the Hugging Face Hub API (Dec 2026).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ModelKind(str, Enum):
    ASR_TINYASR = "asr_tinyasr"
    ASR_CT2 = "asr_ct2"
    ASR_ONLINE = "asr_online"
    LLM_GGUF = "llm_gguf"


@dataclass(frozen=True)
class ModelSpec:
    id: str
    kind: ModelKind
    name_en: str
    name_fa: str
    hf_repo_id: str
    license_id: str
    license_url: str
    size_gb: float
    min_vram_gb: float
    min_ram_gb: float
    note_en: str
    note_fa: str
    # For GGUF single-file downloads or selective HF repo files; empty means full repo
    allow_patterns: tuple[str, ...] = field(default_factory=tuple)
    gguf_filename: str = ""
    recommended: bool = False
    experimental: bool = False
    persian_specialized: bool = False
    upstream_source_repo: str = ""


ASR_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="tinyasr-persian-en",
        kind=ModelKind.ASR_TINYASR,
        name_en="TinyASR Persian + English (Telegram INT4 — Default, Fast CPU)",
        name_fa="TinyASR فارسی و انگلیسی (تلگرام — پیش‌فرض، فوق‌سریع روی CPU)",
        hf_repo_id="TelegramMessenger/TinyASR",
        upstream_source_repo="dkaraush/tinyasr",
        license_id="GPL-3.0-or-later",
        license_url="https://www.gnu.org/licenses/gpl-3.0.html",
        size_gb=0.04,
        min_vram_gb=0.0,
        min_ram_gb=1.0,
        note_en="Default offline engine (~38 MB, ~46 MB RAM, no GPU required). Built-in Persian ZWNJ, punctuation, word timestamps (SRT), Silero VAD, and automatic paragraphing (tinypar).",
        note_fa="موتور پیش‌فرض آفلاین (فقط ۳۸ مگابایت، بدون نیاز به کارت گرافیک). دارای نیم‌فاصله و علائم نگارشی دقیق، زمان‌بندی کلمه‌ای (SRT)، تشخیص سکوت و پاراگراف‌بندی خودکار (tinypar).",
        allow_patterns=(
            "models/fa.tzf.gz",
            "models/silero_vad.onnx.gz",
            "models/tinypar.tpar.gz",
        ),
        recommended=True,
        persian_specialized=True,
    ),
    ModelSpec(
        id="givia-persian-v3-turbo-ct2",
        kind=ModelKind.ASR_CT2,
        name_en="Persian Whisper Large-v3 Turbo (givia CT2 — Optional GPU/Glossary)",
        name_fa="ویسپر فارسی توربو (givia — اختیاری، پشتیبانی از واژه‌نامه و GPU)",
        hf_repo_id="Abol0pati/whisper-large-v3-turbo-persian-ct2",
        upstream_source_repo="givia/whisper-large-v3-turbo-persian",
        license_id="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        size_gb=0.78,
        min_vram_gb=2.5,
        min_ram_gb=4.0,
        note_en="Optional Whisper CT2 alternative — supports custom glossary conditioning, word confidence scores, and noisy/specialized audio.",
        note_fa="جایگزین اختیاری ویسپر (CTranslate2) — پشتیبانی از واژه‌نامه اختصاصی، امتیاز اطمینان کلمات و فایل‌های پرنویز یا تخصصی.",
        allow_patterns=("config.json", "model.bin", "preprocessor_config.json", "tokenizer.json", "vocabulary.json"),
        recommended=False,
        persian_specialized=True,
    ),
    ModelSpec(
        id="openai-whisper-large-v3-turbo-ct2",
        kind=ModelKind.ASR_CT2,
        name_en="OpenAI Whisper Large-v3 Turbo (Stock CT2)",
        name_fa="ویسپر اصلی OpenAI Large-v3 Turbo (پشتیبان)",
        hf_repo_id="dropbox-dash/faster-whisper-large-v3-turbo",
        upstream_source_repo="openai/whisper-large-v3-turbo",
        license_id="MIT",
        license_url="https://opensource.org/licenses/MIT",
        size_gb=1.54,
        min_vram_gb=3.5,
        min_ram_gb=6.0,
        note_en="Stock multilingual fallback — useful for English or mixed Persian/English audio.",
        note_fa="مدل چندزبانه اصلی — مناسب برای فایل‌های انگلیسی یا ترکیبی فارسی و انگلیسی.",
        allow_patterns=("config.json", "model.bin", "preprocessor_config.json", "tokenizer.json", "vocabulary.json"),
    ),
    ModelSpec(
        id="whisper-small-ct2",
        kind=ModelKind.ASR_CT2,
        name_en="Whisper Small (Multilingual CT2)",
        name_fa="ویسپر کوچک (مناسب سیستم‌های ضعیف‌تر)",
        hf_repo_id="Systran/faster-whisper-small",
        upstream_source_repo="openai/whisper-small",
        license_id="MIT",
        license_url="https://opensource.org/licenses/MIT",
        size_gb=0.46,
        min_vram_gb=1.5,
        min_ram_gb=3.5,
        note_en="Fast, lower accuracy — good for weak PCs or quick drafts.",
        note_fa="سریع‌تر با دقت کمتر — مناسب سیستم‌های ضعیف یا پیش‌نویس سریع.",
        allow_patterns=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
    ),
    ModelSpec(
        id="whisper-base-ct2",
        kind=ModelKind.ASR_CT2,
        name_en="Whisper Base (Ultra-light CT2)",
        name_fa="ویسپر پایه (بسیار سبک برای سیستم‌های خیلی ضعیف)",
        hf_repo_id="Systran/faster-whisper-base",
        upstream_source_repo="openai/whisper-base",
        license_id="MIT",
        license_url="https://opensource.org/licenses/MIT",
        size_gb=0.14,
        min_vram_gb=1.0,
        min_ram_gb=2.0,
        note_en="For very weak PCs — fastest, noticeably lower Persian accuracy.",
        note_fa="برای سیستم‌های بسیار ضعیف — خیلی سریع اما با دقت کمتر در فارسی.",
        allow_patterns=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
    ),
    ModelSpec(
        id="google-speech-online",
        kind=ModelKind.ASR_ONLINE,
        name_en="Google Speech (Online — sends audio to Google)",
        name_fa="گوگل اسپیچ (آنلاین — ارسال صدا به سرورهای گوگل)",
        hf_repo_id="",
        license_id="Google Terms",
        license_url="https://policies.google.com/terms",
        size_gb=0.0,
        min_vram_gb=0.0,
        min_ram_gb=1.0,
        note_en="Online only, off by default — sends audio segments to Google servers.",
        note_fa="فقط آنلاین و به‌صورت پیش‌فرض غیرفعال — قطعات صدا را به گوگل ارسال می‌کند.",
    ),
)


LLM_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="gemma-3-4b-q4km",
        kind=ModelKind.LLM_GGUF,
        name_en="Gemma 3 4B Instruct (Q4_K_M GGUF)",
        name_fa="Gemma 3 4B (۴ بیتی — سریع و متعادل)",
        hf_repo_id="unsloth/gemma-3-4b-it-GGUF",
        upstream_source_repo="google/gemma-3-4b-it",
        license_id="Gemma Terms of Use",
        license_url="https://ai.google.dev/gemma/terms",
        size_gb=2.37,
        min_vram_gb=4.0,
        min_ram_gb=8.0,
        note_en="Fast, lightweight Persian proofreader for 4–8 GB GPUs. If it ever refuses/truncates sensitive topics, use the Abliterated version below.",
        note_fa="ویراستار سریع و کم‌حجم فارسی مناسب کارت‌های ۴ تا ۸ گیگابایت. اگر روی موضوعات حساس سانسور یا کوتاه‌سازی داشت، نسخه Abliterated زیر را انتخاب کنید.",
        gguf_filename="gemma-3-4b-it-Q4_K_M.gguf",
        allow_patterns=("gemma-3-4b-it-Q4_K_M.gguf",),
        recommended=True,
    ),
    ModelSpec(
        id="gemma-3-4b-abliterated-v2-q4km",
        kind=ModelKind.LLM_GGUF,
        name_en="Gemma 3 4B Abliterated v2 (Q4_K_M GGUF — Uncensored)",
        name_fa="Gemma 3 4B Abliterated v2 (بدون سانسور — ۴ بیتی)",
        hf_repo_id="mlabonne/gemma-3-4b-it-abliterated-v2-GGUF",
        upstream_source_repo="mlabonne/gemma-3-4b-it-abliterated-v2",
        license_id="Gemma Terms of Use",
        license_url="https://ai.google.dev/gemma/terms",
        size_gb=2.37,
        min_vram_gb=4.0,
        min_ram_gb=8.0,
        note_en="Uncensored Gemma 3 4B (v2) — same speed and size as standard Gemma 3 4B, without silent refusals or truncations.",
        note_fa="نسخه بدون سانسور Gemma 3 4B (نسخه ۲) — هم‌حجم و هم‌سرعت نسخه اصلی، بدون خطای خودسانسوری یا حذف ناخواسته جملات.",
        gguf_filename="gemma-3-4b-it-abliterated-v2.q4_k_m.gguf",
        allow_patterns=("gemma-3-4b-it-abliterated-v2.q4_k_m.gguf",),
    ),
    ModelSpec(
        id="gemma-4-e4b-q4km",
        kind=ModelKind.LLM_GGUF,
        name_en="Gemma 4 E4B Instruct (Q4_K_M GGUF — Apache 2.0)",
        name_fa="Gemma 4 E4B (۴ بیتی — دقیق‌تر برای کارت‌های ۸ گیگابایت)",
        hf_repo_id="unsloth/gemma-4-E4B-it-GGUF",
        upstream_source_repo="google/gemma-4-E4B-it",
        license_id="Apache-2.0",
        license_url="https://www.apache.org/licenses/LICENSE-2.0",
        size_gb=4.75,
        min_vram_gb=6.5,
        min_ram_gb=12.0,
        note_en="Newer Gemma 4 generation (Apache 2.0) — stronger Persian comprehension & context tracking. Fits comfortably on 8 GB VRAM GPUs.",
        note_fa="نسل جدید Gemma 4 با مجوز Apache 2.0 — درک عمیق‌تر متن فارسی و بافت جمله. مناسب کارت‌های گرافیک ۸ گیگابایت و بالاتر.",
        gguf_filename="gemma-4-E4B-it-Q4_K_M.gguf",
        allow_patterns=("gemma-4-E4B-it-Q4_K_M.gguf",),
        recommended=True,
    ),
    ModelSpec(
        id="gemma-4-e4b-abliterated-q4km",
        kind=ModelKind.LLM_GGUF,
        name_en="Gemma 4 E4B Abliterated (Q4_K_M GGUF — Uncensored)",
        name_fa="Gemma 4 E4B Abliterated (بدون سانسور — ۴ بیتی)",
        hf_repo_id="DuoNeural/Gemma-4-E4B-Abliterated-GGUF",
        upstream_source_repo="google/gemma-4-E4B-it",
        license_id="Apache-2.0",
        license_url="https://www.apache.org/licenses/LICENSE-2.0",
        size_gb=5.09,
        min_vram_gb=7.0,
        min_ram_gb=12.0,
        note_en="Uncensored Gemma 4 E4B — avoids false refusals on sensitive, political, or colloquial transcripts. Needs ~7–8 GB VRAM.",
        note_fa="نسخه بدون سانسور Gemma 4 E4B — بدون خودسانسوری روی فایل‌های خبری، سیاسی یا محاوره‌ای. نیازمند حدود ۷ تا ۸ گیگابایت VRAM.",
        gguf_filename="Gemma-4-E4B-Abliterated.Q4_K_M.gguf",
        allow_patterns=("Gemma-4-E4B-Abliterated.Q4_K_M.gguf",),
    ),
    ModelSpec(
        id="gemma-4-12b-q4km",
        kind=ModelKind.LLM_GGUF,
        name_en="Gemma 4 12B Instruct (Q4_K_M GGUF — High Quality)",
        name_fa="Gemma 4 12B (کیفیت بسیار بالا — مناسب کارت‌های ۱۰ تا ۱۲+ گیگابایت)",
        hf_repo_id="unsloth/gemma-4-12b-it-GGUF",
        upstream_source_repo="google/gemma-4-12b-it",
        license_id="Apache-2.0",
        license_url="https://www.apache.org/licenses/LICENSE-2.0",
        size_gb=6.79,
        min_vram_gb=10.0,
        min_ram_gb=16.0,
        note_en="Highest local Persian proofreading accuracy (Apache 2.0). Best with 10–12 GB+ VRAM; slower on 8 GB GPUs due to RAM offload.",
        note_fa="بالاترین دقت ویرایش فارسی به‌صورت آفلاین (مجوز Apache 2.0). مناسب کارت‌های ۱۰ تا ۱۲ گیگابایت و بالاتر؛ روی ۸ گیگابایت بخشی از مدل به رم منتقل می‌شود.",
        gguf_filename="gemma-4-12b-it-Q4_K_M.gguf",
        allow_patterns=("gemma-4-12b-it-Q4_K_M.gguf",),
    ),
)


def get_all_models() -> list[ModelSpec]:
    return [*ASR_MODELS, *LLM_MODELS]


def get_model_by_id(model_id: str) -> ModelSpec | None:
    for m in get_all_models():
        if m.id == model_id:
            return m
    return None


def get_hf_repo_url(spec: ModelSpec) -> str:
    if not spec.hf_repo_id:
        return ""
    return f"https://huggingface.co/{spec.hf_repo_id}"


def get_hf_direct_file_url(spec: ModelSpec) -> str:
    """Return a direct download URL for single-file GGUF models, or repo files page for ASR packs."""
    if not spec.hf_repo_id:
        return ""
    if spec.kind == ModelKind.LLM_GGUF and spec.gguf_filename:
        return f"https://huggingface.co/{spec.hf_repo_id}/resolve/main/{spec.gguf_filename}?download=true"
    if spec.kind == ModelKind.ASR_TINYASR:
        return f"https://huggingface.co/{spec.hf_repo_id}/tree/main/models"
    return f"https://huggingface.co/{spec.hf_repo_id}/tree/main"
