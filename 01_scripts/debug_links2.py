"""调试2：从搜狗跳转链接中解析真实微信地址"""
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=False)
        page = await browser.new_page()

        print("请在浏览器里打开搜狗搜索结果页，准备好了按 Enter...")
        input()

        # 获取所有文章链接（用 a.href 而非属性选择器）
        links = await page.evaluate("""
            () => {
                const out = [];
                document.querySelectorAll('a').forEach(a => {
                    const href = a.href;
                    const text = (a.textContent || '').trim().slice(0, 80);
                    if (href && text && (
                        href.includes('weixin.sogou.com/link') ||
                        href.includes('mp.weixin.qq.com/s')
                    )) {
                        out.push({ href, text });
                    }
                });
                // 去重
                const seen = new Set();
                return out.filter(x => {
                    if (seen.has(x.href)) return false;
                    seen.add(x.href);
                    return true;
                });
            }
        """)

        print(f"\n找到 {len(links)} 个文章链接")
        if len(links) > 5:
            links = links[:5]
            print("(只测试前 5 个)")

        for i, link in enumerate(links):
            print(f"\n--- 第 {i+1} 个 ---")
            print(f"  标题: {link['text'][:60]}")
            print(f"  链接: {link['href'][:120]}...")

            if "mp.weixin.qq.com/s" in link["href"]:
                print(f"  => 已经是微信直链!")
                continue

            # 尝试用 fetch + follow redirect 解析
            try:
                real_url = await page.evaluate(f"""
                    async () => {{
                        try {{
                            const resp = await fetch('{link['href']}', {{redirect: 'follow', method: 'HEAD'}});
                            return resp.url;
                        }} catch(e) {{
                            return 'FETCH错误: ' + e.message;
                        }}
                    }}
                """)
                print(f"  fetch 解析: {real_url[:150]}")
            except Exception as e:
                print(f"  fetch 失败: {e}")

            # 再试一种方式：用 page.request
            try:
                resp = await page.request.get(link["href"])
                print(f"  Playwright请求: {resp.url[:150]}")
                print(f"  状态码: {resp.status}")
            except Exception as e:
                print(f"  Playwright请求失败: {e}")

        await browser.close()

asyncio.run(main())
