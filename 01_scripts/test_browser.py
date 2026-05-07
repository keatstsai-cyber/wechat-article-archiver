"""快速测试：验证浏览器和微信页面是否正常"""
import sys
import asyncio

print(f"Python 版本: {sys.version}")
print(f"Python 路径: {sys.executable}")

try:
    from playwright.async_api import async_playwright
    print("Playwright 导入成功")
except Exception as e:
    print(f"导入失败: {e}")
    sys.exit(1)

async def main():
    async with async_playwright() as p:
        for ch in ("chrome", "msedge", None):
            try:
                print(f"\n尝试启动: {ch or '内置 Chromium'}")
                kwargs = {"headless": False}
                if ch:
                    kwargs["channel"] = ch
                browser = await p.chromium.launch(**kwargs)
                print("  [OK] 浏览器启动成功!")
                page = await browser.new_page()
                print("  [OK] 新建页面成功")
                await page.goto("https://mp.weixin.qq.com", timeout=15000)
                title = await page.title()
                print(f"  [OK] 页面标题: {title}")
                print("  3 秒后自动关闭...")
                await asyncio.sleep(3)
                await browser.close()
                print("  [OK] 测试通过!")
                return
            except Exception as e:
                print(f"  [跳过] {type(e).__name__}: {e}")
        print("\n[失败] 所有浏览器都无法启动")

asyncio.run(main())
