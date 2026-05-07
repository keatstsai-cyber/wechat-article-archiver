#!/usr/bin/env python3
"""
WeChat Article Link Collector
半自动收集微信公众号文章链接。

工作流程：
  1. 启动浏览器，自动打开搜狗微信搜索
  2. 用户手动搜索公众号，看到文章列表后按 Enter
  3. 程序缓慢向下滚动，收集所有搜狗上的文章链接
  4. 逐个自动解析跳转链接的真实 mp.weixin.qq.com/s 地址
  5. 去重保存到 urls.txt

合规：不绕过登录、验证码、反爬。只读取用户已打开的页面内容。
"""

import argparse
import asyncio
import random
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from playwright.async_api import async_playwright

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

# 微信文章 URL 正则
ARTICLE_URL_RE = re.compile(
    r"https?://mp\.weixin\.qq\.com/s[/?][^\s\"'<>)]*",
    re.IGNORECASE,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="半自动收集微信公众号文章链接"
    )
    parser.add_argument(
        "--max-scrolls", type=int, default=300,
        help="最大滚动次数（默认 300，设 0 不限）",
    )
    parser.add_argument(
        "--stop-days", type=int, default=365,
        help="只收集最近 N 天的文章（默认 365，设 0 关闭）",
    )
    parser.add_argument(
        "--scroll-min", type=int, default=2,
        help="滚动间隔最小秒数（默认 2）",
    )
    parser.add_argument(
        "--scroll-max", type=int, default=5,
        help="滚动间隔最大秒数（默认 5）",
    )
    parser.add_argument(
        "--output", type=str, default="",
        help="输出文件路径（默认: 04_debug_and_tests/urls.txt）",
    )
    parser.add_argument(
        "--url", type=str, default="",
        help="启动后自动打开的网址（默认 weixin.sogou.com）",
    )
    return parser.parse_args()


async def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    args = parse_args()
    output_path = PROJECT_ROOT / "04_debug_and_tests" / "urls.txt" if not args.output else Path(args.output)

    stop_date = None
    if args.stop_days > 0:
        stop_date = datetime.now() - timedelta(days=args.stop_days)

    print("=" * 60)
    print("  微信公众号文章链接收集工具")
    print("=" * 60)
    print(f"  滚动次数上限: {args.max_scrolls if args.max_scrolls > 0 else '不限'}")
    if stop_date:
        print(f"  停止日期: {stop_date.strftime('%Y-%m-%d')}（距今 {args.stop_days} 天）")
    else:
        print("  日期过滤: 关闭")
    print(f"  滚动间隔: {args.scroll_min}-{args.scroll_max} 秒")
    print(f"  输出文件: {output_path.resolve()}")
    print("=" * 60)

    # 加载已有链接
    existing: set[str] = set()
    if output_path.exists():
        raw = output_path.read_text(encoding="utf-8").strip().splitlines()
        existing = {line for line in raw if line.strip() and not line.startswith("#")}
        print(f"  加载已有文件，已收集 {len(existing)} 个链接")

    async with async_playwright() as p:
        # 启动本机浏览器
        browser = None
        for channel in ("chrome", "msedge", None):
            try:
                kwargs = {"headless": False, "args": ["--window-size=1280,900"]}
                if channel:
                    kwargs["channel"] = channel
                browser = await p.chromium.launch(**kwargs)
                print(f"  启动浏览器: {channel or '内置 Chromium'}")
                break
            except Exception:
                continue
        if not browser:
            print("[错误] 无法启动任何浏览器")
            sys.exit(1)

        context = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        page = await context.new_page()

        # 打开目标网页
        start_url = args.url or "https://weixin.sogou.com"
        print(f"\n正在打开: {start_url}")
        try:
            await page.goto(start_url, timeout=20000)
            await asyncio.sleep(2)
            if page.url == "about:blank":
                raise Exception("页面未加载")
        except Exception:
            print("自动打开失败，请在浏览器地址栏手动输入网址")

        print("\n操作步骤:")
        print("  1. 在浏览器里搜索公众号名称")
        print("  2. 等文章结果出来后，回到此窗口")
        input("  按 Enter 键开始自动滚动收集...\n")
        await asyncio.sleep(1)

        # ================================================================
        # 阶段1：滚动收集所有搜狗链接
        # ================================================================
        print("\n[阶段1] 正在滚动收集链接...")
        sogou_links: set[str] = set(existing)
        idle_rounds = 0
        new_count = 0
        max_scrolls = args.max_scrolls if args.max_scrolls > 0 else 999999

        for round_num in range(1, max_scrolls + 1):
            urls = await _extract_sogou_links(page)
            before = len(sogou_links)
            sogou_links.update(urls)
            added = len(sogou_links) - before
            if added > 0:
                idle_rounds = 0
                new_count += added
            else:
                idle_rounds += 1

            oldest = await _oldest_article_date(page)
            msg = f"  [{round_num}] +{added} 新 | 总计 {len(sogou_links)}"
            print(msg)

            if stop_date and oldest and oldest < stop_date:
                print(f"  [完成] 已到达 {stop_date.strftime('%Y-%m-%d')} 之前的文章")
                break
            if idle_rounds >= 8:
                print(f"  [完成] 连续 {idle_rounds} 次无新链接")
                break

            await _slow_scroll(page)
            await asyncio.sleep(random.uniform(args.scroll_min, args.scroll_max))

        # 保存所有链接（保持搜狗链接原样，不解析）
        sogou_links.discard("")
        sorted_urls = sorted(sogou_links, key=lambda u: u.lower())
        output_path.write_text("\n".join(sorted_urls) + "\n", encoding="utf-8")

        print("\n" + "=" * 60)
        print(f"  收集完成！")
        print(f"  链接总数: {len(sorted_urls)} 个")
        print(f"  保存至:   {output_path.resolve()}")
        print(f"  提示: 链接是搜狗的跳转格式，")
        print(f"        convert_to_md.py 会自动跳转到真实文章")
        print("=" * 60)

        input("\n  按 Enter 键关闭浏览器...")


# ---------------------------------------------------------------------------
#  辅助函数
# ---------------------------------------------------------------------------

async def _slow_scroll(page) -> None:
    distance = random.randint(700, 1200)
    await page.evaluate(
        f"window.scrollBy({{ top: {distance}, behavior: 'smooth' }});"
    )
    await asyncio.sleep(0.8)
    try:
        btn = page.locator("text=加载更多").first
        if await btn.is_visible(timeout=2000):
            await btn.click()
            await asyncio.sleep(1.5)
    except Exception:
        pass


async def _extract_sogou_links(page) -> set[str]:
    """提取搜狗搜索结果页上的文章链接（搜狗跳转链接或直链）"""
    urls: set[str] = set()
    links: list[dict] = await page.evaluate("""
        () => {
            const out = [];
            const seen = new Set();
            document.querySelectorAll('a').forEach(a => {
                const href = a.href;
                const text = (a.textContent || '').trim();
                if (!href || !text) return;
                // 文章链接的特征：包含 weixin.sogou.com/link 或 mp.weixin.qq.com/s
                if (href.includes('weixin.sogou.com/link') || href.includes('mp.weixin.qq.com/s')) {
                    if (!seen.has(href)) {
                        seen.add(href);
                        out.push(href);
                    }
                }
            });
            return out;
        }
    """)
    urls.update(links)
    return urls


async def _oldest_article_date(page) -> datetime | None:
    try:
        ts = await page.evaluate("""
            () => {
                const all = document.querySelectorAll('[data-timestamp]');
                let min = Infinity;
                all.forEach(el => {
                    const v = parseInt(el.getAttribute('data-timestamp'), 10);
                    if (v && v < min) min = v;
                });
                return isFinite(min) ? min : null;
            }
        """)
        if ts:
            return datetime.fromtimestamp(ts)
        month_text = await page.evaluate("""
            () => {
                const els = document.querySelectorAll('.timeline_day_txt');
                if (els.length === 0) return null;
                return els[els.length - 1].textContent.trim();
            }
        """)
        if month_text:
            m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月?", month_text)
            if m:
                return datetime(int(m.group(1)), int(m.group(2)), 1)
    except Exception:
        pass
    return None


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n[中断] 用户中断")
        sys.exit(0)
