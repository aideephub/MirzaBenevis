# MirzaBenevis — Phase 0 Architecture & Model Verification Notes

> **Upstream attribution:** Forked from [raryelcostasouza/pyTranscriber](https://github.com/raryelcostasouza/pyTranscriber) (commit `5d0f9c4`, GPL v3, Copyright © 2019–2025 Raryel C. Souza).
> **Fork target:** **MirzaBenevis (میرزا بنویس)** — offline-first Persian (Farsi) transcriber for Windows 10/11 (x64), GPL v3.

---

## 1. Upstream `pyTranscriber` Architecture

### Entry Point & Startup Flow
- **`main.py`**: Calls `multiprocessing.freeze_support()`, instantiates `Ctr_Main()`, and exits. Any top-level exception is shown via `MessageUtil.show_error_message`.
- **`pytranscriber/control/ctr_main.py`**: Initializes `CtrDB` (SQLite), `Ctr_Proxy`, and `ViewMain`, loads the last saved UI language, and enters `app.exec_()`.
- **Storage bug in upstream**: `CtrDB` opens `pytranscriber.sqlite` **inside the installation directory** (`PurePath(__file__).parent.parent.parent / 'pytranscriber.sqlite'`), and `CtrWhisper.get_whisper_model_dir()` stores models in `~/pytranscriber/whisper_models`. Writing SQLite inside `Program Files` fails without admin rights on Windows. MirzaBenevis will move all writable state (config, models, logs) to `%LOCALAPPDATA%\MirzaBenevis\`.

### GUI Modules (`pytranscriber/gui/`)
- **`gui/main/window_main.ui` & `window_main.py`**: Qt Designer-generated layout (`Ui_window`). Fixed-size window (`window.setFixedSize(window.size())`) with radio buttons for Google vs. Whisper, 5 hardcoded Whisper radio buttons (Tiny/Base/Small/Medium/Large) shown even when nothing is downloaded, language combo box, file list, output folder, and progress bar.
- **`gui/main/view_main.py`**: Controller-mixed-with-view class that builds `QApplication`, wires all button signals, spawns worker `QThread`s, and calls `QCoreApplication.processEvents()` inside progress callbacks.
- **`gui/proxy/`**: Separate proxy settings dialog (`window_proxy.py`, `view_proxy.py`).
- **`gui/message_util.py`**: Thin `QMessageBox` wrappers. Currently displays raw Python tracebacks to the user (`traceback.format_exc()` in worker threads).
- **Translations**: `.ts` / `.qm` Qt Linguist files (`Português`, `简体中文`, `繁體中文`) loaded via `QTranslator`. No RTL layout switching or custom font bundling.

### Transcription Engines & Worker Threads
- **`pytranscriber/control/thread_exec_generic.py`**: Base `QThread` class (`ThreadExecGeneric`) that loops over `listFiles`, ensures `outputFolder` exists, calls `_run_engine_for_media(index, langCode)`, and emits lock/progress/reset/error signals.
- **Whisper path (`ctr_whisper.py`, `thread_exec_whisper.py`, vendored `whisper/`)**:
  - Uses a vendored copy of `openai-whisper` plus `requirements.txt`'s `openai-whisper`.
  - Calls `whisper.load_model(model, download_root=...)` and `model.transcribe(source_path, verbose=True, language=src_language)`.
  - **Limitations**: Indeterminate ("pulse") progress bar only; cancellation is only checked *after* `model.transcribe()` finishes; no VAD (hallucinates on silence); downloads models silently on first run with no progress UI or integrity checks; `CtrWhisper.patch_ffmpeg()` monkey-patches `shutil.which`.
- **Autosub / Google Speech path (`ctr_autosub.py`, `thread_exec_autosub.py`, vendored `autosub/`)**:
  - Uses a patched `autosub 0.4.0` that extracts 16 kHz audio via `ffmpeg`, finds speech regions by energy threshold (`audioop`), converts each region to FLAC in a `multiprocessing.Pool`, and POSTs chunks to `http://www.google.com/speech-api/v2/recognize?client=chromium&lang={lang}&key=...`.
  - **Live verification (Dec 2026)**: The Chromium Speech API v2 endpoint with the existing key still returns `HTTP 200 OK` (`{"result":[]}`) free of charge. However, `autosub/__init__.py` imports `googleapiclient.discovery` (unused for recognition) and `audioop` (removed in Python 3.13). If kept as an opt-in online fallback, we should isolate it behind a clean provider without pulling in `google-api-python-client`.

### Subtitle (SRT) & Plain Text Generation
- **Whisper**: `CtrWhisper.generate_srt_file_content(segments)` formats `HH:MM:SS,mmm` timestamps; `generate_txt_file_content(segments)` concatenates `s["text"]` directly (no newline/space normalization). Both are written via `CtrEngine.save_output_file` as raw UTF-8 **without BOM** (which can cause garbled Persian text in older Windows players/Notepad).
- **Autosub**: Formats SRT via `autosub/formatters.py`, writes UTF-8 without BOM, then runs `SRTParser.extractTextFromSRT()` to strip indices/timestamps into `.txt`. Note: `SRTParser.clean_up()` uses `re.compile("[0-9]+").match(line)`, which accidentally drops subtitle lines that start with a number (a real bug for Persian transcripts starting with digits!).

### Build, Packaging & Runtime Versions
- **`requirements.txt`**: Pins `torch==2.3.0`, `torchvision==0.18.0`, `torchaudio==2.3.0` (`--extra-index-url https://download.pytorch.org/whl/cu126`), `pyqt5==5.15.10`, `openai-whisper`, `pysrt==1.1.2`, `platformdirs`, plus legacy Google API packages.
- **`Pipfile`**: Legacy Python 3.8 environment with `pyinstaller` and `nuitka`.
- **Packaging scripts**:
  - `deployment/freeze-win.sh`: `pyinstaller main.py --add-binary="ffmpeg.exe;." --add-data="pytranscriber/gui/*.qm;pytranscriber/gui/" --onefile --clean`
  - `deployment/freeze-nuitka-win.bat` / `nuitka-win-standalone.bat`: Nuitka standalone builds.
  - `script-installer-windows-standalone.iss`: Inno Setup Windows installer targeting `{pf}\pyTranscriber`.

---

## 2. Cleanest Architectural Seams

To keep MirzaBenevis modular, testable, offline-first, and ready for future cloud API providers without feature creep today, we introduce two clean interfaces under a new `mirzabenevis/` core package (while preserving GPL v3 attribution):

1. **ASR Provider Seam (`TranscriptionBackend` ABC)**
   - **Input**: `audio_path`, `language="fa"`, `model_spec`, `options` (VAD, initial prompt, device/compute_type, cancel event, progress callback).
   - **Output**: `list[TranscriptSegment]` where each `TranscriptSegment(index, start, end, text)` is a structured dataclass—never raw strings.
   - **Implementations**:
     - `FasterWhisperBackend` (primary offline engine using `faster-whisper` + built-in Silero VAD `vad_filter=True`, streaming segment-by-segment progress and responsive cancellation).
     - `GoogleSpeechBackend` (optional online fallback, off/hidden by default, toggled in Model Manager).
     - *Future seam*: `CloudASRBackend` (OpenAI/Gemini/etc. API) can plug into the exact same `TranscriptionBackend` interface later.

2. **Post-Processing Seam (`TranscriptPostProcessor` ABC)**
   - **Input**: `list[TranscriptSegment]` + `PostProcessConfig` (model spec, context window, safety guard thresholds, cancel event, progress callback).
   - **Output**: `PostProcessResult(raw_segments, corrected_segments, segment_decisions, stats)` where every segment keeps its exact original `start` and `end` timestamps and records `CHANGED | UNCHANGED | REJECTED_FALLBACK | ERROR_FALLBACK` + reason.
   - **Implementations**:
     - `NoOpPostProcessor` (default when LLM correction is unchecked).
     - `LlamaCppPostProcessor` (spawns a persistent `llama-server` subprocess on localhost for the job—avoiding per-segment cold starts and isolating OOM/crashes from the PyQt5 process—and runs strict Persian safety guards on every segment).
     - *Future seam*: `CloudLLMPostProcessor` can implement the exact same interface later.

3. **Shared Output Writer & Optional Diff Seam**
   - Always writes UTF-8-with-BOM (`.srt` / `.txt` configurable BOM for Windows compatibility): `name.raw.srt` / `name.raw.txt`, and when LLM correction runs, also `name.corrected.srt` / `name.corrected.txt`.
   - Emits the structured `PostProcessResult` to the GUI so the user can either finish in one click or optionally open the **editable side-by-side Diff Viewer** to accept/reject/edit individual segments and re-save.

---

## 3. Hugging Face Model Verification (Live API Check — Dec 2026)

### A. Persian & Fallback Whisper Models

| Requested Repo ID | Exists? | License | Format in Repo | Total Size | Ready for `faster-whisper`? |
|---|---|---|---|---|---|
| `givia/whisper-large-v3-turbo-persian` | Yes | `cc-by-4.0` | HF `safetensors` (3.09 GB) + `ggml-persian-v3-turbo.bin` (1.55 GB) | 4.53 GB | **No** (not CTranslate2) |
| `MohammadGholizadeh/whisper-large-v3-turbo-persian` | Yes | `mit` | HF `safetensors` (3.09 GB) | 3.02 GB | **No** (not CTranslate2) |
| `areffarhadi/Taraneh-WLarge` | Yes | `mit` | HF `safetensors` (2 shards, 5.89 GB) | 5.75 GB | **No** (not CTranslate2) |
| `areffarhadi/Taraneh-WMedium` | Yes | `mit` | HF `safetensors` (2.91 GB) | 2.85 GB | **No** (not CTranslate2) |
| `areffarhadi/Taraneh-WBase` | Yes | `mit` | HF `safetensors` (277 MB) | 0.27 GB | **No** (not CTranslate2) |
| `openai/whisper-large-v3-turbo` | Yes | `mit` | HF `safetensors` (1.54 GB) | 1.51 GB | **No** (not CTranslate2) |

#### Verified Ready-to-Use CTranslate2 (`faster-whisper`) Equivalents Found on Hugging Face

| Repo ID | Base Model | License | `model.bin` Size | Notes |
|---|---|---|---|---|
| `Abol0pati/whisper-large-v3-turbo-persian-ct2` | `givia/whisper-large-v3-turbo-persian` | `cc-by-4.0` | **782.3 MB** (`int8` CT2) | Ready for `faster-whisper` out of the box! Matches `givia` default. |
| `dropbox-dash/faster-whisper-large-v3-turbo` | `openai/whisper-large-v3-turbo` | `mit` | **1,542.9 MB** (`fp16` CT2) | Widely used (3.3M+ downloads), ready for `faster-whisper`. |
| `deepdml/faster-whisper-large-v3-turbo-ct2` | `openai/whisper-large-v3-turbo` | `mit` | **1,542.9 MB** (`fp16` CT2) | Alternative stock turbo CT2 (354k+ downloads). |

**Format Mismatch & Conversion Path (Important):**
- None of `MohammadGholizadeh/whisper-large-v3-turbo-persian` or `areffarhadi/Taraneh-{WLarge,WMedium,WBase}` currently have a verified CTranslate2 conversion on Hugging Face.
- **Proposed solution (no silent substitutions):**
  1. Ship ready-to-download CT2 entries for `Abol0pati/whisper-large-v3-turbo-persian-ct2` (verified CT2 of `givia/whisper-large-v3-turbo-persian`) and `dropbox-dash/faster-whisper-large-v3-turbo` (stock fallback), plus stock `Systran/faster-whisper-small` / `base` if desired for weak PCs.
  2. Provide a documented, reproducible **`scripts/convert_to_ct2.py`** helper (`ct2-transformers-converter --model <hf_id> --quantization int8_float16 --copy_files tokenizer.json preprocessor_config.json`) so you can convert `givia` (fp16), `MohammadGholizadeh`, and `Taraneh-WLarge / WMedium / WBase` once and host them under your own Hugging Face org (e.g. `AIDEEP/...-ct2`) — OR allow users to import any local CT2 folder directly in Model Manager.
  3. Notice: running `ct2-transformers-converter` on end-user Windows PCs would require shipping PyTorch + `transformers` (+2 GB), which defeats keeping the Windows installer lean. Converting once and hosting CT2 repos (or letting advanced users run the converter script) keeps MirzaBenevis fast and tiny.

### B. Local Proofreading LLMs (GGUF for `llama.cpp`)

| Tier | Verified HF Repo ID | Recommended File | File Size | License | Notes |
|---|---|---|---|---|---|
| **Recommended (4B)** | `unsloth/Qwen3.5-4B-GGUF` (alt: `ggml-org/Qwen3.5-4B-GGUF`) | `Qwen3.5-4B-Q4_K_M.gguf` | **2.61 GB** | `apache-2.0` | Best quality/size balance; Apache 2.0 permissive license. |
| **Alternative (4B)** | `unsloth/gemma-3-4b-it-GGUF` (alt: `ggml-org/gemma-3-4b-it-GGUF`) | `gemma-3-4b-it-Q4_K_M.gguf` | **2.37 GB** | `gemma` (Gemma Terms of Use) | Marked with note about occasional over-refusal/truncation; protected by our safety guards. |
| **Low-End (2B)** | `unsloth/Qwen3.5-2B-GGUF` | `Qwen3.5-2B-Q4_K_M.gguf` | **1.22 GB** | `apache-2.0` | Marked "Experimental — lower quality" for low-RAM/CPU PCs. |
