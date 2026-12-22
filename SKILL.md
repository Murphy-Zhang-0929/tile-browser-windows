---
name: tile-browser-windows
description: 在 Windows 上自动平铺排列浏览器窗口，1:1 复刻比特指纹浏览器 Ctrl+Alt+J 自适应排列功能（行列规则已逐像素实测校准）。支持 Chrome、Edge、Firefox 及比特、AdsPower 等 Chromium 内核指纹浏览器的多开窗口。当用户要求"排列/平铺/自适应排列浏览器窗口"、"指纹浏览器多开窗口排列"、"复刻比特 Ctrl+Alt+J 窗口排列"、"关闭窗口后自动补齐重排"、"多窗口一键分屏"、"查找浏览器窗口进程名"时使用。提供热键平铺、再按一次还原布局、窗口增删自动重排、按进程名过滤等能力。
---

# Tile Browser Windows

用 `scripts/win_tiler.py` 完成所有操作。纯 Python 标准库（ctypes 直调 Win32 API），零依赖，Windows 10/11，高分屏 DPI 感知。

## 常用命令

```bash
python scripts/win_tiler.py --now              # 立即平铺一次所有浏览器窗口，然后退出
python scripts/win_tiler.py                    # 常驻：Ctrl+Alt+J 平铺，再按一次恢复原布局
python scripts/win_tiler.py --auto             # 常驻：窗口新开/关闭时自动重排，同时保留热键
python scripts/win_tiler.py --dry-run          # 只打印识别到的窗口和布局，不移动窗口
python scripts/win_tiler.py --list             # 列出所有可见窗口的进程名+标题（找指纹浏览器进程名）
python scripts/win_tiler.py --process xxx.exe --auto   # 只排指定进程的窗口（指纹浏览器适配）
python scripts/win_tiler.py --title-contains "ShardX (" --auto   # 按标题关键词过滤（ShardX 与普通 Chrome 同为 chrome.exe 时精确区分）
python scripts/win_tiler.py --gap 6            # 窗口间留 6px 间隙（默认 0 无缝）
python scripts/win_tiler.py --all              # 排列所有可见应用窗口（默认只排浏览器）
```

`--process` 可重复多次；`--extra-process` 在默认白名单上追加。默认白名单：chrome、msedge、firefox、brave、opera、vivaldi、bitbrowser、sunbrowser（AdsPower）、360chrome、360se、qqbrowser、sogouexplorer。

## 排列行为（与比特浏览器 7.2.1 实测一致，勿随意改动）

- 行数 = `floor(√n)`，列数 = `ceil(n / 行数)`：3→1行3列、4→2x2、6→2行3列、9→3x3、10→3行4列。
- 所有窗口统一拉到**主显示器工作区**（扣除任务栏）均分平铺，副屏窗口也移回主屏。
- 最小化/最大化窗口先 `ShowWindow(SW_RESTORE)` 再排列。
- 标题前导数字（如比特窗口 `1-xxx-工作台`）决定排列顺序，其余按标题排序。
- 快照用 `GetWindowPlacement`，还原时恢复位置、尺寸及最小化/最大化状态。

## 指纹浏览器适配流程

1. 让用户先打开几个目标浏览器窗口，运行 `--list` 找到其进程名。
2. 用 `--process <进程名> --auto` 常驻即可：开窗自动入列、关窗自动补齐。
3. 不确定时先 `--dry-run` 确认识别到的窗口集合正确，再实际排列。

## 注意事项

- 热键被其他程序（如比特客户端）注册时，自动切换 WH_KEYBOARD_LL 键盘钩子监听，不拦截按键，可与比特共存。
- `--auto` 为 1.5 秒轮询窗口集合，集合变化才重排，不打断用户手动拖动。
- 常驻监听是前台进程：验证时以后台任务启动，测试结束必须停止，不要擅自留在后台。
- 不得主动关闭用户的窗口或档案；演示排列用 `--now` 或热键即可。
- 实测验证方法：排列后用脚本内 `collect_windows` 读取各窗口 `rect`，与 `compute_layout` 的目标矩形逐一比对。
