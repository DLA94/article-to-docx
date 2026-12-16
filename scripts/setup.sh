#!/usr/bin/env bash
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$SKILL_DIR/.venv"

if [ ! -d "$VENV_DIR" ]; then
  echo "[setup] Creating venv at $VENV_DIR"
  python3 -m venv "$VENV_DIR"
fi

echo "[setup] Installing Python dependencies..."
"$VENV_DIR/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV_DIR/bin/pip" install -r "$SKILL_DIR/requirements.txt"

echo "[setup] Checking external tools:"
if command -v pandoc >/dev/null 2>&1; then
  echo "  - pandoc: $(pandoc --version | head -n 1)"
else
  echo "  - pandoc: MISSING (required)" >&2
  exit 1
fi

if command -v rsvg-convert >/dev/null 2>&1; then
  echo "  - rsvg-convert: $(rsvg-convert --version)"
else
  echo "  - rsvg-convert: MISSING (SVG images cannot be converted)" >&2
fi

OS_NAME="$(uname -s)"
if [ "$OS_NAME" = "Darwin" ]; then
  if [ -d "/Applications/Google Chrome.app" ]; then
    echo "  - Google Chrome.app: OK"
  else
    echo "  - Google Chrome.app: MISSING (browser fallback requires Chrome)" >&2
  fi
else
  if command -v google-chrome >/dev/null 2>&1 || command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1; then
    echo "  - Chrome/Chromium: OK"
  else
    echo "  - Chrome/Chromium: MISSING (browser fallback requires Chrome/Chromium)" >&2
  fi
fi

if [ -n "${ARTICLE_TO_DOCX_CACHE_DIR:-}" ]; then
  CACHE_BASE="$ARTICLE_TO_DOCX_CACHE_DIR"
elif [ "$(basename "$(dirname "$SKILL_DIR")")" = "skills" ] && [ -d "$SKILL_DIR/../../../.cache/article-to-docx" ]; then
  CACHE_BASE="$(cd "$SKILL_DIR/../../.." && pwd)/.cache/article-to-docx"
else
  CACHE_BASE="$HOME/.cache/article-to-docx"
fi

REALESRGAN_DIR="$CACHE_BASE/realesrgan"
REALESRGAN_BIN="$REALESRGAN_DIR/realesrgan-ncnn-vulkan"
REALESRGAN_URL=""
if [ "$OS_NAME" = "Darwin" ]; then
  REALESRGAN_URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-macos.zip"
elif [ "$OS_NAME" = "Linux" ]; then
  REALESRGAN_URL="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-ubuntu.zip"
fi

if [ -n "$REALESRGAN_URL" ]; then
  if [ -x "$REALESRGAN_BIN" ] && [ -d "$REALESRGAN_DIR/models" ]; then
    echo "  - realesrgan-ncnn-vulkan: OK ($REALESRGAN_BIN)"
  else
    echo "[setup] Installing realesrgan-ncnn-vulkan for $OS_NAME..."
    TMP_ZIP="$(mktemp /tmp/realesrgan-XXXXXX.zip)"
    if curl -fsSL -o "$TMP_ZIP" "$REALESRGAN_URL"; then
      mkdir -p "$REALESRGAN_DIR"
      unzip -qo "$TMP_ZIP" -d "$REALESRGAN_DIR"
      # Handle zip extracting into a nested directory if present
      if [ ! -f "$REALESRGAN_BIN" ]; then
        FOUND_BIN="$(find "$REALESRGAN_DIR" -maxdepth 2 -type f -name 'realesrgan-ncnn-vulkan' | head -n 1 || true)"
        if [ -n "$FOUND_BIN" ]; then
          SRC_SUBDIR="$(dirname "$FOUND_BIN")"
          if [ "$SRC_SUBDIR" != "$REALESRGAN_DIR" ]; then
            mv -f "$SRC_SUBDIR"/* "$REALESRGAN_DIR"/
            rmdir "$SRC_SUBDIR" 2>/dev/null || true
          fi
        fi
      fi
      chmod +x "$REALESRGAN_BIN" 2>/dev/null || true
      if [ "$OS_NAME" = "Darwin" ]; then
        xattr -dr com.apple.quarantine "$REALESRGAN_DIR" 2>/dev/null || true
      fi
      echo "  - realesrgan-ncnn-vulkan: installed ($REALESRGAN_BIN)"
    else
      echo "  - realesrgan-ncnn-vulkan: DOWNLOAD FAILED (skill will fall back to Pillow algorithmic enhancement)" >&2
    fi
    rm -f "$TMP_ZIP"
  fi
fi

echo "[setup] Done."
