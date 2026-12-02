# -*- coding: utf-8 -*-
"""终端截图 —— 在 Kali 上用 Xvfb 拍真实终端窗口。

为什么不用 Windows：Windows 的窗口高度被物理屏幕卡死（实测上限 882px），
ipconfig 这种长输出一屏装不下。Xvfb 的屏幕尺寸是自己定的，想要多高就多高。

用法:
    python term_shot_kali.py "whoami" -o term.png
    python term_shot_kali.py "whoami" "ip -br a" "ls /usr/bin | head -40" -o term.png
    python term_shot_kali.py --title "kali@kali: ~" -o term.png "uname -a"

    --screen 1200x2400   虚拟屏幕尺寸，默认 1200x2200（够 100 行以上）
    --wait 9             命令执行后等几秒再截，长命令给多点
    --keep               保留远端脚本和原图，便于排查

依赖: paramiko, pillow
配置: --config <json> / 环境变量 KALI_MCP_CONFIG / ~/.workbuddy/kali-mcp-config.json
"""
import argparse
import json
import os
import sys
import time

import paramiko
from PIL import Image

CONFIG = os.environ.get("KALI_MCP_CONFIG") or os.path.join(
    os.path.expanduser("~"), ".workbuddy", "kali-mcp-config.json")
DISPLAY = ":99"


def load_cfg():
    """连接信息优先取 --config / 环境变量 KALI_MCP_CONFIG，都没有再用默认路径。"""
    if not os.path.exists(CONFIG):
        raise SystemExit(
            "找不到 Kali 连接配置：%s\n"
            "请用 --config 指定，或设置环境变量 KALI_MCP_CONFIG，\n"
            "或把配置放到 ~/.workbuddy/kali-mcp-config.json。\n"
            "文件内容形如 {\"host\": \"192.168.1.10\", \"user\": \"kali\", \"password\": \"...\"}"
            % CONFIG)
    with open(CONFIG, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg["host"], cfg.get("user", "kali"), cfg.get("password"), cfg.get("port", 22)


def build_script(commands, title):
    lines = ["#!/bin/bash"]
    lines.append("sleep 6")          # 留出窗口 resize 的时间，否则输出会滚进 scrollback
    for i, cmd in enumerate(commands):
        if i:
            lines.append("printf '\\n'")
        esc = cmd.replace("'", "'\\''")
        lines.append("printf '\\033[38;5;114m$\\033[0m %s\\n'" % esc)
        lines.append(cmd)
    lines.append("printf '\\n\\033[38;5;114m$\\033[0m '")
    lines.append("sleep 600")
    return "\n".join(lines) + "\n"


def crop(im, pad=8):
    """裁掉终端窗口下方的空白。

    窗口不一定铺满虚拟屏幕——没铺满时 root 是白的，比终端本身还大。
    所以先按「非白色」找出窗口矩形，再在窗口内找最后一行文字。
    """
    import numpy as np
    a = np.array(im.convert("RGB"))
    not_white = a.min(axis=2) <= 240
    rows = np.where(not_white.any(axis=1))[0]
    cols = np.where(not_white.any(axis=0))[0]
    if not len(rows):
        return im
    top, bottom = rows[0], rows[-1]
    left, right = cols[0], cols[-1]

    # 窗口内：取出现最多的颜色当终端底色，找最后一行有内容的
    win = a[top:bottom + 1, left:right + 1]
    flat = win.reshape(-1, 3)
    colors, counts = np.unique(flat, axis=0, return_counts=True)
    bg = colors[counts.argmax()].astype(int)
    # 右侧滚动条会贯穿整个高度，判断行内容时要把它排除掉
    probe = win[:, :max(1, win.shape[1] - 28)]
    has_text = (np.abs(probe.astype(int) - bg).max(axis=2) > 25).any(axis=1)
    text_rows = np.where(has_text)[0]
    if len(text_rows):
        bottom = top + text_rows[-1]

    # 右侧常有一条贯穿全高的白色滚动条，一并切掉
    while right > left and (a[top:bottom + 1, right].min(axis=1) > 200).mean() > 0.9:
        right -= 1

    return im.crop((max(0, left - pad), max(0, top - pad),
                    min(im.width, right + pad), min(im.height, bottom + pad)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("commands", nargs="*")
    ap.add_argument("-o", "--out", default="term.png")
    ap.add_argument("--title", default="kali@kali: ~")
    ap.add_argument("--screen", default="1200x2200")
    ap.add_argument("--wait", type=float, default=9)
    ap.add_argument("--config", help="Kali 连接配置 json（host/user/password）")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    if args.config:
        globals()["CONFIG"] = args.config

    if not args.commands:
        ap.print_help()
        return 1

    out = os.path.abspath(args.out)
    sw, sh = (int(x) for x in args.screen.lower().split("x"))
    host, user, pwd, port = load_cfg()

    stamp = int(time.time())
    remote_sh = "/tmp/_ts_%d.sh" % stamp
    remote_png = "/tmp/_ts_%d.png" % stamp

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port=port, username=user, password=pwd, timeout=15)
    sftp = ssh.open_sftp()

    with sftp.file(remote_sh, "w") as f:
        f.write(build_script(args.commands, args.title))
    sftp.chmod(remote_sh, 0o755)

    # 清理上一轮 → 起 Xvfb → 起窗口管理器（有标题栏才像截图）→ 起终端
    # 注意 qterminal 没有 -t/--title 选项，标题要用 xdotool set_window 改
    setup = (
        "pkill -x qterminal; pkill -x xfwm4; pkill -x Xvfb; sleep 1; "
        "Xvfb %s -screen 0 %dx%dx24 >/tmp/_xvfb.log 2>&1 & sleep 2; "
        "DISPLAY=%s xfwm4 >/tmp/_xfwm.log 2>&1 & sleep 1; "
        "DISPLAY=%s qterminal -e %s >/tmp/_q.log 2>&1 & sleep 3; "
        "export DISPLAY=%s; WID=$(xdotool search --class qterminal | head -1); "
        "xdotool windowsize $WID %d %d; xdotool windowmove $WID 0 0; "
        "xdotool set_window --name '%s' $WID; "
        "echo WID=$WID"
    ) % (DISPLAY, sw, sh, DISPLAY, DISPLAY, remote_sh, DISPLAY, sw, sh,
         args.title.replace("'", ""))

    _, so, se = ssh.exec_command(setup, timeout=30)
    info = so.read().decode(errors="replace").strip()
    err = se.read().decode(errors="replace").strip()
    if err:
        print("setup stderr:", err[:300], file=sys.stderr)

    time.sleep(args.wait)

    _, so, _ = ssh.exec_command(
        "DISPLAY=%s import -window root %s && identify %s"
        % (DISPLAY, remote_png, remote_png), timeout=60)
    shot = so.read().decode(errors="replace").strip()

    cleanup = "pkill -x qterminal; pkill -x xfwm4; pkill -x Xvfb"
    if not args.keep:
        cleanup += "; rm -f %s" % remote_sh

    try:
        sftp.get(remote_png, out)
    finally:
        ssh.exec_command(cleanup, timeout=20)
        if not args.keep:
            try:
                sftp.remove(remote_png)
            except IOError:
                pass
        sftp.close()
        ssh.close()

    im = Image.open(out).convert("RGB")
    raw = im.size
    im = crop(im)
    im.save(out)
    print("%s  %dx%d（原始屏幕 %dx%d）" % (info, im.width, im.height, raw[0], raw[1]))
    print("saved %s  %d KB" % (out, os.path.getsize(out) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
