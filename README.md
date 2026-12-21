<div align="center">
  <img src="assets/icon.png" alt="article-to-docx icon" width="120" />
  <h1>WeChat Article to Docx (article-to-docx)</h1>
  <p><strong>把微信公众号文章，一键变成排版统一、图片高清、可审计的 Word（<code>.docx</code>）文档</strong></p>
  <p>
    <a href="README.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-14213D?style=for-the-badge" alt="简体中文" /></a>
    <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-F26A4F?style=for-the-badge" alt="English" /></a>
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square" alt="License: MIT" /></a>
    <a href="https://github.com/DLA94/article-to-docx/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/Release-v2.0.0-brightgreen.svg?style=flat-square" alt="Release v2.0.0" /></a>
    <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/Changelog-v2.0.0-F26A4F?style=flat-square" alt="Changelog" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Pandoc-3.x-4B5563?style=flat-square" alt="Pandoc 3.x" />
    <img src="https://img.shields.io/badge/Source-WeChat-07C160?style=flat-square" alt="WeChat" />
  </p>
  <p>
    <a href="#what-it-does">能干什么</a> ·
    <a href="#installation">安装方法</a> ·
    <a href="#prerequisites">环境依赖</a> ·
    <a href="#usage">使用指南</a> ·
    <a href="#output-structure">输出结构</a> ·
    <a href="#compliance">注意事项与合规边界</a> ·
    <a href="CHANGELOG.md">更新日志</a>
  </p>
</div>

---

<a id="what-it-does"></a>
## ✨ 它能干什么 & 核心亮点

直接从网页复制公众号文章到 Word，往往会遇到**图片防盗链失效、二维码广告混杂、标题编号错乱、代码块格式丢失、字号颜色五花八门**等问题。`article-to-docx` 将整套流程自动化，直接输出可直接阅读、归档或导入云文档平台的规范 `.docx`：

| 常见痛点 | 传统复制粘贴 | `article-to-docx` |
|---|---|---|
| **图片失效 / 模糊** | 外链防盗链裂图，或仅保存缩略图 | 自动升级 `/0` 原图，支持 **4 档本地 Real-ESRGAN 超分高清化** |
| **推广引流混杂** | 头尾关注引导、名片、二维码需手动删 | 自动识别剔除头尾引流与装饰 SVG，**每一处删除均记入报告** |
| **排版样式混乱** | 字号、行距、颜色、首行缩进不统一 | **五号字（10.5pt）· 纯黑（`#000000`）· 1.25× 行距 · 标题 0.5 行 · 无分割线** |
| **章节层级错乱** | `01` 与标题分两行、编号风格不一 | 自动合并分拆标题，从二级标题起统一为 `1.` / `1.1` / `1.1.1` |
| **代码块与媒体** | 代码带行号且格式混乱，视频/小程序空白 | 自动去行号并规范 `<pre><code>`，多媒体替换为原文占位链接 |
| **修改是否可核验** | 改完不知改了哪里，可能漏字 | Pandoc AST **≥ 99.5% 保真校验** + 原文对照版 + 逐条审计 `report.md` |

### 核心工作流

<p align="center">
  <img src="assets/workflow_zh.svg" alt="article-to-docx 核心工作流" width="100%" />
</p>

- **智能抓取回退**：优先轻量 HTTP；遇到反爬或验证拦截时返回 `"status": "blocked"`，改由内置浏览器代理（`browser` 子代理 / `/browser`）打开页面并支持人工完成验证，提取 HTML 后经 `--html-file` 继续解析。
- **冲突自动降级与循环校验**：章节层级发生冲突（如 `1.` 内部又出现 `1.`）时自动降级并记入 `report.md`；内置多轮排版循环校验（默认最多 `5` 轮）直至结构完全通过。
- **四档清晰度任选**：支持 `960px` / `1280px` / `1600px` / `2400px` 目标宽度上限，低分图自动 2× 超分、高分原图自动等比适配以控制体积；GIF 动画原样保留。
- **三套开箱即用模板**：`A-simple`（简洁行）、`C-quote`（引用卡片）、`D-footnote`（文末注），执行前交互确认模板、缩进与清晰度档位。

---

<a id="installation"></a>
## 📦 安装方法

### 方式一：直接让大模型 / AI Agent 自动安装（推荐）

如果您正在使用 **Antigravity、Claude Code、Cursor、Codex** 等具备终端能力的 AI 助手，直接把下方提示词发给大模型即可全自动完成安装与初始化：

```text
请帮我从 GitHub 仓库 https://github.com/DLA94/article-to-docx 安装 article-to-docx 这个 skill：
1. 将仓库克隆到当前工作区的 .agents/skills/article-to-docx（或全局 ~/.agents/skills/article-to-docx）；
2. 检查本机是否已安装 pandoc 与 rsvg-convert；
3. 运行 bash <SKILL_DIR>/scripts/setup.sh 完成 Python 虚拟环境、依赖和本地超分工具的初始化；
4. 完成后告诉我安装路径和验证结果。
```

<details>
<summary>也可以让大模型直接从 GitHub Release 安装 <code>.skill</code> 包（点击展开提示词）</summary>

```text
请帮我下载并安装这个 skill 安装包：
https://github.com/DLA94/article-to-docx/releases/download/v2.0.0/article-to-docx.skill
请将其解压安装到 ~/.agents/skills/article-to-docx，并执行 bash ~/.agents/skills/article-to-docx/scripts/setup.sh 完成依赖初始化。
```

</details>

### 方式二：通过 `skills` CLI 一键安装

```bash
npx skills add DLA94/article-to-docx
```

### 方式三：下载 `.skill` 安装包导入

从 [GitHub Releases](https://github.com/DLA94/article-to-docx/releases) 下载 `article-to-docx.skill` 导入支持 `.skill` 的客户端，或直接解压到您的 Skills 目录：

```bash
unzip article-to-docx.skill -d ~/.agents/skills/
```

### 方式四：手动 `git clone`

```bash
# 全局安装（对所有项目生效）
git clone https://github.com/DLA94/article-to-docx.git ~/.agents/skills/article-to-docx

# 或工作区安装（仅当前项目生效）
git clone https://github.com/DLA94/article-to-docx.git .agents/skills/article-to-docx
```

---

<a id="prerequisites"></a>
## ⚙️ 环境依赖与初始化

| 依赖项 | 要求 | 用途说明 |
|---|---|---|
| **Python** | `3.10+` | 运行提取、清洗、高清化与校验脚本 |
| **Pandoc** | `3.x`（必须） | HTML → `.docx` 转换、样式注入与 AST 文本校验 |
| **librsvg** | `rsvg-convert`（可选） | 将正文中的矢量 SVG 转为高清 PNG |
| **内置浏览器代理** | 宿主环境提供（可选） | HTTP 被拦截或需人工验证时的回退抓取（`browser` 子代理 / `/browser`） |

**1. 安装系统依赖（macOS 示例）：**

```bash
brew install pandoc librsvg
```

**2. 一键初始化独立 `.venv` 与本地超分工具：**

```bash
bash scripts/setup.sh
```

> [!TIP]
> `setup.sh` 会创建隔离的 `.venv` 安装 Python 依赖（`requests`、`beautifulsoup4`、`lxml`、`Pillow`），并在 macOS / Linux 下自动下载 `realesrgan-ncnn-vulkan` 到 `~/.cache/article-to-docx/realesrgan/`。若处于离线环境，运行时会自动无缝回退 Pillow 算法高清化。网页被拦截时由内置浏览器代理配合 `--html-file` 处理，无需安装 Playwright 或本机浏览器依赖。

---

<a id="usage"></a>
## 🚀 使用指南

### 在 AI Agent 对话中使用

在对话中发送 `/article-to-docx <文章链接>`，或直接贴出微信公众号链接并说明“转为 Word 文档”即可触发。执行前 Agent 会引导确认 3 项偏好：

| 选项 | 可选值 | 说明 |
|---|---|---|
| **输出模板** | `A-simple` *(默认)* / `C-quote` / `D-footnote` | 简洁行 / 引用卡片 / 文末注（均为黑色五号字） |
| **段落首行缩进** | `--indent none` *(默认)* / `--indent first-line` | 现代左对齐（适合屏幕） / 中文首行缩进 2 字符 |
| **图片高清化档位** | `960px` / `1280px` *(默认)* / `1600px` / `2400px` / `pillow` / `off` | `auto` 模式调用 Real-ESRGAN 超分（`960px` 体积最轻量） |

### 命令行独立运行

```bash
# 1. 抓取、清洗并导出待审校块 (blocks.json)
.venv/bin/python scripts/convert.py extract \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280

# 2. （可选）按 references/polish-guide.md 编写 edits.json 后，执行高清化与循环校验（默认最多 5 轮）
.venv/bin/python scripts/convert.py finalize "./output/<文章目录>" --max-verify-rounds 5

# 一步直出模式（跳过语义润色与标题序号改动）
.venv/bin/python scripts/convert.py run \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280 --no-polish
```

<details>
<summary>高级用法：单独调整高清分辨率、环境变量与单元测试</summary>

- **对已转换目录重新调整图片分辨率并重建 `.docx`**：
  ```bash
  .venv/bin/python scripts/convert.py enhance "./output/<文章目录>" \
    --hd-images auto --hd-max-width 960 --force-hd
  ```
- **可选环境变量**：
  - `ARTICLE_TO_DOCX_CACHE_DIR`：自定义缓存目录（存放 `realesrgan`，默认为工作区 `.cache/article-to-docx` 或 `~/.cache/article-to-docx`）。
  - `REALESRGAN_BIN`：手动指定 `realesrgan-ncnn-vulkan` 可执行文件路径（同级需包含 `models/`）。
- **运行单元测试**：
  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

</details>

---

<a id="output-structure"></a>
## 📂 输出结构

每篇文章会在 `--out` 目录下按 `发布日期_文章标题` 生成独立文件夹：

```text
output/2026-xx-xx_文章标题/
├── <文章标题>.docx              # 排版优化 + 高清图片版（主交付文档）
├── <文章标题>（原文版）.docx     # 清洗去引流后的原文对照版
├── report.md                    # 保真校验指标、图片处理明细与逐条改动对比表
├── images/                      # 下载的原图
├── images_hd/                   # 高清化处理后图片及增量缓存
├── blocks.json                  # 结构化待审校块清单
├── edits.json                   # AI 审校修改清单（可选）
├── clean.raw.html / clean.html  # 清洗前后 HTML
├── article.raw.md / article.md  # Markdown 副本
└── state.json                   # 全流程状态与校验记录
```

<details>
<summary>查看仓库源码目录结构</summary>

```text
article-to-docx/
├── SKILL.md                   # Skill 主指令与工作流定义（v2.0.0）
├── CHANGELOG.md / CHANGELOG.en.md # 中 / 英文更新日志
├── README.md / README.en.md   # 中 / 英文说明文档
├── LICENSE                    # MIT 许可证
├── requirements.txt           # Python 依赖清单
├── references/polish-guide.md # edits.json 轻度润色规范
├── assets/                    # icon.png、Word 基准模板、A/C/D 页眉页脚模板
├── scripts/                   # setup / extract / clean / images / enhance_images / polish / build / verify / report
└── tests/                     # 离线 HTML 样例与单元测试
```

</details>

---

<a id="compliance"></a>
## 🛡️ 注意事项与合规边界

> [!IMPORTANT]
> - **内容忠实底线**：内置基于 Pandoc AST 的双端文本一致率校验（阈值 `≥ 99.5%`）与内嵌图片数量核对；仅清理与核心主题无关的头尾推广/署名，绝不编造事实或改写原意。
> - **反爬与验证边界**：不包含任何绕过或自动破解验证码的逻辑；遇到微信「环境异常」或安全验证时，`extract` 返回 `"status": "blocked"`，改由内置浏览器代理（`browser` 子代理 / `/browser`）打开页面交由用户手动完成验证，再通过 `--html-file` 继续解析。

> [!NOTE]
> - **链接支持范围**：仅支持微信公众号文章（`mp.weixin.qq.com/s/...`）。
> - **云文档导入差异**：本地 Word、WPS、Pages 可完整保留五号字、纯黑字体与行距；部分在线云文档导入 `.docx` 时可能会按平台默认主题重置部分样式，最终效果以目标平台为准。
