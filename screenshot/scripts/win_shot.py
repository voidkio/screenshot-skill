# -*- coding: utf-8 -*-
"""真窗口截图，但不打扰你：PrintWindow 取窗口自身渲染结果，不抓屏幕、不抢焦点。

三种用法：

1) 截一个已经开着的窗口（被别的窗口挡住也照样能截，不动它、不置顶）
       python win_shot.py --title "记事本" -o out.png
       python win_shot.py --list                     # 看当前有哪些窗口

2) 在私有桌面上启动一个程序，截完关掉 —— 你的桌面上不会出现任何窗口
       python win_shot.py --hidden-exe notepad.exe -o out.png

3) 按进程号截
       python win_shot.py --pid 1234 -o out.png

原理：PrintWindow(hwnd, dc, PW_RENDERFULLCONTENT) 让窗口把自己的内容画到
一块离屏位图上，取的是窗口自己的绘制结果，不是屏幕像素。
所以窗口被遮挡、在后台、在另一块虚拟桌面上，都能拿到正确画面。
唯一做不到的是「最小化」——DWM 不为最小化窗口合成表面，必须先还原一帧。
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PW_RENDERFULLCONTENT = 0x00000002
DESKTOP_ALL_ACCESS = 0x01FF
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR),
        ("lpTitle", wt.LPWSTR), ("dwX", wt.DWORD), ("dwY", wt.DWORD),
        ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD),
        ("dwXCountChars", wt.DWORD), ("dwYCountChars", wt.DWORD),
        ("dwFillAttribute", wt.DWORD), ("dwFlags", wt.DWORD),
        ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE), ("hStdError", wt.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE),
                ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


def _setup():
    user32.CreateDesktopW.restype = wt.HANDLE
    user32.CreateDesktopW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, ctypes.c_void_p,
                                      wt.DWORD, wt.DWORD, ctypes.c_void_p]
    user32.EnumDesktopWindows.argtypes = [wt.HANDLE, WNDENUMPROC, wt.LPARAM]
    user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
    user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsIconic.argtypes = [wt.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


_setup()


def window_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def list_windows():
    out = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        t = window_title(hwnd)
        if not t:
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append((int(hwnd), t, pid.value, bool(user32.IsIconic(hwnd))))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def capture(hwnd):
    """把窗口自身渲染到离屏位图，返回 PIL Image；失败返回 None。"""
    r = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None

    hdc_win = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    gdi32.SelectObject(hdc_mem, hbmp)

    ok = user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT)

    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth, bi.biHeight = w, -h      # 负高度 = 自上而下
    bi.biPlanes, bi.biBitCount = 1, 32
    bi.biCompression = 0
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bi), 0)

    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_win)

    im = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    return im if ok else None


def is_blank(im, thresh=8):
    """全黑或全同色 = 没画出来。"""
    return len(im.convert("L").getcolors(maxcolors=256) or []) <= 2 or \
        im.convert("L").getextrema() == (0, 0)


def pick(win_list, title=None, pid=None):
    cand = [x for x in win_list if (title is None or title in x[1]) and
            (pid is None or x[2] == pid)]
    cand = [x for x in cand if x[0] != 0]
    # 优先非最小化、面积大的
    return sorted(cand, key=lambda x: (x[3], -x[0]))[:5]


def shot_existing(args):
    wins = list_windows()
    cand = pick(wins, args.title, args.pid)
    if not cand:
        print("没找到匹配窗口。当前可见窗口：", file=sys.stderr)
        for h, t, p, mini in wins[:25]:
            print("  %-10d %-6d %s%s" % (h, p, t[:50], "  [最小化]" if mini else ""))
        return 3
    for hwnd, title, pid, mini in cand:
        if mini:
            print("跳过最小化窗口（DWM 不合成表面）：", title)
            continue
        im = capture(hwnd)
        if im is None or is_blank(im):
            print("  %s -> 空白，换下一个" % title)
            continue
        im.save(args.out)
        print("saved %s  %dx%d  %d KB  <- %s (pid %d)"
              % (args.out, im.width, im.height, os.path.getsize(args.out) // 1024,
                 title, pid))
        return 0
    return 4


def shot_hidden(args):
    """在私有桌面上启动程序并截图，你的桌面上不会出现任何窗口。"""
    exe = args.hidden_exe
    if args.hidden_cmd:
        # 用系统的命令解释器跑一条命令，保持窗口不退出以便截图
        exe = "%s /k %s" % (os.environ.get("COMSPEC", "cmd.exe"), args.hidden_cmd)
    name = "ve_shot_%d" % int(time.time())
    hdesk = user32.CreateDesktopW(name, None, None, 0, DESKTOP_ALL_ACCESS, None)
    if not hdesk:
        print("CreateDesktop 失败: %d" % ctypes.get_last_error(), file=sys.stderr)
        return 5

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    si.lpDesktop = name
    pi = PROCESS_INFORMATION()
    # CREATE_NEW_CONSOLE：让控制台程序在私有桌面上开自己的窗口，
    # 否则它会挂到调用方的控制台上（输出直接打到我们的终端里，也就没有窗口可截）
    ok = kernel32.CreateProcessW(None, exe, None, None, False, 0x00000010,
                                 None, None, ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        print("CreateProcess 失败: %d" % ctypes.get_last_error(), file=sys.stderr)
        user32.CloseDesktop(hdesk)
        return 6

    print("已在私有桌面 %s 上启动 %s (pid %d)，等待渲染..."
          % (name, exe, pi.dwProcessId))
    found = []
    deadline = time.time() + args.timeout

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            r = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            if r.right - r.left > 120 and r.bottom - r.top > 80:
                found.append(hwnd)
        return True

    while time.time() < deadline and not found:
        found.clear()
        user32.EnumDesktopWindows(hdesk, WNDENUMPROC(cb), 0)
        if not found:
            time.sleep(0.4)

    rc = 7
    # 窗口出现 ≠ 命令跑完。给终端留出输出和滚动到位的时间，否则截到半截。
    if found and args.settle > 0:
        time.sleep(args.settle)
    for hwnd in found:
        # 私有桌面的可用高度就是屏幕高度，窗口被卡住会截断长输出。
        # 先把它撑到指定尺寸（可以超出屏幕，PrintWindow 照样取全）。
        if args.resize:
            rw, rh = args.resize
            user32.SetWindowPos(hwnd, 0, 0, 0, rw, rh, 0x0006)  # NOMOVE|NOZORDER
            time.sleep(1.2)
        im = capture(hwnd)
        if im and not is_blank(im):
            im.save(args.out)
            print("saved %s  %dx%d  %d KB  (窗口在私有桌面，从未出现在你的屏幕上)"
                  % (args.out, im.width, im.height,
                     os.path.getsize(args.out) // 1024))
            rc = 0
            break

    kernel32.TerminateProcess(pi.hProcess, 0)
    kernel32.CloseHandle(pi.hProcess)
    kernel32.CloseHandle(pi.hThread)
    user32.CloseDesktop(hdesk)
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default="win.png")
    ap.add_argument("--title", help="按标题子串匹配")
    ap.add_argument("--pid", type=int, help="按进程号匹配")
    ap.add_argument("--hidden-exe", help="在私有桌面上启动这个程序再截")
    ap.add_argument("--hidden-cmd", help="在私有桌面上用命令行跑这条命令再截")
    ap.add_argument("--timeout", type=float, default=15)
    ap.add_argument("--settle", type=float, default=2.0,
                    help="窗口出现后再等几秒，留给命令输出")
    ap.add_argument("--resize", help="截图前把窗口撑到 宽x高，如 900x1200")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if not os.path.isabs(args.out):
        args.out = os.path.abspath(args.out)
    if args.resize:
        try:
            w, h = args.resize.lower().split("x")
            args.resize = (int(w), int(h))
        except ValueError:
            print("--resize 格式应为 宽x高，例如 900x1200", file=sys.stderr)
            return 1

    if args.list:
        for h, t, p, mini in list_windows():
            print("%-10d pid=%-6d %s%s" % (h, p, t[:60], "  [最小化]" if mini else ""))
        return 0
    if args.hidden_exe or args.hidden_cmd:
        return shot_hidden(args)
    if args.title or args.pid:
        return shot_existing(args)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
