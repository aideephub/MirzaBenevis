#!/usr/bin/env python3
# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Convert Hugging Face Whisper fine-tunes (safetensors) to CTranslate2 for MirzaBenevis.

Usage (requires: pip install ctranslate2 transformers torch):
    python scripts/convert_to_ct2.py MohammadGholizadeh/whisper-large-v3-turbo-persian --out ./ct2-mgholizadeh
    python scripts/convert_to_ct2.py areffarhadi/Taraneh-WLarge --quantization int8_float16 --out ./ct2-taraneh-large
    python scripts/convert_to_ct2.py areffarhadi/Taraneh-WMedium --quantization int8 --out ./ct2-taraneh-medium
    python scripts/convert_to_ct2.py areffarhadi/Taraneh-WBase --quantization int8 --out ./ct2-taraneh-base

Once converted, import the output folder inside MirzaBenevis -> Settings -> Model Manager -> Import Local CT2 Folder.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a Hugging Face Whisper model to CTranslate2 format.")
    parser.add_argument("model_id", help="Hugging Face repo ID or local transformers model directory")
    parser.add_argument("--out", required=True, help="Output directory for CTranslate2 model")
    parser.add_argument(
        "--quantization",
        default="int8_float16",
        choices=["float32", "float16", "int8", "int8_float16", "int8_bfloat16"],
        help="CTranslate2 weight quantization (default: int8_float16)",
    )
    args = parser.parse_args()

    converter = shutil.which("ct2-transformers-converter")
    if not converter:
        print(
            "Error: ct2-transformers-converter not found.\n"
            "Install dependencies in a dev environment:\n"
            "  pip install ctranslate2 transformers torch sentencepiece",
            file=sys.stderr,
        )
        return 1

    out_dir = Path(args.out).resolve()
    cmd = [
        converter,
        "--model",
        args.model_id,
        "--output_dir",
        str(out_dir),
        "--quantization",
        args.quantization,
        "--copy_files",
        "tokenizer.json",
        "preprocessor_config.json",
        "--force",
    ]
    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd)
    if res.returncode == 0:
        print(f"\nDone! Converted model saved to: {out_dir}")
        print("You can now import this folder in MirzaBenevis -> Model Manager -> Import Local Model.")
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
