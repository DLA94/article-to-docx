---
name: article-to-docx
version: "2.0.0"
description: 提取微信公众号文章（mp.weixin.qq.com）内容，清洗去引流、保留并转码内嵌图片与代码块，进行排版与轻度语义优化并逐条记录改动，最终生成排版规范的 Word（.docx）文档。只要用户提供公众号链接、微信文章链接，或提到把公众号文章转 Word、转 doc/docx、提取保存文章归档，都应立即使用此 skill。
license: MIT
compatibility: Python 3.10+, pandoc 3+, rsvg-convert (optional for SVG), built-in browser agent (optional for blocked-page fallback)
---

# WeChat Article to Docx (article-to-docx)

将微信公众号文章高保真转换为排版规范的 Word（`.docx`）文档（内嵌图片），输出目录保留原文对照版、排版优化版与逐条改动核验报告。

> 本文档中的 `<SKILL_DIR>` 指当前 skill 所在目录（即本 `SKILL.md` 的父目录，例如 `.agents/skills/article-to-docx` 或 `~/.agents/skills/article-to-docx`）。

## 1. 环境初始化（首次使用）

若 `<SKILL_DIR>/.venv` 不存在，先执行初始化脚本（需联网安装 Python 依赖）：

```bash
bash "<SKILL_DIR>/scripts/setup.sh"
```

脚本会创建 `.venv` 并安装 `requests`、`beautifulsoup4`、`lxml`、`Pillow`，检查本机 `pandoc` 与 `rsvg-convert`，并在 macOS / Linux 下自动下载安装本地 AI 超分工具 `realesrgan-ncnn-vulkan` 到 `~/.cache/article-to-docx/realesrgan/`（若离线未安装则自动回退 Pillow 算法高清化）。网页被拦截时改用内置浏览器代理（`browser` 子代理 / `/browser`），无需 Playwright 或本机 Chrome。

## 2. 执行前必问（交互选择）

在调用 `extract` 抓取文章前，若用户未在指令中明确同时指定**输出模板**、**段落缩进方式**与**图片高清化及目标分辨率**，**必须先调用 `ask_question` 工具**让用户通过选择项确认以下三项偏好：

1. **输出模板**：
   - `(Recommended) A-simple（简洁行）`：一级标题下方一行黑色五号字展示来源/作者、发布日期与原文链接。
   - `C-quote（引用卡片）`：一级标题下方使用引用块卡片分条展示来源、作者、发布日期与链接。
   - `D-footnote（文末注）`：开头仅保留一级标题，文末以黑色五号字附上来源声明与原文链接。
2. **是否取消段落首行缩进**：
   - `(Recommended) 取消首行缩进（现代左对齐，适合屏幕与云文档阅读）` → `--indent none`
   - `保留中文首行缩进 2 字符（传统 Word 排版风格）` → `--indent first-line`
3. **是否对图片进行高清化及目标分辨率**：
   - `(Recommended) 标准高清（宽度上限 1280px，Real-ESRGAN 超分，清晰度与体积均衡）` → `--hd-images auto --hd-max-width 1280`
   - `轻量高清（宽度上限 960px，Real-ESRGAN 超分，体积更小，适合多图长文与移动端阅读）` → `--hd-images auto --hd-max-width 960`
   - `超清（宽度上限 1600px，Real-ESRGAN 超分，适合细密架构图）` → `--hd-images auto --hd-max-width 1600`
   - `极致高清（宽度上限 2400px，Real-ESRGAN 超分，细节最高但文档体积较大）` → `--hd-images auto --hd-max-width 2400`
   - `轻量算法高清（宽度上限 1280px，Lanczos 锐化，速度极快）` → `--hd-images pillow --hd-max-width 1280`
   - `不放大，保持原图` → `--hd-images off`

确认后再携带对应 `--template`、`--indent`、`--hd-images` 与 `--hd-max-width` 参数进入转换流程。

## 3. 标准转换流程（推荐三步 + 排版检验闭环）

支持传入单个或多个 URL；单篇失败不影响同批次其他文章。

### 第一步：抓取、清洗并导出待审校块（`extract`）

```bash
"<SKILL_DIR>/.venv/bin/python" \
  "<SKILL_DIR>/scripts/convert.py" extract \
  "<url1>" ["<url2>" ...] \
  --out ./output \
  --template <A-simple|C-quote|D-footnote> \
  --indent <none|first-line> \
  --hd-images <auto|pillow|off> \
  --hd-max-width <960|1280|1600|2400>
```

可选参数：
- `--keep-promo`：保留开头/结尾所有疑似引流文案与二维码图片。
- `--html-file <path>`：传入预先抓取的完整页面 HTML 文件（例如由内置浏览器代理导出），跳过 HTTP 请求直接解析提取（仅支持单个 URL）。

#### 网页被拦截时的内置浏览器代理回退流程

当 `extract` 返回的 JSON 中某篇文章 `"status": "blocked"` 时，改用内置浏览器代理（`browser` 子代理 / `/browser`）处理：

1. 委派内置 `browser` 子代理打开该文章 URL。
2. 若出现登录页或安全验证，暂停并提示用户在内置浏览器面板中手动完成登录/验证（绝不绕过或自动破解验证码）。
3. 待正文元素渲染完成后（微信：`#js_content`），使用 Playwright locator 读取元信息（`#activity-name`、`#js_name`、`#js_author_name`、`#publish_time`）与正文容器 `innerHTML`；若 `innerHTML` 超过单次返回上限（约 10KB），按每块约 `2500` 字符分片返回。
4. 将获取的元信息与完整正文 `innerHTML` 组装为最小 UTF-8 `.html` 文件（包含 `<div id="js_content">...</div>`），再使用相同的 `--template`、`--indent`、`--hd-images`、`--hd-max-width` 参数重新运行：
   `convert.py extract "<url>" --html-file "<saved_html_path>" ...`
- `--max-image-width N`：下载原图后将超过 `N` 像素的静图等比缩放（GIF 保留原动画）。
- `--hd-max-width N`：开启图片高清化时的目标宽度上限（默认 `1280`，超出此宽度的原图也会自动等比缩放到该上限以控制文档体积）。
- 说明：抓取阶段会自动尝试将微信（`/640`/`tp=webp` → `/0`）图片 URL 升级为无压缩原图下载（失败时自动回退原 URL）。

读取 stdout 最后一行的 JSON 汇总，获取每篇文章的 `article_dir` 与 `blocks` 路径。

### 第二步：内容清理与轻度排版审校（`edits.json`）

1. 读取 `references/polish-guide.md`。
2. 读取每篇文章目录下的 `blocks.json`（超过 80 块分批阅读）。
3. 将审校清单写入同目录的 `edits.json`：
   - 使用 `delete` 清理开头与结尾和正文核心内容无关的介绍/提示/作者广告与二维码图；
   - 使用 `set_heading` 修正误判的标题层级；
   - 使用 `merge`、`unbreak`、`replace` 优化断段、句中换行与明显错别字/语病。
   - 纯章节序号分行合并（如 `01` + 章节名）、标题层级从二级标题（`h2`）起按 `1.` / `1.1` / `1.1.1` 排列、章节层级冲突自动降级（如 `1.` 内部又出现 `1.` 时自动降为 `1.1` 并在 `report.md` 记录）、以及中文标点/间距/首行全角空格清理会在下一步自动执行并记入 `report.md`，无需写入 `edits.json`。

### 第三步：图片高清化、应用优化、排版检验与生成最终文档（`finalize`）

```bash
"<SKILL_DIR>/.venv/bin/python" \
  "<SKILL_DIR>/scripts/convert.py" finalize \
  "<article_dir_1>" ["<article_dir_2>" ...] \
  --max-verify-rounds 5
```

说明：
- 当 `--hd-images` 为 `auto` / `realesrgan` / `pillow` 时，`finalize` 会在应用 `edits.json`（删除多余引流图等）后、生成最终 `.docx` 前，对正文保留的静图执行高清化处理（优先本地 Real-ESRGAN 2× 超分，不可用或失败时自动回退 Pillow Lanczos + UnsharpMask 锐化；GIF 动画原样保留；原图存于 `images/`、高清图存于 `images_hd/` 并带缓存）。提示：macOS 下 Real-ESRGAN 依赖 Metal GPU，若在受限沙盒下无法初始化 Vulkan/Metal 时请切换非沙盒执行 `finalize` / `enhance`，否则将自动回退 Pillow 算法。
- 若需对已提取的文章目录单独执行/重跑图片高清化，可直接运行：
  ```bash
  "<SKILL_DIR>/.venv/bin/python" \
    "<SKILL_DIR>/scripts/convert.py" enhance \
    "<article_dir>" --hd-images auto --hd-max-width 1280
  ```

**排版循环校验闭环（默认最多 5 轮）**：`finalize` 内置自动循环校验（可通过 `--max-verify-rounds N` 调整，默认 `5` 轮），每轮自动修复排版结构与标题层级冲突并复验；完成后读取输出的 JSON 汇总与每篇 `report.md` 中的「保真与排版校验结果 → 排版美观度与循环校验」。若发现仍需人工/AI 语义处理的未通过项（例如头尾无关介绍或错别字），修正 `edits.json` 并重新执行 `finalize`（最多循环 5 轮），直至 `status == "ok"` 且排版检验全部通过。

若用户明确要求**不做任何排版优化和标题序号统一**，改用一步直出模式：

```bash
"<SKILL_DIR>/.venv/bin/python" \
  "<SKILL_DIR>/scripts/convert.py" run \
  "<url1>" --out ./output --template <ID> --indent <MODE> --hd-images <HD_MODE> --hd-max-width <WIDTH> --no-polish
```

## 4. 向用户汇报结果

完成 `finalize` 并通过检验后，读取 stdout JSON 汇总与每篇的 `report.md`，向用户清楚报告：
1. 生成的文件路径（使用可点击的 `file://` 链接；若环境安装有文档直开类插件如 `present_documents`，可同步调用以方便直接打开）：
   - 优化版 `<标题>.docx`
   - 原文对照版 `<标题>（原文版）.docx`
   - 核验报告 `report.md`
2. 关键摘要：校验状态（`ok` / `needs_review`）、排版美观度检验结果、图片高清化处理统计（如增强数量与使用引擎）、删除的引流与无关介绍、多媒体占位替换、自动识别的小标题，以及优化修改条数（若有未应用修改需一并指出）。
3. **文档使用与兼容性说明**：生成的 `.docx` 可在 Word、WPS、Pages 或各类在线云文档平台直接打开或导入；若单篇超过 20 MB，提示可用 `--max-image-width 1200` 或降低 `--hd-max-width`（如 `960`/`1280`）重新生成。

## 5. 硬性原则与常见排错

- **内容忠实**：不增删正文事实、不缩写摘要，不改变原意；所有删除（含头尾无关介绍）与排版改动必须在 `report.md` 有据可查。
- **不使用水平分割线**：输出文档中不使用任何水平分割线（包括标题下边框、模板分割线与正文 `<hr>`）。
- **行距与段间距规范**：标题（Heading 1–4）段前段后各 0.5 行，正文段前段后为 0 行，全文采用 1.25 倍行距。
- **字号与字体颜色规范**：正文（含普通段落、列表、引用、行内与块级代码、元信息与文末来源注）统一为五号字（`10.5pt`），全文所有文字颜色统一为纯黑色（`#000000`）。
- **反爬与验证边界**：绝不绕过或自动破解验证码。遇到微信「环境异常」或安全验证时，`extract` 会返回 `"status": "blocked"`；此时改用内置浏览器代理（`browser` 子代理 / `/browser`）打开页面并提示用户在内置浏览器面板中手动完成验证，待正文加载后导出完整 HTML 并通过 `--html-file` 重试提取。
- **链接范围**：仅支持微信公众号文章（`mp.weixin.qq.com/s/...`）。
- **平台渲染差异说明**：部分在线文档平台在导入 Word 时可能重置部分格式（如文字颜色、首行缩进、图片居中），具体效果以目标平台为准。
- **已删除或违规文章**：脚本会直接报错提示原文状态，继续处理批内其余文章。
