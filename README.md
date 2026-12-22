# tile-browser-windows

在 Windows 上一键平铺排列浏览器窗口 —— **1:1 复刻比特指纹浏览器 `Ctrl+Alt+J` 自适应排列**，并扩展为任意浏览器通用，同时也是一个可直接使用的 Kimi Skill。

纯 Python 标准库（ctypes 直调 Win32 API），**零依赖**，Windows 10 / 11。

## 特性

- **热键平铺**：`Ctrl+Alt+J` 按一下排列所有浏览器窗口，**再按一次恢复原布局**（位置、尺寸、最小化状态都还原）。
- **自动重排**：`--auto` 模式下，新开窗口自动入列、关闭窗口自动补齐空位，无需按任何键。
- **与比特逐像素一致的布局规则**：行数 = `floor(√n)`，列数 = `ceil(n / 行数)`，主屏工作区均分；副屏窗口自动拉回主屏，最小化窗口自动恢复。
- **指纹浏览器通用**：比特、AdsPower 等 Chromium 内核指纹浏览器多开窗口均可排列，`--process` 指定进程名即可。
- **热键冲突自动兼容**：热键被比特等程序占用时，自动切换低级键盘钩子监听，不拦截按键、可共存。
- 高分屏 Per-Monitor DPI 感知，多显示器工作区正确计算。

## 效果演示

排列前 —— 多个 Chrome 访客窗口层叠堆在一起：

![排列前：窗口层叠](screenshots/before.jpg)

排列后 —— 一键平铺为 2 × 2，均分整个屏幕：

![排列后：2x2 平铺](screenshots/after.jpg)

10 个指纹浏览器窗口自动排成 3 行 4 列：

![10 个窗口平铺](screenshots/grid-10.jpg)

## 与比特原生功能的对照实测

| 窗口数 | 比特原生布局 | 本工具 | 结果 |
|---|---|---|---|
| 3 | 1 行 3 列 | 1 行 3 列 | 逐像素一致 |
| 4 | 2 × 2 | 2 × 2 | 逐像素一致 |
| 6 | 2 行 3 列 | 2 行 3 列 | 逐像素一致 |
| 9 | 3 × 3 | 3 × 3 | 逐像素一致 |
| 10 | 3 行 4 列 | 3 行 4 列 | 逐像素一致 |

## 下载

- **[win_tiler.exe](https://github.com/Murphy-Zhang-0929/tile-browser-windows/releases/download/v1.0.0/win_tiler.exe)** — 免安装 Python，下载即用（命令行运行，如 `win_tiler.exe --auto`）
- **[tile-browser-windows.skill](https://github.com/Murphy-Zhang-0929/tile-browser-windows/releases/download/v1.0.0/tile-browser-windows.skill)** — Kimi 技能包
- 全部发布见 [Releases](https://github.com/Murphy-Zhang-0929/tile-browser-windows/releases)

## 快速开始

```bash
# 立即平铺一次所有浏览器窗口
python scripts/win_tiler.py --now

# 常驻监听：Ctrl+Alt+J 平铺，再按一次恢复原布局
python scripts/win_tiler.py

# 自动模式：窗口新开 / 关闭时自动重排（同时保留热键）
python scripts/win_tiler.py --auto

# 只排你的指纹浏览器（以 AdsPower 为例，进程名 sunbrowser.exe）
python scripts/win_tiler.py --process sunbrowser.exe --auto

# 不知道进程名？列出所有可见窗口的进程名和标题
python scripts/win_tiler.py --list

# 只预览布局，不移动任何窗口
python scripts/win_tiler.py --dry-run
```

其他参数：`--gap N` 窗口间隙像素、`--all` 排列所有可见应用窗口、`--extra-process` 追加进程白名单。

默认浏览器白名单：Chrome、Edge、Firefox、Brave、Opera、Vivaldi、比特（bitbrowser）、AdsPower（sunbrowser）、360、QQ、搜狗浏览器。

## 作为 Kimi Skill 使用

本仓库同时是一个标准 Skill 包（`SKILL.md` + `scripts/`）。将本目录放入 Kimi 的 skills 目录（如 `daimon/skills/tile-browser-windows/`），新会话中说"排列浏览器窗口""指纹浏览器多开窗口平铺""复刻比特 Ctrl+Alt+J"即可触发。

## 实现原理

1. **窗口枚举**：`EnumWindows` + 进程名白名单过滤浏览器顶层窗口。
2. **布局算法**：行数 = `floor(√n)`，列数 = `ceil(n / 行数)`（从比特原生功能实测反推），按主屏工作区均分网格。
3. **窗口搬运**：`ShowWindow(SW_RESTORE)` 还原后 `SetWindowPos` 写入位置尺寸，不改层级、不抢焦点。
4. **热键**：优先 `RegisterHotKey`，被占用时降级 `WH_KEYBOARD_LL` 键盘钩子（只监听不拦截）。
5. **自动重排**：1.5 秒轮询窗口集合，集合变化才触发，不打断手动拖动。
6. **布局还原**：`GetWindowPlacement` 快照，恢复位置尺寸与最小化 / 最大化状态。

## License

MIT
