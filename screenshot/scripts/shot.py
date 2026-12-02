# -*- coding: utf-8 -*-
"""无头浏览器截图 —— 静默、不弹窗、不抢焦点、不截桌面。

截图来自 Chromium 渲染缓冲区 page.screenshot()，直接写盘，与显示器无关。
默认 headless；--headed 仅用于调试。绝不调用 pyautogui / ImageGrab / mss / win32gui。

用法:
    python shot.py https://example.com -o out.png
    python shot.py https://a.com https://b.com -o ./shots         批量，复用一个浏览器
    python shot.py https://example.com -o out.png --full          整页
    python shot.py https://example.com -o out.png --selector .main 只截某元素
    python shot.py https://example.com -o out.png --wait ".chart"  等元素出现
    python shot.py https://example.com -o out.png --delay 1500     额外延时(ms)
    python shot.py https://example.com -o out.png --width 1440 --height 900 --scale 1.5
    python shot.py https://example.com -o out.png --cookie "a=b; c=d"
    python shot.py https://example.com -o out.png --headed        调试用，弹窗口

依赖: pip install playwright && playwright install chromium
"""
import argparse
import os
import sys
import time

from playwright.sync_api import sync_playwright

DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")


def parse_args():
    ap = argparse.ArgumentParser(description="无头浏览器截图（静默）")
    ap.add_argument("urls", nargs="+", help="一个或多个 URL；多个时 -o 视为输出目录")
    ap.add_argument("-o", "--out", default="shot.png")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--scale", type=float, default=1.5, help="像素密度，1.5 适合打印")
    ap.add_argument("--full", action="store_true", help="截整页")
    ap.add_argument("--selector", help="只截该元素")
    ap.add_argument("--wait", help="等待该选择器出现")
    ap.add_argument("--delay", type=int, default=1200, help="加载后再等多少毫秒")
    ap.add_argument("--timeout", type=int, default=30000)
    ap.add_argument("--cookie", help='形如 "k1=v1; k2=v2"')
    ap.add_argument("--ua", default=DEFAULT_UA, help="自定义 User-Agent")
    ap.add_argument("--headed", action="store_true", help="弹出窗口（调试用）")
    return ap.parse_args()


def shoot(page, url, a, out):
    if a.cookie:
        # 先访问一次拿到域名，再写 cookie
        page.goto(url, wait_until="domcontentloaded", timeout=a.timeout)
        items = []
        for part in a.cookie.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                items.append({"name": k.strip(), "value": v.strip(),
                              "domain": url.split("/")[2], "path": "/"})
        page.context.add_cookies(items)

    page.goto(url, wait_until="networkidle", timeout=a.timeout)
    if a.wait:
        page.wait_for_selector(a.wait, timeout=a.timeout)
    if a.delay:
        page.wait_for_timeout(a.delay)

    if a.selector:
        page.locator(a.selector).first.screenshot(path=out)
    else:
        page.screenshot(path=out, full_page=a.full)

    size = os.path.getsize(out)
    print("saved %s  %d KB  title=%s" % (out, size // 1024, page.title()[:60]))
    return size


def main():
    a = parse_args()
    batch = len(a.urls) > 1
    if batch:
        out_dir = os.path.abspath(a.out)
        os.makedirs(out_dir, exist_ok=True)
        targets = [(u, os.path.join(out_dir, "shot_%02d.png" % (i + 1)))
                   for i, u in enumerate(a.urls)]
    else:
        out = os.path.abspath(a.out)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        targets = [(a.urls[0], out)]

    t0 = time.time()
    bad = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=not a.headed,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = browser.new_context(
            viewport={"width": a.width, "height": a.height},
            device_scale_factor=a.scale,
            user_agent=a.ua,
        )
        # 自动接受alert/confirm等对话框，避免 XSS 页面卡住截图
        for url, out in targets:
            page = ctx.new_page()
            page.on("dialog", lambda d: d.accept())
            try:
                size = shoot(page, url, a, out)
                if size < 8192:
                    bad.append((out, size))
            except Exception as e:
                print("ERROR %s : %s" % (url, e), file=sys.stderr)
                bad.append((url, -1))
            finally:
                page.close()
        browser.close()

    print("done in %.1fs" % (time.time() - t0))
    if bad:
        for item in bad:
            print("警告: %s 仅有 %s 字节，疑似空白页/登录页" % item, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
