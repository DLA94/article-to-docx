# 更新日志（Changelog）

本文件记录 **`article-to-docx`** Skill 的核心功能演进。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与 [语义化版本（SemVer）](https://semver.org/lang/zh-CN/spec/v2.0.0.html) 规范。

<p>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-14213D?style=flat-square" alt="简体中文" /></a>
  <a href="CHANGELOG.en.md"><img src="https://img.shields.io/badge/Language-English-F26A4F?style=flat-square" alt="English" /></a>
  <a href="README.md"><img src="https://img.shields.io/badge/%E6%96%87%E6%A1%A3-README-4B5563?style=flat-square" alt="README" /></a>
  <img src="https://img.shields.io/badge/Skill%20Version-v2.0.0-brightgreen?style=flat-square" alt="v2.0.0" />
</p>

---

## [2.0.0] - 2026-12-21

### ✨ 新增

- **内置浏览器代理回退与 `--html-file` 提取模式**：当微信公众号 HTTP 抓取触发反爬/验证时，`extract` 与 `run` 不再启动本机 Chrome，而是返回结构化 `"status": "blocked"`（含 `site`、`ready_selector`）；新增 `--html-file <path>` 参数，支持由内置浏览器代理（`browser` 子代理 / `/browser`）完成人工验证并提取正文 HTML 后直接解析转换。

### 🔄 变更

- **移除 Playwright 与本机 Chrome 依赖**：从 `requirements.txt` 移除 `playwright`，从 `scripts/setup.sh` 移除本机 Chrome/Chromium 检查，减少环境依赖与安装体积。
- **聚焦微信公众号场景**：将 Skill 标题更新为 `WeChat Article to Docx (article-to-docx)`，明确专注微信公众号文章转换。

### 🗑️ 移除

- **移除知乎专栏提取支持**：删除 `scripts/extract_zhihu.py`、`tests/fixtures/zhihu_sample.html` 及各模块中知乎专栏（`zhuanlan.zhihu.com`）的 URL 识别、外链还原、公式转换、图片 `_r` 升级和对应单测，仅保留微信公众号文章（`mp.weixin.qq.com/s/...`）提取。
- **移除 `--browser` 参数**：`extract` / `run` 移除 `--browser auto|always|never` 参数，由内置浏览器代理 + `--html-file` 替代。

---

## [1.1.0] - 2026-12-17

### ✨ 新增

- **章节层级冲突检测与自动降级**：在排版整理与校验阶段自动检测多级标题编号与层级归属冲突（如 `1.` 内部再次出现 `1.`，或 `h3`/`h4` 与上级章节编号不匹配），自动降级为 `<h3>` / `<h4>` 或加粗段落并重编序号；所有降级明细均以「标题层级冲突降级」写入 `report.md`（不触发正文漂移告警）。
- **多轮排版循环校验闭环（`--max-verify-rounds`）**：`finalize` 与 `run` 新增 `--max-verify-rounds` 参数（默认 `5` 轮），每轮自动执行版式修复（移除 `<hr/>`、空标题/空段落、多余换行、标题层级对齐与冲突降级、标点空格规范化）并调用 `verify_layout` 复验，直至零版式问题收敛或达到最大轮数；逐轮检验日志完整写入 `report.md`。

---

## [1.0.0] - 2026-12-16

### ✨ 新增

- **微信公众号与知乎专栏高保真抓取**：支持 `mp.weixin.qq.com` 与 `zhuanlan.zhihu.com/p/...`；优先轻量 HTTP 抓取，遇到反爬或登录验证时自动回退本机 Chrome 并复用登录态（不绕过验证码）。
- **原图升级与 4 档本地超分高清化**：自动升级微信（`/0`）与知乎（`_r`）无压缩原图；集成 `realesrgan-ncnn-vulkan`（2× 超分）与 Pillow Lanczos + UnsharpMask 回退，支持 `960px` / `1280px` / `1600px` / `2400px` 目标宽度上限与增量缓存，GIF 动画原样保留。
- **自动去引流与原生公式/代码转换**：自动清理头尾推广文案、作者名片、二维码与装饰 SVG；将知乎 LaTeX 公式转为 Word 原生可编辑公式（OMML），完整保留代码块与列表。
- **统一 Word 排版规范与模板体系**：提供 `A-simple`（简洁行）、`C-quote`（引用卡片）、`D-footnote`（文末注）三套模板，支持无缩进/中文首行缩进 2 字符选择，统一五号字（`10.5pt`）、纯黑字体（`#000000`）、`1.25×` 行距、标题段前段后 `0.5` 行、无水平分割线，执行前交互确认配置。
- **双端保真校验与逐条审计报告**：基于 Pandoc AST 执行文本一致率校验（阈值 `≥ 99.5%`）与内嵌图片数量核对，同步输出优化版 `.docx`、原文对照版 `.docx` 与逐条改动对比 `report.md`。

---

[2.0.0]: https://github.com/DLA94/article-to-docx/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/DLA94/article-to-docx/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/DLA94/article-to-docx/releases/tag/v1.0.0
