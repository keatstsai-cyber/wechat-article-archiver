#!/usr/bin/env python3
"""
Markdown → PDF 转换工具
将 Markdown 文件（含中文）转换为美观的 PDF。

用法：
  py md_to_pdf.py 文件.md                           # 单个文件
  py md_to_pdf.py 文件夹/                            # 整个文件夹
  py md_to_pdf.py 文件.md -o 输出.pdf                # 指定输出路径
  py md_to_pdf.py 文件夹/ -o 输出文件夹/              # 指定输出文件夹
  py md_to_pdf.py 文件.md --batch 3                  # 并行转3个

依赖（已安装）：playwright, markdown-it-py
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt
from playwright.async_api import async_playwright


# ---------------------------------------------------------------------------
#  HTML 模板（中文排版优化）
# ---------------------------------------------------------------------------

PDF_CSS = """
@page {
    margin: 25mm 20mm 25mm 20mm;
    size: A4;
}
body {
    font-family: "Microsoft YaHei", "SimSun", "Noto Sans SC", sans-serif;
    font-size: 12pt;
    line-height: 1.8;
    color: #222;
}
/* 封面标题 */
h1 {
    font-size: 22pt;
    font-weight: bold;
    text-align: center;
    margin: 3em 0 2em 0;
    padding-bottom: 0.5em;
    border-bottom: 2px solid #1a73e8;
}
/* 二级标题 */
h2 {
    font-size: 16pt;
    font-weight: bold;
    margin-top: 1.5em;
    margin-bottom: 0.6em;
    padding-left: 0.4em;
    border-left: 4px solid #1a73e8;
}
/* 三级标题 */
h3 {
    font-size: 14pt;
    font-weight: bold;
    margin-top: 1.2em;
    margin-bottom: 0.4em;
}
h4, h5, h6 {
    font-size: 12pt;
    font-weight: bold;
    margin-top: 1em;
    margin-bottom: 0.3em;
}
/* 段落 */
p {
    margin: 0.6em 0;
    text-indent: 0;
}
/* 引用 */
blockquote {
    margin: 0.8em 0;
    padding: 0.5em 1em;
    border-left: 4px solid #1a73e8;
    background: #f5f7fa;
    color: #444;
}
blockquote p {
    margin: 0.2em 0;
}
/* 代码块 */
pre {
    background: #f5f5f5;
    padding: 0.8em 1em;
    border-radius: 4px;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 10pt;
    overflow-x: auto;
    line-height: 1.5;
    white-space: pre-wrap;
}
code {
    font-family: "Consolas", "Courier New", monospace;
    font-size: 10pt;
    background: #f0f0f0;
    padding: 0.1em 0.3em;
    border-radius: 3px;
}
pre code {
    background: none;
    padding: 0;
}
/* 列表 */
ul, ol {
    margin: 0.4em 0;
    padding-left: 2em;
}
li {
    margin: 0.2em 0;
}
/* 表格 */
table {
    width: 100%;
    border-collapse: collapse;
    margin: 1em 0;
    font-size: 11pt;
}
th, td {
    border: 1px solid #ccc;
    padding: 0.5em 0.8em;
    text-align: left;
}
th {
    background: #e8edf5;
    font-weight: bold;
}
tr:nth-child(even) td {
    background: #fafafa;
}
/* 图片 */
img {
    max-width: 90%;
    height: auto;
    display: block;
    margin: 0.8em auto;
}
/* 链接 */
a {
    color: #1a73e8;
    text-decoration: underline;
    word-break: break-all;
}
/* 水平线 */
hr {
    border: none;
    border-top: 1px solid #ccc;
    margin: 1.5em 0;
}
/* 元信息块（公众号文章的 > 作者/日期等） */
blockquote p:first-child {
    font-size: 11pt;
    color: #666;
}
/* 分割线 */
.separator {
    text-align: center;
    color: #999;
    margin: 1em 0;
}
/* 页脚署名 */
.footer {
    margin-top: 2em;
    padding-top: 1em;
    border-top: 1px solid #ddd;
    font-size: 10pt;
    color: #888;
    text-align: center;
}
/* 首段不缩进 */
p:first-of-type {
    text-indent: 0;
}
/* 封面元信息行 */
.meta-line {
    color: #666;
    font-size: 11pt;
}
"""

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>{css}</style>
</head>
<body>
{body}
</body>
</html>
"""


# ---------------------------------------------------------------------------
#  Markdown → PDF
# ---------------------------------------------------------------------------

def md_to_html(content: str) -> str:
    """将 Markdown 文本转换为美观的 HTML 正文"""
    # 剥离 frontmatter（--- 之间的 YAML）
    content = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL)

    # 用 markdown-it 渲染
    md = MarkdownIt("commonmark", {"breaks": True, "html": True})
    md.enable(["table", "strikethrough", "linkify"])
    html_body = md.render(content)

    # 包裹模板
    return HTML_TEMPLATE.format(css=PDF_CSS, body=html_body)


async def convert_one(
    md_path: Path,
    output_path: Path,
    browser_context,
    semaphore: asyncio.Semaphore,
) -> bool:
    """转换单个 Markdown 文件为 PDF"""
    async with semaphore:
        try:
            content = md_path.read_text(encoding="utf-8")
            html = md_to_html(content)

            page = await browser_context.new_page()
            await page.set_content(html, wait_until="networkidle")
            await page.pdf(
                path=str(output_path),
                format="A4",
                print_background=True,
                margin={"top": "25mm", "bottom": "25mm", "left": "20mm", "right": "20mm"},
            )
            await page.close()
            return True
        except Exception as e:
            print(f"  [失败] {md_path.name}: {e}")
            return False


async def convert_many(
    files: list[tuple[Path, Path]],
    batch: int = 1,
) -> tuple[int, int]:
    """批量转换"""
    semaphore = asyncio.Semaphore(batch)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1200, "height": 800},
            locale="zh-CN",
        )

        tasks = [
            convert_one(md, pdf, context, semaphore)
            for md, pdf in files
        ]
        results = await asyncio.gather(*tasks)

        await context.close()
        await browser.close()

    success = sum(1 for r in results if r)
    failed = len(results) - success
    return success, failed


# ---------------------------------------------------------------------------
#  文件扫描
# ---------------------------------------------------------------------------

def collect_files(paths: list[str], output_base: Path | None) -> list[tuple[Path, Path]]:
    """收集输入路径中的所有 Markdown 文件，确定输出路径"""
    files: list[Path] = []
    for p in paths:
        pobj = Path(p)
        if pobj.is_dir():
            files.extend(sorted(pobj.rglob("*.md")))
        elif pobj.suffix.lower() in (".md", ".markdown"):
            files.append(pobj)
        else:
            print(f"  跳过（不是 MD 文件）: {pobj}")

    if not files:
        print("[错误] 未找到 Markdown 文件")
        sys.exit(1)

    pairs: list[tuple[Path, Path]] = []
    for f in files:
        if output_base:
            if output_base.suffix.lower() == ".pdf" and len(files) == 1:
                out = output_base
            else:
                rel = f.relative_to(f.parent if f.parent else Path("."))
                out = output_base / f.with_suffix(".pdf").name
        else:
            out = f.with_suffix(".pdf")
        out.parent.mkdir(parents=True, exist_ok=True)
        pairs.append((f, out))

    return pairs


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Markdown → PDF 转换工具（中文优化）",
    )
    parser.add_argument("input", nargs="+", help="Markdown 文件或文件夹")
    parser.add_argument("-o", "--output", help="输出路径（文件或文件夹，默认同目录）")
    parser.add_argument("--batch", type=int, default=2, help="并行转换数（默认 2）")
    return parser.parse_args()


async def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()
    output_base = Path(args.output) if args.output else None

    pairs = collect_files(args.input, output_base)

    print("=" * 50)
    print(f"  Markdown → PDF 转换")
    print("=" * 50)
    print(f"  待处理: {len(pairs)} 个文件")
    print(f"  并行度: {args.batch}")
    print(f"  输出:   {pairs[0][1].parent}")
    print("=" * 50)

    success, failed = await convert_many(pairs, batch=args.batch)

    print("\n" + "=" * 50)
    print(f"  完成！成功 {success} 个，失败 {failed} 个")
    if failed:
        print(f"  请检查文件名是否含特殊字符或编码问题")
    print("=" * 50)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n[中断] 用户中断")
        sys.exit(0)
