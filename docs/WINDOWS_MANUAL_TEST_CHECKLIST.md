# MirzaBenevis — Windows 10/11 (x64) Manual Test Checklist

Run these checks on a Windows 10/11 x64 machine before tagging a release:

- [ ] **Clean install / portable launch**: Unzip `MirzaBenevis-v0.1.0-win64-<variant>.zip` into a non-admin folder (and test under `Program Files` read-only permissions). Confirm app launches cleanly and writes config/models/logs ONLY under `%LOCALAPPDATA%\MirzaBenevis\`.
- [ ] **First-run onboarding**: On a clean `%LOCALAPPDATA%\MirzaBenevis`, confirm First-Run dialog detects GPU/VRAM/RAM/disk accurately and offers 1-click download of the recommended Persian model (`Abol0pati/whisper-large-v3-turbo-persian-ct2`).
- [ ] **Cancel mid-download & resume**: Start downloading a model, click **Cancel** around 25%, then click **Download** again and confirm resume completes cleanly and `LICENSE.txt` + `model_meta.json` are saved next to `model.bin`.
- [ ] **Offline transcription after download**: Disconnect Wi-Fi / Ethernet completely. Transcribe a Persian `.mp3` and `.mp4` file. Confirm zero network errors and valid `.raw.srt` (UTF-8 BOM) opening cleanly in VLC, PotPlayer, and Windows Notepad.
- [ ] **Bilingual UI & RTL**: Toggle `EN / فا` in the top bar. Verify Vazirmatn renders cleanly in Persian RTL mode and English renders cleanly in LTR mode.
- [ ] **Anti-clutter Model Manager**: Verify the main window dropdown shows ONLY installed & checked models. Uncheck a model in Model Manager and confirm it disappears from the main dropdown; verify Google Speech Online is OFF by default.
- [ ] **Persian / Unicode filename & spaces**: Transcribe a file at a path like `C:\Users\<Name>\Desktop\پوشه آزمایشی\فایل صوتی ۱.mp3`. Confirm both input reading and output writing succeed.
- [ ] **No NVIDIA GPU (CPU-only PC)**: Run on a machine without an NVIDIA GPU (or set Device = CPU Only). Confirm Whisper runs cleanly in `int8` mode and LLM warns about slower CPU speed without crashing.
- [ ] **NVIDIA GPU (CUDA variant)**: Run on an NVIDIA GPU machine. Verify GPU acceleration activates for Faster-Whisper and `llama-server`, and verify graceful CPU failover if CUDA DLLs are removed.
- [ ] **Optional LLM proofreading + Editable Diff Viewer**: Enable "Correct with local LLM" with `Qwen3.5-4B-Q4_K_M.gguf`. Confirm both `name.raw.srt` and `name.corrected.srt` are saved, timestamps match identically, stats count changed/fallback segments, and editing a segment in Diff Viewer + clicking Save updates `name.corrected.srt` with timestamps preserved.
- [ ] **Long file (2+ hours)**: Transcribe a 2-hour Persian podcast/lecture. Confirm memory stays bounded, progress updates smoothly, and cancelling mid-way cleans up all temp files.
- [ ] **Error handling & logs**: Feed a corrupt/0-byte `.mp3` file. Confirm a clear, non-technical error message appears (no raw Python traceback) and details are written to `%LOCALAPPDATA%\MirzaBenevis\logs\mirzabenevis.log`.
