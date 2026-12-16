<div align="center">
  <img src="assets/icon.png" alt="article-to-docx icon" width="120" />
  <h1>article-to-docx</h1>
  <p>Extract, clean, upscale images, and lightly polish <strong>WeChat Official Account</strong> (<code>mp.weixin.qq.com</code>) and <strong>Zhihu Column</strong> (<code>zhuanlan.zhihu.com/p/&lt;id&gt;</code>) articles into cleanly formatted Word (<code>.docx</code>) documents with full audit reports.</p>
  <p>
    <a href="README.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-F26A4F?style=for-the-badge" alt="简体中文" /></a>
    <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-14213D?style=for-the-badge" alt="English" /></a>
  </p>
</div>

---

## Key Features

1. **High-Fidelity Fetching with Browser Fallback**
   - Automatically detects WeChat Official Account and Zhihu Column URLs, preferring fast HTTP requests and falling back to your local Google Chrome/Chromium when anti-bot checks or login walls appear (reusing session cookies).
   - Supports batch conversion of multiple URLs; one failed article never blocks the rest.
2. **Structural Cleaning & Promo Removal**
   - Strips top/bottom promotional banners, QR/follow cards, decorative inline SVGs, and hidden DOM nodes.
   - Converts Zhihu LaTeX math nodes into native editable Word equations (OMML) while preserving code blocks, tables, blockquotes, and lists.
   - Replaces external audio/video/mini-program embeds with readable placeholder links.
3. **Full-Resolution Image Upgrade & Local AI Super-Resolution**
   - Automatically upgrades WeChat `/640`, `/300`, and `tp=webp` image URLs to `/0` lossless originals and Zhihu `_720w`/`_b` URLs to `_r` originals (falling back to the original URL on failure).
   - Enhances retained static images before building the final `.docx` (keeping originals in `images/` and writing enhanced images with incremental cache to `images_hd/`; animated GIFs are preserved untouched) with selectable target widths:
     - `960px` (Lightweight HD — compact size, great for image-heavy articles & mobile reading)
     - `1280px` (Standard HD, recommended default — balanced sharpness and file size)
     - `1600px` (Ultra HD — ideal for dense architecture diagrams)
     - `2400px` (Max HD — maximum detail retention)
   - Uses local `realesrgan-ncnn-vulkan` 2× super-resolution when available, and gracefully falls back to Pillow `LANCZOS` + `UnsharpMask` sharpening; oversized originals wider than the chosen cap are cleanly downscaled via `LANCZOS`.
4. **Consistent Typography & Light Semantic Polishing**
   - **Font Size & Color**: All body text (paragraphs, lists, blockquotes, inline/block code, metadata, and source notes) uses uniform **10.5pt (Chinese Size 5)**; all text colors are pure **black (`#000000`)**.
   - **Line & Paragraph Spacing**: Headings (`Heading 1–4`) have **0.5-line** space before and after; body paragraphs have **0** space before and after; **1.25× line spacing** throughout; **no horizontal divider lines**.
   - **Heading Hierarchy & Numbering**: Automatically merges split chapter-number/title lines and aligns headings starting from `Heading 2` (`1.`, `1.1`, `1.1.1`).
   - **Full Auditability**: Applies AI-assisted cleanup (`edits.json`) for irrelevant greetings/bios, broken WeChat line wraps, and obvious typos, producing:
     - `<Title>.docx` (polished HD version)
     - `<Title>（原文版）.docx` (cleaned original comparison version)
     - `report.md` (text fidelity ratios, image enhancement log, and every edit recorded)

---

## Installation

### Option 1: Let Your LLM / AI Agent Install It Automatically (Easiest)

If you use an AI coding agent with terminal access (**Antigravity, Claude Code, Cursor, Codex**, etc.), paste either prompt below and let the agent install and initialize everything for you:

- **Install from GitHub Repository**:
  ```text
  Please install the article-to-docx skill from https://github.com/DLA94/article-to-docx:
  1. Clone the repository into .agents/skills/article-to-docx (or globally at ~/.agents/skills/article-to-docx);
  2. Check whether pandoc and rsvg-convert are installed on this machine;
  3. Run `bash <SKILL_DIR>/scripts/setup.sh` to create the Python venv, install dependencies, and set up the local upscaler;
  4. Report the installed path and verification results.
  ```
- **Install from GitHub Release (`.skill` Package)**:
  ```text
  Please download and install this skill package:
  https://github.com/DLA94/article-to-docx/releases/download/v1.0.0/article-to-docx.skill
  Extract it into ~/.agents/skills/article-to-docx and run `bash ~/.agents/skills/article-to-docx/scripts/setup.sh` to initialize dependencies.
  ```

### Option 2: One-Line Install via `skills` CLI

```bash
npx skills add DLA94/article-to-docx
```

### Option 3: Download `.skill` Package from GitHub Releases

1. Download `article-to-docx.skill` from the [Releases page](https://github.com/DLA94/article-to-docx/releases).
2. Import it into any Agent Skills client that supports `.skill` bundles, or unzip it directly into your skills directory:

```bash
unzip article-to-docx.skill -d ~/.agents/skills/
```

### Option 4: Manual `git clone`

Install globally (available across all projects):

```bash
git clone https://github.com/DLA94/article-to-docx.git ~/.agents/skills/article-to-docx
```

Or install into a specific workspace:

```bash
git clone https://github.com/DLA94/article-to-docx.git .agents/skills/article-to-docx
```

---

## Prerequisites & Setup

### System Dependencies
- **Python**: 3.10+
- **Pandoc**: `pandoc` 3.x (required for HTML → `.docx` conversion & style injection)
- **librsvg**: `rsvg-convert` (optional, for SVG images)
- **Google Chrome / Chromium** (optional, for browser fallback on anti-bot / login pages)

On macOS (Homebrew):

```bash
brew install pandoc librsvg
```

### Initialize Virtual Environment & Local Upscaler

Run `scripts/setup.sh` inside the installed skill folder:

```bash
bash scripts/setup.sh
```

This script automatically:
1. Creates `.venv` and installs Python dependencies from `requirements.txt` (`requests`, `beautifulsoup4`, `lxml`, `Pillow`, `playwright`).
2. Checks `pandoc`, `rsvg-convert`, and local Chrome/Chromium.
3. Downloads `realesrgan-ncnn-vulkan` (macOS / Linux) into `~/.cache/article-to-docx/realesrgan/` (if offline or unavailable, runtime enhancement automatically falls back to Pillow).

---

## Usage

### Using in AI Agent Chat

Invoke `/article-to-docx <URL>` or paste any WeChat Official Account / Zhihu Column URL and ask to convert it to Word/docx.

Before running, the agent asks you to confirm 3 preferences:

1. **Header/Footer Template**
   - `A-simple` (default): Single black 10.5pt metadata line below the title.
   - `C-quote`: Blockquote metadata card below the title.
   - `D-footnote`: Clean title straight into body, with source attribution at the end.
2. **Paragraph Indentation**
   - `--indent none` (default): Modern left-aligned paragraphs.
   - `--indent first-line`: Traditional Chinese 2-character first-line indent.
3. **Image HD Enhancement & Resolution Cap**
   - `--hd-images auto --hd-max-width 1280` (default recommended)
   - `--hd-images auto --hd-max-width 960` (compact file size)
   - `--hd-images auto --hd-max-width 1600` (ultra HD for dense diagrams)
   - `--hd-images auto --hd-max-width 2400` (maximum detail)
   - `--hd-images pillow --hd-max-width 1280` (fast algorithmic sharpen)
   - `--hd-images off` (keep downloaded originals untouched)

---

### Standalone CLI Usage

#### Step 1: Extract, clean, and export review blocks

```bash
.venv/bin/python scripts/convert.py extract \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output \
  --template A-simple \
  --indent none \
  --hd-images auto \
  --hd-max-width 1280
```

#### Step 2: Review & write `edits.json` (Optional)

Inspect `blocks.json` following `references/polish-guide.md` and save deletions, merges, heading adjustments, or typo fixes to `edits.json` in the article folder.

#### Step 3: Enhance images, verify layout, and build final `.docx`

```bash
.venv/bin/python scripts/convert.py finalize "./output/<article_dir>"
```

Re-run HD enhancement alone on an existing output directory:

```bash
.venv/bin/python scripts/convert.py enhance "./output/<article_dir>" \
  --hd-images auto --hd-max-width 960 --force-hd
```

#### One-Step Direct Mode (`--no-polish`)

```bash
.venv/bin/python scripts/convert.py run \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280 --no-polish
```

---

## Output Directory Layout

```text
output/2026-xx-xx_<Article_Title>/
├── <Article_Title>.docx             # Final polished & HD-image Word document
├── <Article_Title>（原文版）.docx    # Cleaned original comparison document
├── report.md                        # Fidelity metrics, layout check & edit log
├── images/                          # Downloaded original images
├── images_hd/                       # Enhanced images & cache (when HD enabled)
├── blocks.json                      # Exported structural blocks for review
├── edits.json                       # Review edits list (optional)
├── clean.raw.html                   # Cleaned original HTML
├── clean.html                       # Polished & HD-rewritten HTML
├── article.raw.md / article.md      # Markdown exports
└── state.json                       # Full pipeline state & audit metadata
```

---

## Repository Structure

```text
article-to-docx/
├── SKILL.md                   # Core skill instructions & workflow
├── README.md                  # Chinese documentation
├── README.en.md               # English documentation
├── LICENSE                    # MIT License
├── requirements.txt           # Python dependencies
├── references/
│   └── polish-guide.md        # Guidelines for edits.json light editing
├── assets/
│   ├── icon.png               # Project icon
│   ├── reference.docx         # Pandoc Word reference styles (no indent)
│   ├── reference_indent.docx  # Pandoc Word reference styles (2-char indent)
│   ├── sample/                # Sample preview inputs
│   └── templates/             # A-simple / C-quote / D-footnote fragments
├── scripts/
│   ├── setup.sh               # Venv & external tools bootstrap script
│   ├── convert.py             # CLI entry point (extract / finalize / enhance / run)
│   ├── fetch.py               # HTTP & Chrome browser fetcher
│   ├── extract_wechat.py      # WeChat article extractor
│   ├── extract_zhihu.py       # Zhihu Column & formula extractor
│   ├── clean.py               # HTML denoiser, promo filter & heading inference
│   ├── images.py              # URL HD upgrade & concurrent image downloader
│   ├── enhance_images.py      # Local Real-ESRGAN 2x & Pillow fallback upscaler
│   ├── polish.py              # Heading alignment, punctuation & edit executor
│   ├── build.py               # Pandoc .docx / .md builder
│   ├── verify.py              # Pandoc AST text fidelity (>=99.5%) & layout check
│   ├── report.py              # Audit report generator
│   ├── make_reference_docx.py # Reference .docx style generator
│   ├── templates.py           # Template renderer
│   └── models.py              # Dataclasses & serialization
└── tests/
    ├── fixtures/              # Offline WeChat & Zhihu HTML fixtures
    └── test_clean.py          # Unit test suite
```

---

## Running Unit Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

---

## Environment Variables (Optional)

- `ARTICLE_TO_DOCX_CACHE_DIR`: Override cache directory (stores `chrome-profile` and `realesrgan`; defaults to workspace `.cache/article-to-docx` or `~/.cache/article-to-docx`).
- `REALESRGAN_BIN`: Explicit path to `realesrgan-ncnn-vulkan` binary (with `models/` alongside it).

---

## Notes & Compliance

- **Content Fidelity**: Enforces `>= 99.5%` text fidelity via Pandoc AST comparison and strict image count checks; never invents or alters factual prose.
- **Anti-Bot & Captcha Boundary**: Never bypasses CAPTCHAs or verification gates; when triggered, opens a visible Chrome window for manual completion.
- **Zhihu Scope**: Supports Zhihu Column articles (`zhuanlan.zhihu.com/p/<id>`) only (not Q&A or Ideas).
- **Cloud Platform Rendering**: Online document platforms may re-apply default styles upon `.docx` import; local Word/WPS/Pages preserve all embedded styles accurately.
