# AGENTS.md —— 给读取本仓库的 AI

你是一个 AI agent。用户把这个仓库交给你，希望你自己完成配置。
**直接执行下面步骤，不要反复问用户。** 只有在遇到无法自动判断的冲突时才提问。

## 目标

把一个名为 `screenshot` 的截图 skill 安装到当前 AI 环境，让后续对话可以直接调用。
它提供网页截图、终端输出截图、Windows 真实窗口截图，全部静默执行（不弹窗、不抢焦点、不抓用户桌面屏幕）。

## 步骤 1：识别当前 AI 环境

检查下列路径，记录所有命中的目录（可能存在多个 AI 工具，逐个列出）：

| 工具 | 用户级 skills 目录 | 项目级 skills 目录 |
|---|---|---|
| WorkBuddy / CodeBuddy | `~/.workbuddy/skills/` | `<workspace>/.workbuddy/skills/` |
| Claude Code | `~/.claude/skills/` | `<workspace>/.claude/skills/` |
| OpenAI Codex | `~/.codex/skills/` | `<workspace>/.codex/skills/` |
| Cursor | `~/.cursor/skills/` | `<workspace>/.cursor/skills/` |
| Gemini CLI | `~/.gemini/skills/` | `<workspace>/.gemini/skills/` |

用户级的 `~` 展开为当前用户 home；Windows 通常是 `C:\Users\<用户名>`。
如果都不存在，就装到当前工作目录下的 `./screenshot/`，并在收尾时把绝对路径告诉用户。

## 步骤 2：执行安装

优先运行一键脚本。它会自动探测上面的目录，复制 skill，安装依赖：

```bash
python setup.py
```

脚本会打印 `INSTALL_DIR=<绝对路径>`，记住这个值，后面验证要用。

如果步骤 1 识别出的目标不是脚本选中的那个，显式指定：

```bash
python setup.py --target "<步骤1选中的目录>/screenshot"
```

如果不想装依赖（离线环境、或稍后再装）：

```bash
python setup.py --no-deps
```

脚本行为：把仓库里的 `screenshot/` 复制到目标；若目标已存在，先备份成
`screenshot.bak-<时间戳>` 再覆盖，不会直接丢旧文件。

## 步骤 3：脚本失败时手动安装

```bash
mkdir -p <目标目录的父目录>
cp -r screenshot "<目标目录>/screenshot"
```

Windows PowerShell：

```powershell
Copy-Item -Recurse -Force screenshot "<目标目录>\screenshot"
```

## 步骤 4：安装依赖（按需）

```bash
python -m pip install playwright pillow paramiko numpy
python -m playwright install chromium
```

各脚本依赖关系：

| 脚本 | 依赖 | 平台 |
|---|---|---|
| `shot.py`（网页截图） | playwright + Chromium | 全平台 |
| `term_shot.py`（本地命令渲染） | pillow | 全平台 |
| `term_shot_kali.py`（长终端输出） | paramiko, pillow, numpy + 一台可达 Kali | 全平台，需 Kali |
| `win_shot.py`（真实窗口） | pillow + Win32 API | 仅 Windows |

依赖装不全不影响其他脚本。缺哪个就只用哪个之外能力，不要因为一个依赖失败就回滚整个安装。

## 步骤 5：验证

```bash
python <INSTALL_DIR>/scripts/shot.py https://example.com -o shot_test.png
python <INSTALL_DIR>/scripts/term_shot.py "whoami" -o term_test.png
```

两张 PNG 能打开、文字没被裁切，即配置成功。验证完删掉测试图。

## 步骤 6：收尾

告诉用户三件事：

1. skill 装到了哪个绝对路径。
2. 哪些能力可用、哪些受平台限制（Windows 窗口截图只在 Windows 有效；Kali 长输出是可选的）。
3. 若所用 AI 工具需要重启才加载 skill，提醒用户重启会话。

## 可选：Kali 长输出配置

`term_shot_kali.py` 需要一台可达的 Kali，且已装 `Xvfb`、`xfwm4`、`qterminal`、`xdotool`、
ImageMagick(`import`)。连接配置三选一：

- 参数 `--config <json路径>`
- 环境变量 `KALI_MCP_CONFIG=<json路径>`
- 默认路径 `~/.workbuddy/kali-mcp-config.json`

json 格式：

```json
{"host": "192.168.1.10", "user": "kali", "password": "...", "port": 22}
```

用户没有 Kali 时跳过，不要为了这项去改动其他脚本。

## 已知边界

- `win_shot.py` 截不到最小化窗口（DWM 不为最小化窗口合成表面）。
- `win_shot.py` 的私有桌面只对经典 Win32 程序有效；conhost 与 UWP / WinUI 应用不认 `lpDesktop`。
- Windows 窗口高度受物理屏幕限制，长输出请用 `term_shot_kali.py`。
- 交付截图前先自检：文字是否被裁、是否折行、是否出现方块字（CJK 字体回退问题）。
