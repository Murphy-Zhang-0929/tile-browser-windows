# -*- coding: utf-8 -*-
"""
win_tiler.py — 复刻比特指纹浏览器 Ctrl+Alt+J「自适应排列浏览器窗口」功能。

用法：
    python win_tiler.py            常驻后台，按 Ctrl+Alt+J 平铺所有浏览器窗口，再按一次恢复原布局
    python win_tiler.py --now      立即排列一次后退出（不监听热键）
    python win_tiler.py --dry-run  只打印识别到的窗口和计算出的布局，不移动任何窗口
    python win_tiler.py --all      排列所有可见应用窗口（默认只排浏览器）
    python win_tiler.py --gap 6    窗口之间留 6 像素间隙（默认 0，无缝平铺）
    python win_tiler.py --extra-process bitbrowser.exe   追加自定义进程名（可重复）

特性（已对照比特浏览器 7.2.1 实测校准）：
  - 行列规则与比特一致：行数 = floor(sqrt(n))，列数 = ceil(n/行数)，
    如 3→1行3列、4→2x2、6→2行3列、9→3x3、10→3行4列。
  - 所有窗口统一拉到主显示器工作区平铺（副屏窗口也会移回主屏），与比特一致。
  - 自动还原最小化 / 最大化的窗口；标题前导数字（如比特窗口 '1-xxx'）决定排列顺序。
  - 再按一次 Ctrl+Alt+J 恢复排列前的窗口位置和大小（比特没有的增强）。
  - 纯标准库（ctypes 直调 Win32 API），无需安装依赖；高分屏 DPI 感知。
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import math
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------- Win32 常量 ----------
SW_RESTORE = 9
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
MONITOR_DEFAULTTONEAREST = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
HOTKEY_ID = 1
VK_J = 0x4A

BROWSER_PROCESSES = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
    "opera.exe", "vivaldi.exe", "bitbrowser.exe", "sunbrowser.exe",
    "360chrome.exe", "360se.exe", "qqbrowser.exe", "sogouexplorer.exe",
}


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG),
                ("right", wt.LONG), ("bottom", wt.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", wt.DWORD)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("message", wt.UINT),
                ("wParam", wt.WPARAM), ("lParam", wt.LPARAM),
                ("time", wt.DWORD), ("pt", wt.POINT)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HANDLE
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT]
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD,
                                                wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def set_dpi_awareness():
    """高分屏下让坐标按物理像素计算，避免缩放错位。"""
    for attempt in (
        lambda: user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)),  # Per Monitor V2
        lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
        lambda: user32.SetProcessDPIAware(),
    ):
        try:
            attempt()
            return
        except Exception:
            continue


def process_name_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wt.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def is_maximized_or_minimized(hwnd):
    return bool(user32.IsZoomed(hwnd)) or bool(user32.IsIconic(hwnd))


def collect_windows(allowed_processes, title_contains=None):
    """枚举可见、有标题的顶层窗口，按进程名过滤，保持 Z 序（最近使用在前）。
    title_contains：可选标题关键词过滤（不区分大小写），如 'ShardX'。"""
    results = []
    keyword = title_contains.lower() if title_contains else None

    def callback(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        # 跳过工具窗口（悬浮条等）
        ex_style = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        if ex_style & 0x00000080:  # WS_EX_TOOLWINDOW
            return True
        if allowed_processes is not None:
            if process_name_of(hwnd) not in allowed_processes:
                return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        if keyword and keyword not in title.value.lower():
            return True
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        results.append({
            "hwnd": hwnd,
            "title": title.value,
            "process": process_name_of(hwnd),
            "rect": (rect.left, rect.top, rect.right, rect.bottom),
        })
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return results


def work_area_of(hwnd):
    """返回窗口所在显示器的工作区（去掉任务栏）。"""
    monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    w = info.rcWork
    return (w.left, w.top, w.right, w.bottom)


def grid_dims(n):
    """与比特浏览器实测一致的行列规则：
    行数 = floor(sqrt(n))，列数 = ceil(n / 行数)。
    实测对照：3→1x3、4→2x2、6→2x3、9→3x3、10→3x4（行x列）。
    """
    rows = max(1, math.isqrt(n))
    cols = math.ceil(n / rows)
    return cols, rows


def primary_work_area():
    """主显示器工作区（去掉任务栏）。比特会把所有窗口统一到主屏排列。"""
    rect = RECT()
    if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
        raise ctypes.WinError(ctypes.get_last_error())
    return (rect.left, rect.top, rect.right, rect.bottom)


def window_sort_key(win):
    """比特窗口标题形如 '1-xxx-工作台'，按前导序号排序，保证与比特排列顺序一致。"""
    title = win["title"]
    prefix = title.split("-", 1)[0].strip()
    if prefix.isdigit():
        return (0, int(prefix), title)
    return (1, 0, title)


def compute_layout(windows, gap=0):
    """与比特一致：所有窗口按序号顺序统一平铺到主屏工作区。"""
    windows = sorted(windows, key=window_sort_key)
    left, top, right, bottom = primary_work_area()
    area_w, area_h = right - left, bottom - top
    n = len(windows)
    cols, rows = grid_dims(n)
    cell_w = (area_w - gap * (cols - 1)) // cols
    cell_h = (area_h - gap * (rows - 1)) // rows
    placements = []
    plan_lines = [f"  主屏工作区 {area_w}x{area_h} @({left},{top})：{n} 个窗口 → {rows} 行 x {cols} 列"]
    for i, win in enumerate(windows):
        row, col = divmod(i, cols)
        x = left + col * (cell_w + gap)
        y = top + row * (cell_h + gap)
        placements.append((win["hwnd"], x, y, cell_w, cell_h))
        plan_lines.append(f"    [{win['process']}] {win['title'][:40]} → 位置({x},{y}) 尺寸 {cell_w}x{cell_h}")
    return placements, plan_lines


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wt.UINT), ("flags", wt.UINT), ("showCmd", wt.UINT),
                ("ptMinPosition", wt.POINT), ("ptMaxPosition", wt.POINT),
                ("rcNormalPosition", RECT)]


def snapshot_window(hwnd):
    """快照窗口的正常位置与显示状态（最小化窗口取还原位置，而非 -32000 坐标）。"""
    wp = WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    r = wp.rcNormalPosition
    return (hwnd, (r.left, r.top, r.right, r.bottom), wp.showCmd)


_saved_layout = None  # 排列前的快照，用于再按一次热键还原


def arrange(dry_run=False, allowed=None, gap=0, title_contains=None):
    global _saved_layout
    windows = collect_windows(allowed, title_contains)
    if not windows:
        print("没有找到可排列的浏览器窗口。")
        return
    placements, plan = compute_layout(windows, gap)
    print("\n".join(plan))
    if dry_run:
        print("（dry-run，未移动任何窗口）")
        return
    if _saved_layout is None:
        _saved_layout = [snapshot_window(w["hwnd"]) for w in windows]
    for hwnd, x, y, w, h in placements:
        if is_maximized_or_minimized(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetWindowPos(hwnd, None, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE)
    print(f"已平铺 {len(placements)} 个窗口。再按一次 Ctrl+Alt+J 可恢复原布局。")


def restore():
    global _saved_layout
    if not _saved_layout:
        return
    count = 0
    for hwnd, (left, top, right, bottom), show_cmd in _saved_layout:
        if not user32.IsWindow(hwnd):
            continue
        if is_maximized_or_minimized(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetWindowPos(hwnd, None, left, top, right - left, bottom - top,
                            SWP_NOZORDER | SWP_NOACTIVATE)
        if show_cmd == 2:    # 原本是最小化
            user32.ShowWindow(hwnd, 6)
        elif show_cmd == 3:  # 原本是最大化
            user32.ShowWindow(hwnd, 3)
        count += 1
    _saved_layout = None
    print(f"已恢复 {count} 个窗口的原始位置。")


def toggle(dry_run=False, allowed=None, gap=0, title_contains=None):
    if _saved_layout is not None:
        restore()
    else:
        arrange(dry_run=dry_run, allowed=allowed, gap=gap, title_contains=title_contains)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HANDLE
user32.CallNextHookEx.argtypes = [wt.HANDLE, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_long


def install_keyboard_hook(thread_id, on_trigger):
    """低级键盘钩子监听 Ctrl+Alt+J：不占用系统热键、不拦截按键，
    因此可与比特浏览器自身的 Ctrl+Alt+J 共存。"""
    state = {"last": 0.0}

    def proc(nCode, wParam, lParam):
        if nCode == 0 and wParam in (0x0100, 0x0104):  # WM_KEYDOWN / WM_SYSKEYDOWN
            kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if kb.vkCode == VK_J:
                ctrl = user32.GetAsyncKeyState(0x11) & 0x8000  # VK_CONTROL
                alt = user32.GetAsyncKeyState(0x12) & 0x8000   # VK_MENU
                now = time.time()
                if ctrl and alt and now - state["last"] > 1.0:
                    state["last"] = now
                    on_trigger()
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    callback = HOOKPROC(proc)  # 保持引用，防止被 GC
    hook = user32.SetWindowsHookExW(13, callback, kernel32.GetModuleHandleW(None), 0)  # WH_KEYBOARD_LL
    if not hook:
        raise ctypes.WinError(ctypes.get_last_error())
    return hook, callback


def message_pump(allowed, gap, auto=False, title_contains=None):
    """统一事件循环：处理热键消息；--auto 时每 1.5 秒轮询窗口集合，
    窗口新开 / 关闭导致集合变化时自动重排（去抖，不打断手动拖动）。"""
    user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
    msg = MSG()
    last_check = 0.0
    last_hwnds = None
    if auto:
        print("自动重排已开启：窗口新开或关闭时会自动平铺，无需按热键。")
    while True:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                toggle(allowed=allowed, gap=gap, title_contains=title_contains)
        if auto:
            now = time.time()
            if now - last_check >= 1.5:
                last_check = now
                current = {w["hwnd"] for w in collect_windows(allowed, title_contains)}
                if last_hwnds is None:
                    last_hwnds = current
                elif current != last_hwnds:
                    last_hwnds = current
                    print(f"检测到窗口数量变化（当前 {len(current)} 个），自动重排……")
                    arrange(allowed=allowed, gap=gap, title_contains=title_contains)
        time.sleep(0.1)


def hotkey_loop(allowed, gap, auto=False, title_contains=None):
    thread_id = kernel32.GetCurrentThreadId()
    registered = user32.RegisterHotKey(None, HOTKEY_ID,
                                       MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_J)
    hook = callback = None
    if registered:
        print("热键 Ctrl+Alt+J 已注册，正在后台监听……")
    else:
        print("Ctrl+Alt+J 已被其他程序（如比特浏览器）注册，改用键盘钩子监听，可与其共存。")
        hook, callback = install_keyboard_hook(
            thread_id,
            lambda: user32.PostThreadMessageW(thread_id, WM_HOTKEY, HOTKEY_ID, 0))
    print("按一下：平铺窗口；再按一下：恢复原布局。关闭本窗口即退出。")
    try:
        message_pump(allowed, gap, auto=auto, title_contains=title_contains)
    except KeyboardInterrupt:
        pass
    finally:
        if registered:
            user32.UnregisterHotKey(None, HOTKEY_ID)
        if hook:
            user32.UnhookWindowsHookEx(hook)


def main():
    parser = argparse.ArgumentParser(description="Ctrl+Alt+J 自适应平铺浏览器窗口")
    parser.add_argument("--now", action="store_true", help="立即排列一次后退出")
    parser.add_argument("--dry-run", action="store_true", help="只打印布局，不移动窗口")
    parser.add_argument("--all", action="store_true", help="排列所有可见应用窗口")
    parser.add_argument("--gap", type=int, default=0, help="窗口间隙像素，默认 0")
    parser.add_argument("--extra-process", action="append", default=[],
                        help="追加要匹配的进程名，可重复使用")
    parser.add_argument("--process", action="append", default=[],
                        help="只匹配指定进程名（覆盖默认浏览器白名单），可重复使用")
    parser.add_argument("--auto", action="store_true",
                        help="自动重排：窗口新开/关闭时自动平铺，无需热键")
    parser.add_argument("--list", action="store_true",
                        help="列出所有可见窗口的进程名和标题（用于查找指纹浏览器进程名）")
    parser.add_argument("--title-contains", default=None,
                        help="只匹配标题包含指定关键词的窗口，如 ShardX（指纹浏览器与普通 Chrome 同进程名时使用）")
    args = parser.parse_args()

    set_dpi_awareness()

    if args.list:
        for w in collect_windows(None, args.title_contains):
            print(f"{w['process']:30s} {w['title'][:60]}")
        return

    if args.process:
        allowed = {p.lower() for p in args.process}
    elif args.all:
        allowed = None
    else:
        allowed = BROWSER_PROCESSES | {p.lower() for p in args.extra_process}

    if args.now or args.dry_run:
        arrange(dry_run=args.dry_run, allowed=allowed, gap=args.gap,
                title_contains=args.title_contains)
    else:
        hotkey_loop(allowed, args.gap, auto=args.auto, title_contains=args.title_contains)


if __name__ == "__main__":
    main()
