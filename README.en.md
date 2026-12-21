<div align="center">
  <img src="assets/icon.png" alt="article-to-docx icon" width="120" />
  <h1>WeChat Article to Docx (article-to-docx)</h1>
  <p><strong>Turn WeChat Official Account articles into cleanly formatted, HD-image Word (<code>.docx</code>) documents with full audit reports</strong></p>
  <p>
    <a href="README.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-F26A4F?style=for-the-badge" alt="简体中文" /></a>
    <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-14213D?style=for-the-badge" alt="English" /></a>
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square" alt="License: MIT" /></a>
    <a href="https://github.com/DLA94/article-to-docx/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/Release-v2.0.0-brightgreen.svg?style=flat-square" alt="Release v2.0.0" /></a>
    <a href="CHANGELOG.en.md"><img src="https://img.shields.io/badge/Changelog-v2.0.0-F26A4F?style=flat-square" alt="Changelog" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Pandoc-3.x-4B5563?style=flat-square" alt="Pandoc 3.x" />
    <img src="https://img.shields.io/badge/Source-WeChat-07C160?style=flat-square" alt="WeChat" />
  </p>
  <p>
    <a href="#what-it-does">What It Does</a> ·
    <a href="#installation">Installation</a> ·
    <a href="#prerequisites">Prerequisites</a> ·
    <a href="#usage">Usage</a> ·
    <a href="#output-structure">Output Structure</a> ·
    <a href="#compliance">Notes &amp; Compliance</a> ·
    <a href="CHANGELOG.en.md">Changelog</a>
  </p>
</div>

---

<a id="what-it-does"></a>
## ✨ What It Does & Highlights

Copy-pasting articles from WeChat into Word usually leaves you with **broken anti-hotlink images, promotional QR banners, inconsistent fonts/colors, messy code blocks, and awkward line breaks**. `article-to-docx` automates the entire pipeline and outputs publication-ready `.docx` files:

| Pain Point | Manual Copy & Paste | `article-to-docx` |
|---|---|---|
| **Broken / Blurry Images** | Anti-hotlink errors or low-res thumbnails | Upgrades URLs to `/0` originals + **4-tier local Real-ESRGAN HD upscaling** |
| **Promos & Clutter** | Header/footer ads & QR codes left behind | Automatically strips irrelevant banners & decorative SVGs (**logged in report**) |
| **Inconsistent Styling** | Mixed font sizes, colors, and spacing | Uniform **10.5pt · pure black (`#000000`) · 1.25× line height · 0.5-line headings · no dividers** |
| **Broken Headings** | Split chapter numbers (`01` + title) | Merges split headings and aligns hierarchy from `Heading 2` (`1.`, `1.1`, `1.1.1`) |
| **Code & Media** | Line-numbered messy code & blank videos | Strips line numbers into clean `<pre><code>` and replaces embeds with links |
| **Verifiable Edits** | Hard to spot accidental deletions | Pandoc AST **≥ 99.5% fidelity check** + original comparison `.docx` + `report.md` |

### End-to-End Pipeline

<p align="center">
  <img src="assets/workflow_en.svg" alt="article-to-docx End-to-End Workflow" width="100%" />
</p>

- **Smart Fetch Fallback**: Prefers fast HTTP; when anti-bot gates or verification walls appear, returns `"status": "blocked"` and falls back to the built-in browser agent (`browser` subagent / `/browser`) + `--html-file`.
- **Heading Conflict Auto-Demotion & Verify Loop**: Automatically demotes conflicting nested headings (e.g., `1.` inside `1.`) with full audit entries in `report.md`, and runs a multi-round layout verification loop (default max `5` rounds).
- **4 Selectable Resolution Tiers**: Choose `960px`, `1280px`, `1600px`, or `2400px` max width — smaller images are upscaled 2×, oversized originals are cleanly downscaled to keep `.docx` compact, and animated GIFs stay untouched.
- **3 Ready-to-Use Templates**: `A-simple` (compact metadata line), `C-quote` (blockquote card), and `D-footnote` (end-of-article source note).

---

<a id="installation"></a>
## 📦 Installation

### Option 1: Let Your LLM / AI Agent Install It Automatically (Recommended)

Using **Antigravity, Claude Code, Cursor, or Codex**? Paste the prompt below and let your AI agent clone, check dependencies, and initialize the environment for you:

```text
Please install the article-to-docx skill from https://github.com/DLA94/article-to-docx:
1. Clone the repository into .agents/skills/article-to-docx (or globally at ~/.agents/skills/article-to-docx);
2. Check whether pandoc and rsvg-convert are installed on this machine;
3. Run `bash <SKILL_DIR>/scripts/setup.sh` to create the Python venv, install dependencies, and set up the local upscaler;
4. Report the installed path and verification results.
```

<details>
<summary>Or let your AI Agent install directly from the GitHub Release <code>.skill</code> bundle</summary>

```text
Please download and install this skill package:
https://github.com/DLA94/article-to-docx/releases/download/v2.0.0/article-to-docx.skill
Extract it into ~/.agents/skills/article-to-docx and run `bash ~/.agents/skills/article-to-docx/scripts/setup.sh` to initialize dependencies.
```

</details>

### Option 2: One-Line Install via `skills` CLI

```bash
npx skills add DLA94/article-to-docx
```

### Option 3: Import `.skill` Package from Releases

Download `article-to-docx.skill` from [GitHub Releases](https://github.com/DLA94/article-to-docx/releases) and import it into your Agent Skills client, or unzip it directly:

```bash
unzip article-to-docx.skill -d ~/.agents/skills/
```

### Option 4: Manual `git clone`

```bash
# Global install (all projects)
git clone https://github.com/DLA94/article-to-docx.git ~/.agents/skills/article-to-docx

# Or workspace install (current project only)
git clone https://github.com/DLA94/article-to-docx.git .agents/skills/article-to-docx
```

---

<a id="prerequisites"></a>
## ⚙️ Prerequisites & Setup

| Dependency | Requirement | Purpose |
|---|---|---|
| **Python** | `3.10+` | Runs extraction, cleaning, HD enhancement, and verification scripts |
| **Pandoc** | `3.x` (Required) | Converts HTML → `.docx` with reference styles and AST fidelity checks |
| **librsvg** | `rsvg-convert` (Optional) | Rasterizes inline/external SVG diagrams into PNG |
| **Built-in Browser Agent** | Provided by host (Optional) | Fallback fetch via `browser` subagent / `/browser` when HTTP requests are blocked |

**1. Install system tools (macOS example):**

```bash
brew install pandoc librsvg
```

**2. Bootstrap `.venv` & local AI upscaler:**

```bash
bash scripts/setup.sh
```

> [!TIP]
> `setup.sh` creates an isolated `.venv` (`requests`, `beautifulsoup4`, `lxml`, `Pillow`) and downloads `realesrgan-ncnn-vulkan` (macOS / Linux) to `~/.cache/article-to-docx/realesrgan/`. If offline, runtime enhancement automatically falls back to Pillow `LANCZOS` + `UnsharpMask`. Blocked-page fallback uses the built-in browser agent with `--html-file`, so neither Playwright nor a local browser install is required.

---

<a id="usage"></a>
## 🚀 Usage Guide

### In AI Agent Chat

Invoke `/article-to-docx <URL>` or paste any WeChat Official Account link and ask to convert it to Word/docx. Before running, the agent asks you to confirm 3 preferences:

| Preference | Options | Description |
|---|---|---|
| **Template** | `A-simple` *(default)* / `C-quote` / `D-footnote` | Compact metadata line / blockquote card / endnote |
| **Indentation** | `--indent none` *(default)* / `--indent first-line` | Left-aligned modern layout / 2-char Chinese first-line indent |
| **Image HD Tier** | `960px` / `1280px` *(default)* / `1600px` / `2400px` / `pillow` / `off` | Real-ESRGAN 2× upscaling (`960px` minimizes output `.docx` size) |

### Standalone CLI

```bash
# 1. Extract, clean, and export review blocks (blocks.json)
.venv/bin/python scripts/convert.py extract \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280

# 2. (Optional) Write edits.json per references/polish-guide.md, then run HD + multi-round verify (max 5 rounds)
.venv/bin/python scripts/convert.py finalize "./output/<article_dir>" --max-verify-rounds 5

# One-step direct mode (skip semantic polish & heading renumbering)
.venv/bin/python scripts/convert.py run \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280 --no-polish
```

<details>
<summary>Advanced: Re-run HD resolution, environment variables & unit tests</summary>

- **Re-scale / re-enhance an existing output folder**:
  ```bash
  .venv/bin/python scripts/convert.py enhance "./output/<article_dir>" \
    --hd-images auto --hd-max-width 960 --force-hd
  ```
- **Optional Environment Variables**:
  - `ARTICLE_TO_DOCX_CACHE_DIR`: Override cache directory for `realesrgan`.
  - `REALESRGAN_BIN`: Explicit path to `realesrgan-ncnn-vulkan` (with `models/` alongside it).
- **Run Unit Tests**:
  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

</details>

---

<a id="output-structure"></a>
## 📂 Output Structure

Each converted article is saved in its own `<date>_<title>` folder under `--out`:

```text
output/2026-xx-xx_<Article_Title>/
├── <Article_Title>.docx             # Final polished & HD-image Word document
├── <Article_Title>（原文版）.docx    # Cleaned original comparison document
├── report.md                        # Fidelity check, image log & edit audit table
├── images/                          # Original downloaded images
├── images_hd/                       # Enhanced images & incremental cache
├── blocks.json                      # Structural blocks for review
├── edits.json                       # Review edits list (optional)
├── clean.raw.html / clean.html      # Cleaned raw & final HTML
├── article.raw.md / article.md      # Markdown exports
└── state.json                       # Full pipeline state & audit metadata
```

<details>
<summary>Repository Source Layout</summary>

```text
article-to-docx/
├── SKILL.md                   # Core skill instructions & workflow (v2.0.0)
├── CHANGELOG.md / CHANGELOG.en.md # Bilingual changelog (ZH / EN)
├── README.md / README.en.md   # Bilingual documentation
├── LICENSE                    # MIT License
├── requirements.txt           # Python dependencies
├── references/polish-guide.md # Light editing & edits.json guidelines
├── assets/                    # icon.png, Pandoc reference .docx styles, A/C/D templates
├── scripts/                   # setup, extract, clean, images, enhance_images, polish, build, verify, report
└── tests/                     # Offline HTML fixtures & unit tests
```

</details>

---

<a id="compliance"></a>
## 🛡️ Notes & Compliance

> [!IMPORTANT]
> - **Content Fidelity**: Enforces `>= 99.5%` text fidelity via Pandoc AST comparison and image count checks; only irrelevant header/footer promos and bios are removed — factual prose is never altered or fabricated.
> - **Anti-Bot & Captcha Boundary**: Never bypasses CAPTCHAs or verification gates; when triggered, `extract` returns `"status": "blocked"` and delegates to the built-in browser agent (`browser` subagent / `/browser`) for manual completion before retrying with `--html-file`.

> [!NOTE]
> - **Supported URLs**: WeChat Official Account articles (`mp.weixin.qq.com/s/...`) only.
> - **Cloud Document Rendering**: Local Word, WPS, and Pages preserve all 10.5pt black typography and spacing; online cloud editors may re-apply default theme styles upon import.
