"""调试：查看页面上所有链接的格式"""
import asyncio
import sys
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = None
        for ch in ("chrome", "msedge", None):
            try:
                kwargs = {"headless": False}
                if ch: kwargs["channel"] = ch
                browser = await p.chromium.launch(**kwargs)
                print(f"浏览器启动: {ch or '内置'}")
                break
            except Exception as e:
                print(f"跳过 {ch}: {e}")
        if not browser:
            print("无法启动浏览器")
            return

        page = await browser.new_page()
        print("\n请在浏览器里打开页面（搜狗搜索结果的页面）")
        print("准备好了按 Enter 来查看链接...")
        input()

        # 提取所有链接信息
        info = await page.evaluate("""
            () => {
                const results = [];
                document.querySelectorAll('a').forEach(a => {
                    const href = a.href;
                    const raw = a.getAttribute('href') || '';
                    const text = (a.textContent || '').trim().slice(0, 50);
                    results.push({
                        href: href.slice(0, 200),
                        raw: raw.slice(0, 200),
                        text: text,
                        class: (a.className || '').slice(0, 60),
                    });
                });
                return results;
            }
        """)

        print(f"\n共找到 {len(info)} 个 <a> 标签")
        print("=" * 80)

        # 只显示包含关键字的和文章链接
        shown = 0
        for i, link in enumerate(info):
            if any(kw in link['href'].lower() or kw in link['raw'].lower()
                   for kw in ['mp.weixin', '/s/', 'sogou', 'article']):
                print(f"\n[{i}] href: {link['href']}")
                print(f"    raw:  {link['raw']}")
                print(f"    文字:  {link['text']}")
                print(f"    class: {link['class']}")
                shown += 1

        if shown == 0:
            print("未找到含 'mp.weixin' 或 '/s/' 的链接")
            print("\n=== 全部链接（前 30 个）===")
            for i, link in enumerate(info[:30]):
                print(f"[{i}] href: {link['href'][:120]}")
                print(f"    文字: {link['text'][:40]}")

        await browser.close()

asyncio.run(main())
