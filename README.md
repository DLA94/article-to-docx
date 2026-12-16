<div align="center">
  <img src="assets/icon.png" alt="article-to-docx icon" width="120" />
  <h1>article-to-docx</h1>
  <p>将<strong>微信公众号文章</strong>（<code>mp.weixin.qq.com</code>）与<strong>知乎专栏文章</strong>（<code>zhuanlan.zhihu.com/p/&lt;id&gt;</code>）高保真提取、清洗去引流、图像高清化处理并轻度排版润色，输出可直接阅读、归档或导入各类文档平台的 Word（<code>.docx</code>）文档包与逐条改动核验报告。</p>
  <p>
    <a href="README.md"><img src="https://img.shields.io/badge/%E8%AF%AD%E8%A8%80-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-14213D?style=for-the-badge" alt="简体中文" /></a>
    <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-F26A4F?style=for-the-badge" alt="English" /></a>
  </p>
</div>

---

## 核心特性

1. **高保真抓取与智能回退**
   - 自动识别微信公众号与知乎专栏链接，优先使用轻量 HTTP 抓取；遇到反爬或需登录验证时自动切换本机 Chrome（支持人工完成验证并复用登录态）。
   - 支持批量传入多篇文章链接，单篇异常不影响批内其余文章处理。
2. **结构清洗与无关引流剔除**
   - 自动剔除文首/文末推荐阅读、公众号二维码/名片引流图、装饰性内联 SVG 与隐藏节点。
   - 自动将知乎 LaTeX 公式节点转为 Word 原生可编辑公式（OMML），完整保留代码块、表格、引用块与列表。
   - 外部音频、视频、小程序等非图文组件自动替换为可读占位说明与链接。
3. **原图拉取与本地 AI 图片高清化（支持多档位分辨率）**
   - 下载阶段自动将微信 `/640`、`/300` 及 `tp=webp` 链接升级为 `/0` 无压缩原图，将知乎 `_720w` / `_b` 升级为 `_r` 原图（失败自动回退原 URL）。
   - 支持在发布最终 `.docx` 前对保留静图做高清化处理（原图保留在 `images/`，高清图输出至 `images_hd/` 并带增量缓存；GIF 动画原样保留）：
     - `960px`（轻量高清，适合多图长文与移动端阅读）
     - `1280px`（标准高清，默认推荐，清晰度与体积均衡）
     - `1600px`（超清，适合细密架构图）
     - `2400px`（极致高清，最大细节保留）
   - 优先调用本地 `realesrgan-ncnn-vulkan` 2× 超分；若环境未安装或无 GPU 支持，自动平滑回退 Pillow `LANCZOS` + `UnsharpMask` 锐化；超过所选宽度上限的高分原图会自动等比缩放适配以控制 `.docx` 体积。
4. **严格一致的排版与轻度语义优化**
   - **字体与颜色规范**：正文（含普通段落、列表、引用、行内/块级代码、元信息与文末来源注）统一为**五号字（10.5pt）**；全文所有文字颜色统一为**纯黑色（`#000000`）**。
   - **行距与段间距规范**：标题（Heading 1–4）段前段后各 **0.5 行**，正文段前段后为 **0 行**，全文采用 **1.25 倍行距**；全篇**不使用任何水平分割线**。
   - **层级与编号对齐**：自动合并分列两行的纯章节序号与章节名，从二级标题（`h2`）起按 `1.` / `1.1` / `1.1.1` 规范层级与编号。
   - **语义润色与全量审计**：结合 AI 审校清单（`edits.json`）清理开头/结尾与核心内容无关的介绍、修正误判标题、合并人工断段与错别字，最终输出：
     - `<标题>.docx`（排版优化高清版）
     - `<标题>（原文版）.docx`（清洗后原文对照版）
     - `report.md`（含文本一致率、图片处理明细与逐条改动对照表）

---

## 安装方法

### 方式一：直接让大模型 / AI Agent 自动安装（最简单）

如果您正在使用 **Antigravity、Claude Code、Cursor、Codex** 等具备终端能力的 AI 编程助手，无需手动敲命令，直接把下面任意一段提示词发给大模型即可自动完成安装与环境初始化：

- **从 GitHub 仓库自动安装并初始化环境**：
  ```text
  请帮我从 GitHub 仓库 https://github.com/DLA94/article-to-docx 安装 article-to-docx 这个 skill：
  1. 将仓库克隆到当前工作区的 .agents/skills/article-to-docx（或全局 ~/.agents/skills/article-to-docx）；
  2. 检查本机是否已安装 pandoc 与 rsvg-convert；
  3. 运行 bash <SKILL_DIR>/scripts/setup.sh 完成 Python 虚拟环境、依赖和本地超分工具的初始化；
  4. 完成后告诉我安装路径和验证结果。
  ```
- **从 GitHub Release 安装包（`.skill`）自动安装**：
  ```text
  请帮我下载并安装这个 skill 安装包：
  https://github.com/DLA94/article-to-docx/releases/download/v1.0.0/article-to-docx.skill
  请将其解压安装到 ~/.agents/skills/article-to-docx，并执行 bash ~/.agents/skills/article-to-docx/scripts/setup.sh 完成依赖初始化。
  ```

### 方式二：通过 `skills` CLI 一键安装

```bash
npx skills add DLA94/article-to-docx
```

### 方式三：从 GitHub Releases 下载 `.skill` 安装包导入

1. 前往本仓库 [Releases 页面](https://github.com/DLA94/article-to-docx/releases) 下载最新的 `article-to-docx.skill` 安装包。
2. 在支持 Agent Skills / `.skill` 格式的客户端中导入该文件，或直接解压到您的 Skills 目录（本质为标准 ZIP 归档）：

```bash
unzip article-to-docx.skill -d ~/.agents/skills/
```

### 方式四：通过 `git clone` 手动安装

安装到全局 skills 目录（对所有项目生效）：

```bash
git clone https://github.com/DLA94/article-to-docx.git ~/.agents/skills/article-to-docx
```

或安装到当前项目工作区（仅对当前项目生效）：

```bash
git clone https://github.com/DLA94/article-to-docx.git .agents/skills/article-to-docx
```

---

## 环境依赖与初始化

### 系统依赖
- **Python**：3.10 及以上
- **Pandoc**：`pandoc` 3.x（必须，用于 HTML → `.docx` 与样式注入）
- **librsvg**：`rsvg-convert`（可选，用于转换 SVG 图片）
- **Google Chrome / Chromium**（可选，用于在 HTTP 被拦截或需要登录时执行浏览器抓取回退）

macOS（Homebrew）安装系统依赖示例：

```bash
brew install pandoc librsvg
```

### 一键初始化 Python 虚拟环境与本地超分工具

进入安装后的 skill 目录执行 `scripts/setup.sh`：

```bash
bash scripts/setup.sh
```

初始化脚本会自动完成：
1. 创建独立 `.venv` 并安装 `requirements.txt` 中的 Python 依赖（`requests`、`beautifulsoup4`、`lxml`、`Pillow`、`playwright`）。
2. 检查 `pandoc`、`rsvg-convert` 与本机 Chrome/Chromium。
3. 在 macOS / Linux 下自动下载本地离线 AI 超分工具 `realesrgan-ncnn-vulkan` 到 `~/.cache/article-to-docx/realesrgan/`（如网络受限下载失败，运行时会自动回退 Pillow 算法高清化，不影响正常使用）。

---

## 使用指南

### 在 AI Agent 对话中使用

安装后，在对话中直接输入 `/article-to-docx <文章链接>` 或发送微信公众号 / 知乎专栏链接并要求转为 Word 文档即可触发。

在开始转换前，Agent 会引导确认 3 项偏好配置：

1. **输出模板**
   - `A-simple`（简洁行，默认）：一级标题下方一行黑色五号字展示来源/作者、发布日期与原文链接。
   - `C-quote`（引用卡片）：一级标题下方使用引用块卡片分条展示元信息。
   - `D-footnote`（文末注）：开头仅保留一级标题直入正文，文末附上来源声明与原文链接。
2. **段落首行缩进**
   - `--indent none`（取消首行缩进，默认）：现代左对齐排版，适合屏幕与云文档阅读。
   - `--indent first-line`（保留首行缩进）：中文传统首行缩进 2 字符排版。
3. **图片高清化与目标分辨率**
   - `--hd-images auto --hd-max-width 1280`：标准高清（默认推荐，清晰度与体积均衡）。
   - `--hd-images auto --hd-max-width 960`：轻量高清（适合多图长文，显著压缩体积）。
   - `--hd-images auto --hd-max-width 1600`：超清（适合细密架构图、流程图）。
   - `--hd-images auto --hd-max-width 2400`：极致高清（保留最高细节）。
   - `--hd-images pillow --hd-max-width 1280`：纯算法轻量高清化（极速）。
   - `--hd-images off`：不放大，保留抓取原图。

---

### 命令行独立运行（三步工作流 / 一步直出）

#### 第一步：抓取、清洗并导出审校块

```bash
.venv/bin/python scripts/convert.py extract \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output \
  --template A-simple \
  --indent none \
  --hd-images auto \
  --hd-max-width 1280
```

#### 第二步：核对或编写 `edits.json`（可选）

根据 `references/polish-guide.md` 规范审校文章目录下的 `blocks.json`，将需要删减的无关内容、合并断段、修正错别字或标题层级调整写入同目录下的 `edits.json`。

#### 第三步：执行图片高清化、排版检验并生成最终 `.docx`

```bash
.venv/bin/python scripts/convert.py finalize "./output/<文章目录>"
```

若需要对已有输出目录单独调整高清化档位并重建 `.docx`：

```bash
.venv/bin/python scripts/convert.py enhance "./output/<文章目录>" \
  --hd-images auto --hd-max-width 960 --force-hd
```

#### 一步直出模式（不做语义润色与标题序号改动）

```bash
.venv/bin/python scripts/convert.py run \
  "https://mp.weixin.qq.com/s/xxxxxx" \
  --out ./output --template A-simple --indent none \
  --hd-images auto --hd-max-width 1280 --no-polish
```

---

## 输出目录结构

每次转换会在 `--out` 目录下以 `发布日期_文章标题` 创建独立目录：

```text
output/2026-xx-xx_文章标题/
├── <文章标题>.docx              # 最终排版优化 + 高清图片版 Word 文档
├── <文章标题>（原文版）.docx     # 清洗去引流后的原文对照版 Word 文档
├── report.md                    # 保真度校验、排版检测与逐条修改审计报告
├── images/                      # 原图下载目录
├── images_hd/                   # 高清化处理后图片及缓存（启用 hd 时生成）
├── blocks.json                  # 待审校结构块清单
├── edits.json                   # AI 审校修改清单（可选）
├── clean.raw.html               # 清洗后原文 HTML
├── clean.html                   # 排版优化与高清图替换后的 HTML
├── article.raw.md / article.md  # 对应 Markdown 副本
└── state.json                   # 全流程状态与校验记录
```

---

## 仓库目录结构

```text
article-to-docx/
├── SKILL.md                   # Skill 主指令与工作流定义
├── README.md                  # 中文说明文档
├── README.en.md               # English Documentation
├── LICENSE                    # MIT 开源许可证
├── requirements.txt           # Python 依赖清单
├── references/
│   └── polish-guide.md        # 轻度排版润色与 edits.json 编写规范
├── assets/
│   ├── icon.png               # 项目图标
│   ├── reference.docx         # Word 样式基准模板（无缩进）
│   ├── reference_indent.docx  # Word 样式基准模板（中文首行缩进 2 字符）
│   ├── sample/                # 模板预览示例文档
│   └── templates/             # A-simple / C-quote / D-footnote 页眉页脚片段
├── scripts/
│   ├── setup.sh               # 一键初始化 .venv 与外部工具脚本
│   ├── convert.py             # CLI 主入口（extract / finalize / enhance / run）
│   ├── fetch.py               # HTTP 与 Chrome 浏览器抓取模块
│   ├── extract_wechat.py      # 微信公众号正文提取
│   ├── extract_zhihu.py       # 知乎专栏正文与公式提取
│   ├── clean.py               # HTML 去噪、去引流、标题推断与白名单过滤
│   ├── images.py              # 原图 URL 升级与并发下载转码
│   ├── enhance_images.py      # 本地 Real-ESRGAN 超分与 Pillow 算法高清化
│   ├── polish.py              # 标题对齐、自动标点间距修正与 edits.json 执行
│   ├── build.py               # Pandoc 构建 .docx / .md
│   ├── verify.py              # 文本高保真比对（≥99.5%）与排版美观度校验
│   ├── report.py              # 核验报告生成器
│   ├── make_reference_docx.py # 基准 Word 样式文件生成器
│   ├── templates.py           # 模板渲染器
│   └── models.py              # 数据结构定义
└── tests/
    ├── fixtures/              # 微信 / 知乎离线 HTML 测试样例
    └── test_clean.py          # 单元测试套件
```

---

## 运行单元测试

```bash
.venv/bin/python -m unittest discover -s tests -v
```

---

## 环境变量说明（可选）

- `ARTICLE_TO_DOCX_CACHE_DIR`：自定义缓存根目录（存放 Chrome 登录态 `chrome-profile` 与 `realesrgan` 工具，默认依次探测工作区 `.cache/article-to-docx` 或 `~/.cache/article-to-docx`）。
- `REALESRGAN_BIN`：手动指定本机 `realesrgan-ncnn-vulkan` 可执行文件路径（其同级目录需包含 `models/`）。

---

## 注意事项与合规边界

- **内容忠实**：内置基于 Pandoc AST 的双端文本一致率与图片数量校验（阈值 ≥ 99.5%），仅允许删除与核心内容无关的头尾推广/署名，不改写原意、不编造内容。
- **反爬与验证边界**：不包含任何绕过或自动破解验证码的机制；触发验证时将打开可见 Chrome 窗口交由用户手动完成。
- **知乎链接范围**：目前仅支持知乎专栏文章（`zhuanlan.zhihu.com/p/<id>`），暂不支持问答、想法等链接类型。
- **平台导入差异**：部分在线云文档平台在导入 `.docx` 时会按其默认样式重置段间距、首行缩进或公式展示方式，最终视觉效果以目标平台为准。
