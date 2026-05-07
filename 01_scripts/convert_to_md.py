#!/usr/bin/env python3
"""
WeChat Article → Markdown Converter
读取 urls.txt，逐个将微信文章保存为 Markdown 文件。

合规：
  - 每次请求之间等待 3-6 秒
  - 不绕过任何访问限制
  - 只读取正常可访问的文章
"""

import argparse
import asyncio
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup
import html2text
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUTPUT_DIR = PROJECT_ROOT / "02_outputs" / "Article"
FAILED_FILE = PROJECT_ROOT / "04_debug_and_tests" / "failed.txt"
DEFAULT_INPUT = PROJECT_ROOT / "04_debug_and_tests" / "urls.txt"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="微信文章 → Markdown 转换")
    parser.add_argument(
        "--input", type=str, default=str(DEFAULT_INPUT),
        help="待转换的 URL 列表文件（默认 urls.txt）",
    )
    parser.add_argument(
        "--output-dir", type=str, default=str(OUTPUT_DIR),
        help="Markdown 输出目录（默认 ./articles）",
    )
    parser.add_argument(
        "--delay", type=float, default=4.0,
        help="每篇文章之间的延迟秒数（默认 4）",
    )
    parser.add_argument(
        "--scroll-content", action="store_true", default=True,
        help="滚动文章页面以触发懒加载图片（默认开启）",
    )
    parser.add_argument(
        "--no-scroll", action="store_true",
        help="禁用页面滚动（如果不需要懒加载可开启）",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
#  Markdown 转换器配置
# ---------------------------------------------------------------------------

def _make_converter() -> html2text.HTML2Text:
    h = html2text.HTML2Text()
    h.body_width = 0  # 不自动换行（中文友好）
    h.protect_links = True
    h.ignore_links = False
    h.ignore_images = False
    h.ignore_emphasis = False
    h.skip_internal_links = False
    h.images_to_alt = False
    h.default_image_alt = "图片"
    h.escape_snob = True  # 保留字符原样
    return h


# ---------------------------------------------------------------------------
#  内容提取
# ---------------------------------------------------------------------------

def _sanitize_filename(title: str, max_len: int = 60) -> str:
    """将标题转为安全的文件名"""
    name = re.sub(r'[\\/:*?"<>|]', "_", title)
    name = re.sub(r"\s+", " ", name).strip()
    if len(name) > max_len:
        name = name[:max_len].rstrip()
    return name or "untitled"


def _parse_date(date_str: str) -> str:
    """尝试解析各种格式的日期，统一为 YYYY-MM-DD"""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y.%m.%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    # 如果解析失败，返回原始文本
    return date_str.strip()


async def extract_article(page, url: str, scroll_content: bool) -> dict:
    """
    从文章页面提取结构化信息。
    返回 dict: title, author, date, content_html, content_md
    """
    # 如果是搜狗跳转链接，等待跳转到微信文章
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)

    if "weixin.sogou.com/link" in url:
        # 等最多 15 秒跳转到 mp.weixin.qq.com
        jumped = False
        for _ in range(15):
            await asyncio.sleep(1)
            if "mp.weixin.qq.com/s" in page.url:
                jumped = True
                break
            title = await page.title()
            if "验证码" in title or "captcha" in page.url.lower():
                print("\n[验证码] 搜狗要求验证，请在浏览器中手动完成")
                print("  完成后按 Enter 继续...")
                input()
                break
        if not jumped:
            # 可能已经在文章页了，给个机会
            await asyncio.sleep(2)

    # 等待主要内容出现（最多 15 秒）
    try:
        await page.wait_for_selector(
            "#js_content, .rich_media_content, #activity-name",
            timeout=15000,
        )
    except PlaywrightTimeout:
        # 可能页面结构不同，继续尝试
        pass

    # 额外等待确保 JS 渲染完成
    await asyncio.sleep(2)

    # 如果开启滚动，慢慢滚动到底部触发懒加载
    if scroll_content:
        await _scroll_for_lazy_images(page)

    # 提取页面信息
    result = await page.evaluate("""
        () => {
            // 标题
            const titleEl =
                document.getElementById('activity-name') ||
                document.querySelector('.rich_media_title') ||
                document.querySelector('h1') ||
                document.querySelector('meta[property="og:title"]');
            const title = titleEl
                ? (titleEl.content !== undefined ? titleEl.content : titleEl.textContent.trim())
                : '';

            // 作者
            const authorEl =
                document.getElementById('js_author_name') ||
                document.querySelector('.rich_media_meta_nickname') ||
                document.querySelector('.rich_media_author') ||
                document.querySelector('meta[name="author"]');
            const author = authorEl
                ? (authorEl.content !== undefined ? authorEl.content : authorEl.textContent.trim())
                : '';

            // 日期
            const dateEl =
                document.querySelector('.rich_media_meta_date') ||
                document.querySelector('em#publish_time') ||
                document.querySelector('.publish_time') ||
                document.querySelector('meta[property="article:published_time"]');
            let date = dateEl
                ? (dateEl.content !== undefined ? dateEl.content : dateEl.textContent.trim())
                : '';

            // 公众号名称
            const accountEl =
                document.querySelector('.rich_media_meta_nickname') ||
                document.querySelector('#js_mp_name') ||
                document.querySelector('.account_nickname');
            const account = accountEl ? accountEl.textContent.trim() : '';

            return { title, author, date, account };
        }
    """)

    # 提取 HTML 内容
    content_html = await page.evaluate("""
        () => {
            const content = document.getElementById('js_content') ||
                           document.querySelector('.rich_media_content');
            if (!content) return '';

            // 将 data-src 替换为 src（处理懒加载图片）
            content.querySelectorAll('img[data-src]').forEach(img => {
                if (img.getAttribute('data-src')) {
                    img.setAttribute('src', img.getAttribute('data-src'));
                    img.removeAttribute('data-src');
                }
            });

            // 移除干扰元素
            content.querySelectorAll(
                'script, style, link, ' +
                '.rich_media_area_extra, ' +
                '.reward_area, .reward_function, ' +
                '.appmsg_share, .media_toolbar, ' +
                '.like_comment_area, .read_more_area, ' +
                '.ad_container, [class*="ad_"], ' +
                '#js_sponsor_area, #js_share_area, ' +
                '.rich_media_extra, .rich_media_area_primary:not(:first-child)'
            ).forEach(el => el.remove());

            return content.innerHTML;
        }
    """)

    # 用 BeautifulSoup 进一步清洗
    soup = BeautifulSoup(content_html, "html.parser")

    # 移除空标签
    for tag in soup.find_all():
        if tag.name in ("div", "p", "span", "section") and (
            not tag.get_text(strip=True) and not tag.find("img")
        ):
            tag.decompose()

    # 转换图片 data-src（二次保险）
    for img in soup.find_all("img"):
        if img.get("data-src") and not img.get("src"):
            img["src"] = img["data-src"]
        del img["data-src"]
        # 移除其他无关属性
        for attr in ("data-type", "data-ratio", "data-w", "data-s", "data-croporisrc",
                     "data-cropx1", "data-cropy1", "data-cropx2", "data-cropy2",
                     "data-imgfile", "data-op"):
            img.attrs.pop(attr, None)

    cleaned_html = str(soup)

    # 转换为 Markdown
    converter = _make_converter()
    content_md = converter.handle(cleaned_html).strip()

    # 清理多余空行
    content_md = re.sub(r"\n{4,}", "\n\n\n", content_md)

    # 解析/清理日期
    date_str = _parse_date(result.get("date", ""))

    return {
        "title": result.get("title", "").strip(),
        "author": result.get("author", "").strip(),
        "account": result.get("account", "").strip(),
        "date": date_str,
        "content_md": content_md,
    }


async def _scroll_for_lazy_images(page) -> None:
    """缓慢滚动文章页面以触发图片懒加载"""
    height = await page.evaluate("document.body.scrollHeight")
    viewport = await page.evaluate("window.innerHeight")
    steps = max(3, min(10, int(height / viewport) + 1))
    step_size = max(viewport, height // steps)

    for i in range(1, steps + 1):
        await page.evaluate(f"window.scrollTo({{ top: {step_size * i}, behavior: 'instant' }})")
        await asyncio.sleep(0.6)

    # 回到顶部
    await page.evaluate("window.scrollTo({ top: 0, behavior: 'instant' })")
    await asyncio.sleep(0.5)


def _build_markdown(data: dict, url: str) -> str:
    """组装最终 Markdown 内容"""
    lines = []

    # 标题
    if data["title"]:
        lines.append(f"# {data['title']}")
        lines.append("")

    # 元信息
    meta_parts = []
    if data["author"]:
        meta_parts.append(f"作者：{data['author']}")
    if data["account"]:
        meta_parts.append(f"公众号：{data['account']}")
    if data["date"]:
        meta_parts.append(f"日期：{data['date']}")
    meta_parts.append(f"原文链接：{url}")

    for m in meta_parts:
        lines.append(f"> {m}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # 正文
    lines.append(data["content_md"])

    return "\n".join(lines)


# ---------------------------------------------------------------------------
#  主流程
# ---------------------------------------------------------------------------

async def main() -> None:
    # 修复 Windows 终端中文编码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    args = parse_args()
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    scroll = args.scroll_content and not args.no_scroll

    if not input_path.exists():
        print(f"[错误] 文件不存在: {input_path.resolve()}")
        sys.exit(1)

    urls = [
        line.strip()
        for line in input_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]

    if not urls:
        print("[错误] urls.txt 中没有有效链接")
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  微信文章 → Markdown 转换")
    print("=" * 60)
    print(f"  待处理: {len(urls)} 篇")
    print(f"  输出目录: {output_dir.resolve()}")
    print(f"  请求间隔: {args.delay} 秒")
    print(f"  懒加载滚动: {'开启' if scroll else '关闭'}")
    print("=" * 60)

    failed: list[str] = []
    success_count = 0

    async with async_playwright() as p:
        # 自动选择可用的本机浏览器
        browser = None
        for channel in ("chrome", "msedge", None):
            try:
                kwargs = {
                    "headless": False,
                    "args": ["--window-size=1280,900"],
                }
                if channel:
                    kwargs["channel"] = channel
                browser = await p.chromium.launch(**kwargs)
                break
            except Exception:
                continue
        if not browser:
            print("[错误] 无法启动浏览器")
            sys.exit(1)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        for idx, url in enumerate(urls, 1):
            filename = f"article_{idx:04d}.md"  # 临时文件名
            print(f"\n[{idx}/{len(urls)}] 正在处理… ", end="", flush=True)

            try:
                page = await context.new_page()
                data = await extract_article(page, url, scroll)
                await page.close()

                if not data["content_md"] or len(data["content_md"]) < 10:
                    raise ValueError("内容为空或过短")

                # 生成文件名（用标题）
                safe_title = _sanitize_filename(data["title"] or f"article_{idx:04d}")
                filename = f"{idx:04d}_{safe_title}.md"
                filepath = output_dir / filename

                markdown = _build_markdown(data, url)
                filepath.write_text(markdown, encoding="utf-8")

                title_preview = (data["title"] or "(无标题)")[:40]
                print(f"[OK] {title_preview}")
                success_count += 1

            except Exception as e:
                print(f"[失败] {e}")
                failed.append(url)
                # 清理可能残留的 page
                try:
                    await page.close()
                except Exception:
                    pass

            # 请求间隔
            if idx < len(urls):
                await asyncio.sleep(args.delay)

        await context.close()
        await browser.close()

    # 写入失败列表
    if failed:
        FAILED_FILE.write_text(
            "\n".join(failed) + "\n",
            encoding="utf-8",
        )

    print("\n" + "=" * 60)
    print(f"  转换完成！")
    print(f"  成功: {success_count} 篇 → {output_dir.resolve()}/")
    print(f"  失败: {len(failed)} 篇 → {FAILED_FILE}")
    print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n[中断] 用户中断")
        sys.exit(0)
