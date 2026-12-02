---
name: screenshot
description: Capture screenshots of web pages, terminal output, and real Windows application windows — silently, without popping windows onto the user's desktop or stealing focus. This skill should be used whenever the user asks to screenshot a page, a terminal, a command's output, an application window, or needs images of a running system for reports and documentation. Covers headless browser capture (Playwright), real terminal windows via Kali/Xvfb, Windows window capture via PrintWindow, and terminal-text rendering as a fallback.
agent_created: true
---

# 截图

三种目标、四种手段，全部静默执行：不弹窗、不抢焦点、不抓用户桌面屏幕。

## 先选路径

| 要截什么 | 用哪个脚本 | 静默原理 |
|---|---|---|
| 网页 / Web 应用界面 | `scripts/shot.py` | Playwright headless，无 GUI 窗口 |
| 终端（真实窗口，长输出） | `scripts/term_shot_kali.py` | Kali 上 Xvfb，屏幕尺寸自定 |
| 终端（Kali 不通时的兜底） | `scripts/term_shot.py` | 本地把真实 stdout 渲染成图 |
| Windows 应用窗口 | `scripts/win_shot.py` | PrintWindow + 私有桌面 |

判定顺序：网页 → `shot.py`；终端 → 先试 `term_shot_kali.py`，连不上再用 `term_shot.py`；
Windows 原生程序窗口 → `win_shot.py`。

## 一、网页截图

```bash
python scripts/shot.py <URL> -o out.png
    --full              整页（含滚动区）
    --selector ".main"  只截某个元素
    --wait ".chart"     等某元素出现再截
    --delay 1200        加载后额外等待毫秒
    --width/--height    视口，默认 1440x900
    --scale 1.5         像素密度，打印用 1.5
    --cookie "k=v; k2=v2"
    --ua "自定义UA"
    --headed            调试用，弹出窗口
```

需要登录态时优先用 `--cookie`；若令牌只存在前端内存（不写 localStorage），
cookie 注入无效，必须走真实登录页——见下方「登录态」一节。

## 二、终端截图（Kali，首选）

```bash
python scripts/term_shot_kali.py "whoami" "df -h /" -o term.png
    --screen 1560x2200   虚拟屏幕尺寸，输出越长给越高
    --title "kali@kali: ~"
    --wait 9             命令执行后等几秒再截
    --config <json>      Kali 连接配置；也可用环境变量 KALI_MCP_CONFIG
    --keep               保留远端脚本和原图便于排查
```

流程：SSH 到 Kali → 起 Xvfb → 起 xfwm4（有标题栏才像截图）→ 起 qterminal →
`xdotool` 撑满窗口 → 改标题 → 等输出 → `import -window root` → 本地裁剪 → 清理进程。

## 三、终端截图（本地渲染，兜底）

```bash
python scripts/term_shot.py "whoami" -o term.png
    --shell cmd|powershell|bash
    --cwd "E:\\work"     提示符里显示的目录
    --title "命令提示符"
```

真跑命令拿 stdout，再用等宽字体画成终端样式。不是抓屏，与屏幕上开着什么无关。

## 四、Windows 窗口截图

```bash
python scripts/win_shot.py --list                                # 看有哪些窗口
python scripts/win_shot.py --title "记事本" -o w.png              # 截已开着的（零副作用）
python scripts/win_shot.py --pid 1234 -o w.png
python scripts/win_shot.py --hidden-exe "charmap.exe" -o w.png   # 私有桌面上跑
python scripts/win_shot.py --hidden-cmd "whoami" -o w.png
    --settle 2.0        窗口出现后再等几秒，留给命令输出
    --resize 780x1240   截图前把窗口撑大
```

核心是 `PrintWindow(hwnd, dc, PW_RENDERFULLCONTENT)`：让窗口把自己画进离屏位图，
取的是窗口自身渲染结果，不是屏幕像素。因此被遮挡、在后台、在别的桌面上都能截对。

## 必须知道的边界

**最小化的窗口截不到。** DWM 不为最小化窗口合成表面，必须先还原一帧；
Win11 上还原会强制前台切换约 0.2 秒，无法避免。遇到最小化窗口直接跳过或告知用户。

**私有桌面只对经典 Win32 程序有效。**
- 可用：`charmap.exe`、`regedit.exe`、mintty、大部分老式客户端
- 不可用：`conhost`（cmd / PowerShell 的控制台窗口）—— conhost 由系统按交互桌面创建，
  不认 `lpDesktop`，窗口会跑到用户桌面上
- 不可用：WinUI / UWP 打包应用（Win11 新版记事本、设置）—— 同样不认 `lpDesktop`，
  还会留下孤儿进程

拿不准时先 `--list` 看窗口类，或用 `--title` 走「截已存在的窗口」这条零副作用路径。

**Windows 的窗口高度被物理屏幕卡死**（实测上限 882px，改 Y 坐标也没用）。
长输出（如 `ipconfig`）一屏装不下，必须走 Kali/Xvfb——Xvfb 的屏幕尺寸是自己定的。

## 常见坑

**静默失败最难发现。** 脚本不报错但截错东西是常态，务必做自检：

- 比对文件大小：两张图字节数接近（差值 < 1%）说明跳转失败、拍的是同一页
- 文件 < 8KB 通常是空白页或跳到了登录页
- `shot.py` 已内置这条检查，退出码 2 表示可疑

**前端是 hash 路由时，路径要写 `/#/path`。** 写成 `/path` 会整页重载，
路由守卫发现没有登录态就重定向回首页，截到的全是首页。

**登录态：令牌若只存内存，cookie 注入无效。** 必须走真实登录页：
`goto` 登录页 → `fill` 账号密码 → `click` 登录 → `wait_for_url` 等跳转 → 再等 2.5s。

**截图前先撑窗口，再让命令输出。** 终端里已经滚进 scrollback 的内容不会重新显示，
先跑命令后 resize 会丢掉前面几行。

**首次 `chromium.launch()` 有约 10 秒冷启动。** 批量截图应在同一个
`sync_playwright()` 里开多个 page 复用浏览器，不要每次重启。

## 环境依赖

```bash
python -m pip install playwright pillow paramiko numpy
python -m playwright install chromium
```

平台差异：
- `shot.py`、`term_shot_kali.py`、`term_shot.py` 跨平台可用
- `win_shot.py` 仅 Windows（依赖 Win32 API）
- `term_shot.py` 自动探测 Windows / Linux / macOS 的常见等宽与中文字体

Kali 端需要：`Xvfb`、`xfwm4`、`qterminal`、`xdotool`、ImageMagick(`import`)。
连接信息放 json（`{"host": "...", "user": "kali", "password": "...", "port": 22}`），
用 `--config`、`KALI_MCP_CONFIG` 环境变量，或默认路径 `~/.workbuddy/kali-mcp-config.json` 指定。

## 交付习惯

截图存到工作目录下（如 `_shots/` 或 `demo/`），命名用 `shot_<用途>.png`。
给用户前先自己看一眼——尤其检查文字有没有被裁、有没有折行、有没有方块字
（mintty 的 CJK 字体回退不稳，同一张图里部分中文会变成 □）。
