# Third-Party Licenses & Attributions

**MirzaBenevis (میرزا بنویس)** is licensed under the **GNU General Public License v3.0 (GPL-3.0)** (see `LICENSE`).

## Upstream Project
- **pyTranscriber** — Copyright © 2019–2025 Raryel C. Souza  
  Repository: https://github.com/raryelcostasouza/pyTranscriber  
  License: GNU General Public License v3.0 (GPL-3.0)

## Bundled Runtime Libraries & Assets
- **PyQt5** — Riverbank Computing Limited  
  License: GNU General Public License v3.0 (GPL-3.0)
- **faster-whisper** — Systran  
  Repository: https://github.com/SYSTRAN/faster-whisper  
  License: MIT License
- **CTranslate2** — OpenNMT  
  Repository: https://github.com/OpenNMT/CTranslate2  
  License: MIT License
- **Silero VAD** — Silero Team (used via `faster-whisper` `vad_filter`)  
  License: MIT License
- **llama.cpp (`llama-server`)** — Georgi Gerganov & contributors  
  Repository: https://github.com/ggml-org/llama.cpp  
  Obtained from: Official GitHub Releases (`win-cpu-x64` / `win-cuda-cu12.4-x64`)  
  License: MIT License
- **FFmpeg** — FFmpeg Developers  
  Website: https://ffmpeg.org/  
  License: LGPL v2.1+ / GPL v2+ (depending on build configuration)
- **Vazirmatn Font** — Saber Rastikerdar  
  Repository: https://github.com/rastikerdar/vazirmatn  
  License: SIL Open Font License 1.1 (see `mirzabenevis/assets/fonts/OFL-Vazirmatn.txt`)
- **huggingface_hub / requests / psutil / nvidia-ml-py**  
  Licenses: Apache-2.0 / BSD-3-Clause

## On-Demand Models (Not Bundled — Downloaded by User)
Each model's license is displayed before download and stored in `LICENSE.txt` next to the model files:
- `Abol0pati/whisper-large-v3-turbo-persian-ct2` (CTranslate2 conversion of `givia/whisper-large-v3-turbo-persian`) — **CC-BY-4.0**
- `dropbox-dash/faster-whisper-large-v3-turbo` (CTranslate2 conversion of `openai/whisper-large-v3-turbo`) — **MIT**
- `Systran/faster-whisper-small` / `Systran/faster-whisper-base` — **MIT**
- `unsloth/Qwen3.5-4B-GGUF` / `unsloth/Qwen3.5-2B-GGUF` (from `Qwen/Qwen3.5-*`) — **Apache-2.0**
- `unsloth/gemma-3-4b-it-GGUF` (from `google/gemma-3-4b-it`) — **Gemma Terms of Use** (https://ai.google.dev/gemma/terms)

## Telegram TinyASR & tinypar
- **Source:** https://github.com/dkaraush/tinyasr & https://huggingface.co/TelegramMessenger/TinyASR
- **License:** GNU General Public License v3.0 or later (GPL-3.0-or-later)
- **Notes:** Quantized INT4 Zipformer2 RNN-T speech recognition engine, `en-fa` Persian+English model pack, and `tinypar` automatic paragraph splitter. Voice Activity Detection uses Silero VAD (MIT License).
