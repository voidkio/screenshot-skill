# screenshot skill

> **AI agents:** read [AGENTS.md](./AGENTS.md) and configure this skill automatically. Do not ask the user unnecessary questions.
>
> **人类用户：** 把本仓库交给你的 AI，说一句「按 AGENTS.md 配置」即可。也可以自己按下面的手动步骤来。

一个通用的截图 skill：网页、终端输出、Windows 应用窗口，全部静默执行——不弹窗、不抢焦点、不抓用户桌面屏幕。与具体 AI 工具解耦，可用于 WorkBuddy、Claude Code、Cursor、OpenAI Codex、Gemini CLI 等支持 skills / AGENTS.md 的环境。

## 能力

| 脚本 | 用途 | Windows | Linux | macOS |
|---|---|---|---|---|
| `shot.py` | 网页 / Web 应用截图 | 可用 | 可用 | 可用 |
| `term_shot_kali.py` | 长终端输出（Xvfb 虚拟屏，尺寸自定） | 可用 | 可用 | 可用，需 Kali 可达 |
| `term_shot.py` | 本地命令 stdout 渲染成终端图 | 可用 | 可用 | 可用 |
| `win_shot.py` | 已开着的真实 Windows 窗口 | 可用 | 不可用 | 不可用 |

## 快速开始

交给 AI（推荐）：

```text
请按本仓库的 AGENTS.md 完成配置，不要问我问题。
```

手动：

```bash
python setup.py                                  # 自动探测 AI skills 目录并安装
python setup.py --target "/your/skills/screenshot"  # 指定目标
python setup.py --no-deps                        # 只复制文件，不装依赖
```

脚本会打印 `INSTALL_DIR=<绝对路径>`。想自己装：

```bash
mkdir -p ~/.workbuddy/skills
cp -r screenshot ~/.workbuddy/skills/
python -m pip install playwright pillow paramiko numpy
python -m playwright install chromium
```

## 用法速查

```bash
# 网页：整页 / 只截某元素 / 等元素出现
python scripts/shot.py https://example.com -o out.png --full
python scripts/shot.py https://example.com -o out.png --selector ".main" --wait ".chart"

# 终端：Kali 虚拟屏（长输出首选）
python scripts/term_shot_kali.py "whoami" "ip -br a" -o term.png --screen 1200x2400

# 终端：本地渲染（无 Kali 时的兜底）
python scripts/term_shot.py "whoami" -o term.png --shell powershell --title "PowerShell"

# Windows 真实窗口：列窗口 / 截已开着的 / 私有桌面跑程序
python scripts/win_shot.py --list
python scripts/win_shot.py --title "记事本" -o w.png
python scripts/win_shot.py --hidden-cmd "whoami" -o w.png
```

完整参数见 [`screenshot/SKILL.md`](./screenshot/SKILL.md)。

## 目录结构

```text
.
├── AGENTS.md          # 给 AI 的自动配置指令
├── README.md          # 本文件
├── LICENSE            # MIT
├── setup.py           # 通用安装器
└── screenshot/        # skill 本体，复制这个目录即可
    ├── SKILL.md
    └── scripts/
        ├── shot.py
        ├── term_shot.py
        ├── term_shot_kali.py
        └── win_shot.py
```

## 已知边界

- `win_shot.py` 截不到最小化窗口；私有桌面只对经典 Win32 程序有效，conhost 和 UWP / WinUI 不适用。
- Windows 窗口高度受物理屏幕限制（实测约 882px），长输出请走 Kali/Xvfb。
- CJK 字体回退偶尔不稳，可能出现方块字，交付前先看一眼图。
- `term_shot_kali.py` 的连接配置支持 `--config`、环境变量 `KALI_MCP_CONFIG`、默认路径 `~/.workbuddy/kali-mcp-config.json`。

## License

MIT —— 见 [LICENSE](./LICENSE)。
