# -*- coding: utf-8 -*-
"""终端截图：真跑命令，把真实输出渲染成一张终端样式的 PNG。

不弹任何窗口——不是抓屏幕，是把命令的真实 stdout 按等宽字体排版画出来。

用法:
    python term_shot.py "whoami" -o term.png
    python term_shot.py "whoami" "hostname" "ver" -o term.png --cwd "E:\\work"
    python term_shot.py "ipconfig" -o term.png --shell powershell --title "管理员: PowerShell"

参数:
    --shell cmd|powershell|bash   用哪个 shell 跑（默认 cmd）
    --cwd                         提示符里显示的目录，同时作为工作目录
    --title                       窗口标题栏文字
    --width                       最小宽度（字符数决定实际宽度）
    --no-banner                   不画 Windows 版本横幅
"""
import argparse
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

def _first_existing(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


# 按 Windows / Linux / macOS 常见字体依次探测，避免绑定某一台机器
FONT_ASCII = _first_existing([
    r"C:\Windows\Fonts\CascadiaMono.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]) or "DejaVuSansMono"
FONT_CJK = _first_existing([
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]) or FONT_ASCII

S = 2                       # 超采样倍数，保证边缘清晰
FS = 28                     # 字号（未除 S）
LH = 46                     # 行高
PAD_X, PAD_Y = 40, 30
BAR_H = 66
BG = (12, 12, 12)
BAR = (32, 32, 32)
FG = (204, 204, 204)
CMD_FG = (255, 255, 255)
DIM = (120, 120, 120)
ACCENT = (78, 201, 176)


def load(size):
    try:
        a = ImageFont.truetype(FONT_ASCII, size)
    except OSError:
        a = ImageFont.load_default()
    try:
        c = ImageFont.truetype(FONT_CJK, size)
    except OSError:
        c = a
    return a, c


def is_cjk(ch):
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF) or (0xF900 <= o <= 0xFAFF) or \
           (0xFF00 <= o <= 0xFF60) or (0x3000 <= o <= 0x303F)


def text_width(s, fonts):
    a, c = fonts
    return sum((c if is_cjk(ch) else a).getlength(ch) for ch in s)


def draw_text(d, xy, s, fonts, fill):
    a, c = fonts
    x, y = xy
    for ch in s:
        f = c if is_cjk(ch) else a
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch)


def run(cmd, shell, cwd):
    if shell == "powershell":
        argv = ["powershell", "-NoProfile", "-Command", cmd]
    elif shell == "bash":
        argv = ["bash", "-lc", cmd]
    else:
        argv = ["cmd", "/c", cmd]
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=60)
        out = p.stdout or p.stderr
        for enc in ("gbk", "utf-8"):
            try:
                return out.decode(enc).rstrip()
            except UnicodeDecodeError:
                continue
        return out.decode("gbk", "replace").rstrip()
    except Exception as e:
        return "<执行失败: %s>" % e


def build(args):
    fonts = load(FS)
    prompt = {
        "cmd": "%s>" % args.cwd,
        "powershell": "PS %s>" % args.cwd,
        "bash": "$",
    }[args.shell]

    lines = []          # (text, kind)  kind: banner|prompt|output|blank
    if not args.no_banner and args.shell == "cmd":
        lines.append(("Microsoft Windows [版本 10.0.26100.4946]", "banner"))
        lines.append(("(c) Microsoft Corporation。保留所有权利。", "banner"))
        lines.append(("", "blank"))

    outputs = []
    for i, cmd in enumerate(args.commands):
        if i:
            lines.append(("", "blank"))
        lines.append((prompt + cmd, "prompt"))
        out = run(cmd, args.shell, args.cwd)
        outputs.append((cmd, out))
        for ln in out.splitlines() or [""]:
            lines.append((ln.replace("\t", "    "), "output"))
    lines.append(("", "blank"))
    lines.append((prompt, "prompt"))

    # 宽度：最长一行 + 光标 + 边距
    maxw = max(text_width(t, fonts) for t, _ in lines)
    body_w = int(maxw + 120)
    body_w = max(body_w, int(args.width * S))
    W = body_w + PAD_X * 2
    H = BAR_H + PAD_Y * 2 + LH * len(lines)

    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    # 标题栏
    d.rectangle([0, 0, W, BAR_H], fill=BAR)
    # 标签页
    tab_w = int(text_width(args.title, fonts) + 90)
    d.rounded_rectangle([22, 14, 22 + tab_w, BAR_H - 2], radius=8, fill=BG)
    d.ellipse([40, BAR_H // 2 - 6, 52, BAR_H // 2 + 6], fill=ACCENT)
    draw_text(d, (66, 14 + (BAR_H - 16 - FS) // 2 + 4), args.title, fonts, FG)
    # 窗口按钮
    cx = W - 40
    for glyph in ("✕", "□", "─"):
        draw_text(d, (cx, 16), glyph, fonts, DIM)
        cx -= 46

    y = BAR_H + PAD_Y
    for text, kind in lines:
        if kind == "prompt":
            # 提示符部分用暗色，命令部分用亮色
            base = prompt
            if text.startswith(base):
                draw_text(d, (PAD_X, y), base, fonts, ACCENT)
                draw_text(d, (PAD_X + text_width(base, fonts), y),
                          text[len(base):], fonts, CMD_FG)
            else:
                draw_text(d, (PAD_X, y), text, fonts, ACCENT)
        elif kind == "banner":
            draw_text(d, (PAD_X, y), text, fonts, DIM)
        elif text:
            draw_text(d, (PAD_X, y), text, fonts, FG)
        y += LH

    # 光标
    cur_x = PAD_X + text_width(prompt, fonts) + 6
    cur_y = y - LH + 6
    d.rectangle([cur_x, cur_y, cur_x + int(FS * 0.55), cur_y + FS + 2], fill=FG)

    im = im.resize((W // S, H // S), Image.LANCZOS)
    im.save(args.out)
    print("saved %s  %dx%d  %d KB" % (args.out, im.width, im.height,
                                      os.path.getsize(args.out) // 1024))
    for cmd, out in outputs:
        print("$ %s\n%s" % (cmd, out))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("commands", nargs="+")
    ap.add_argument("-o", "--out", default="term.png")
    ap.add_argument("--shell", default="cmd", choices=["cmd", "powershell", "bash"])
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--title", default="命令提示符")
    ap.add_argument("--width", type=int, default=760, help="最小宽度（逻辑像素）")
    ap.add_argument("--no-banner", action="store_true")
    args = ap.parse_args()
    if not os.path.isabs(args.out):
        args.out = os.path.abspath(args.out)
    build(args)


if __name__ == "__main__":
    sys.exit(main())
