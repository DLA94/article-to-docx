# Changelog

All notable feature changes to the **`article-to-docx`** skill are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<p>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-F26A4F?style=flat-square" alt="简体中文" /></a>
  <a href="CHANGELOG.en.md"><img src="https://img.shields.io/badge/Language-English-14213D?style=flat-square" alt="English" /></a>
  <a href="README.en.md"><img src="https://img.shields.io/badge/Docs-README-4B5563?style=flat-square" alt="README" /></a>
  <img src="https://img.shields.io/badge/Skill%20Version-v2.0.0-brightgreen?style=flat-square" alt="v2.0.0" />
</p>

---

## [2.0.0] - 2026-12-21

### ✨ Added

- **Built-in Browser Agent Fallback & `--html-file` Extraction Mode**: When WeChat HTTP fetching hits anti-bot or verification gates, `extract` and `run` no longer launch a local Chrome instance; instead, they return a structured `"status": "blocked"` result (with `site` and `ready_selector`). Added `--html-file <path>` so HTML extracted after manual verification via the built-in browser agent (`browser` subagent / `/browser`) can be parsed directly.

### 🔄 Changed

- **Dropped Playwright & Local Chrome Dependencies**: Removed `playwright` from `requirements.txt` and removed the local Chrome/Chromium check from `scripts/setup.sh`, shrinking setup footprint and dependencies.
- **Focused on WeChat Official Account Articles**: Updated the skill title to `WeChat Article to Docx (article-to-docx)` to reflect its WeChat-only scope.

### 🗑️ Removed

- **Removed Zhihu Column Extraction Support**: Deleted `scripts/extract_zhihu.py`, `tests/fixtures/zhihu_sample.html`, and all Zhihu Column (`zhuanlan.zhihu.com`) URL classification, link unwrapping, formula conversion, `_r` image upgrade logic, and related unit tests — keeping WeChat Official Account (`mp.weixin.qq.com/s/...`) extraction only.
- **Removed `--browser` Flag**: Removed `--browser auto|always|never` from `extract` / `run`, replaced by the built-in browser agent + `--html-file` workflow.

---

## [1.1.0] - 2026-12-17

### ✨ Added

- **Heading Hierarchy Conflict Detection & Auto-Demotion**: Automatically detects numbering and parent-child ownership conflicts across heading levels during layout polishing and verification (e.g., `1.` nested inside `1.`, or `h3`/`h4` numbering mismatched with its parent section), demotes conflicting headings to `<h3>` / `<h4>` or bold paragraphs with renumbered prefixes, and logs every demotion in `report.md` without triggering text-drift warnings.
- **Multi-Round Layout Verification & Auto-Repair Loop (`--max-verify-rounds`)**: Added `--max-verify-rounds` (default `5`) to `finalize` and `run`. Each round automatically runs layout repairs (removing `<hr/>`, empty headings/paragraphs, extra line breaks, heading alignment/conflict demotion, and CJK punctuation/spacing normalization) and re-checks with `verify_layout` until zero issues remain or the round limit is reached, recording per-round logs in `report.md`.

---

## [1.0.0] - 2026-12-16

### ✨ Added

- **High-Fidelity WeChat & Zhihu Extraction**: Supports `mp.weixin.qq.com` and `zhuanlan.zhihu.com/p/...` articles via fast HTTP first, automatically falling back to local Chrome/Chromium with reusable login session cookies when anti-bot or login walls appear (never bypassing CAPTCHAs).
- **Original Image Upgrades & 4-Tier Local HD Upscaling**: Upgrades WeChat (`/0`) and Zhihu (`_r`) image URLs to uncompressed originals; integrates `realesrgan-ncnn-vulkan` (2× super-resolution) with Pillow Lanczos + UnsharpMask fallback, supporting `960px` / `1280px` / `1600px` / `2400px` max-width targets and incremental caching while preserving animated GIFs.
- **Promo Stripping & Native Math / Code Support**: Automatically removes header/footer promotional copy, author bios, QR codes, and decorative SVGs; converts Zhihu LaTeX formulas into native editable Word equations (OMML) and preserves code blocks and lists.
- **Uniform Word Typography & Templates**: Ships three templates (`A-simple`, `C-quote`, `D-footnote`), selectable paragraph indent (`none` / `first-line`), uniform `10.5pt` body text, pure black (`#000000`) font color, `1.25×` line spacing, `0.5`-line heading spacing, and zero horizontal dividers, confirmed interactively before execution.
- **Dual-End Fidelity Verification & Audit Report**: Verifies `>= 99.5%` text fidelity and image counts via Pandoc AST comparison, outputting the polished `.docx`, original comparison `.docx`, and line-by-line `report.md`.

---

[2.0.0]: https://github.com/DLA94/article-to-docx/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/DLA94/article-to-docx/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/DLA94/article-to-docx/releases/tag/v1.0.0
