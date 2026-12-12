# -*- coding: utf-8 -*-
"""
角色的系統匣小魚 + 全域快捷鍵   pet_tray.py      （只支援 Windows，只用 Python 內建功能）

  * 右下角系統匣出現一隻小魚：
      左鍵雙擊＝叫出／收起聊天視窗
      右鍵選單＝叫出聊天視窗、隱藏／顯示角色、靜音、全部關閉
  * 全域快捷鍵（在任何程式裡都能按）：
      Alt+Space      叫出／收起聊天視窗（被別的程式佔用時自動改成 Ctrl+Alt+Space）
      Ctrl+Alt+H     隱藏／顯示角色（她和聊天視窗一起；移動鍵會跟著她藏）
  * 聊天視窗的位置和大小會記在 window_pos.json，重開時放回原處

由 stage_ui.py 自動帶起來（它會把連線資訊用環境變數傳過來）。settings.txt 可選設定：
    TRAY=1                    0＝不要系統匣小魚和快捷鍵
    HOTKEY_CHAT=alt+space     叫出聊天視窗的快捷鍵（填 none 關閉）
    HOTKEY_HIDE=ctrl+alt+h    隱藏／顯示角色的快捷鍵（填 none 關閉）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
POS_FILE = HERE / "window_pos.json"
ICON_FILE = HERE / "fish.ico"
CHAT_TITLE = f"{_PN}"                       # stage_ui.py 網頁的 <title>

MOD = {"alt": 0x0001, "ctrl": 0x0002, "control": 0x0002, "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT = 0x4000
VK_NAMES = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backquote": 0xC0, "`": 0xC0}
for _i in range(1, 13):
    VK_NAMES["f%d" % _i] = 0x6F + _i


# ---------------------------------------------------------------------------
# 純計算（任何系統都能測）
# ---------------------------------------------------------------------------
def parse_hotkey(text):
    """'ctrl+alt+h' -> (mods, vk)；空白或 none -> None；看不懂 -> ValueError"""
    t = (text or "").strip().lower().replace(" ", "")
    if t in ("", "none", "off", "0"):
        return None
    parts = [p for p in t.split("+") if p]
    mods, key = 0, None
    for p in parts:
        if p in MOD:
            mods |= MOD[p]
        elif key is None:
            key = p
        else:
            raise ValueError("快捷鍵只能有一個主鍵：%s" % text)
    if key is None:
        raise ValueError("快捷鍵少了主鍵：%s" % text)
    if key in VK_NAMES:
        vk = VK_NAMES[key]
    elif len(key) == 1 and ("a" <= key <= "z" or "0" <= key <= "9"):
        vk = ord(key.upper())
    else:
        raise ValueError("看不懂的按鍵：%s" % key)
    if mods == 0:
        raise ValueError("快捷鍵至少要配 Ctrl／Alt／Shift／Win：%s" % text)
    return mods, vk


def hotkey_label(text):
    return "+".join(p.capitalize() for p in (text or "").replace(" ", "").split("+"))


def read_settings(path):
    cfg = {}
    try:
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip().upper()] = v.strip()
    except Exception:
        pass
    return cfg


def load_pos(path=POS_FILE):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_pos(key, value, path=POS_FILE):
    """只改自己那一格（移動鍵和系統匣共用這個檔）。"""
    d = load_pos(path)
    d[key] = value
    tmp = Path(str(path) + ".tmp")
    try:
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except Exception:
        pass


def clamp_rect(rect, virt):
    """把視窗拉回畫面內（例如上次在第二螢幕、這次沒接）。rect=(x,y,w,h)，virt=(vx,vy,vw,vh)"""
    x, y, w, h = rect
    vx, vy, vw, vh = virt
    w = max(320, min(w, vw))
    h = max(300, min(h, vh))
    x = max(vx, min(x, vx + vw - w))
    y = max(vy, min(y, vy + vh - h))
    return x, y, w, h


def fish_ico(size=32):
    """畫一隻小藍魚，回傳 .ico 檔的位元組（32 位元 BGRA）。"""
    px = [[(0, 0, 0, 0)] * size for _ in range(size)]
    s = size / 32.0
    body, belly, dark = (255, 170, 74, 255), (255, 228, 190, 255), (90, 50, 20, 255)   # B,G,R,A
    for yy in range(size):
        for xx in range(size):
            x, y = (xx + .5) / s, (yy + .5) / s
            ex, ey = (x - 14) / 11.5, (y - 16) / 8.5                 # 身體（橢圓）
            in_body = ex * ex + ey * ey <= 1
            in_tail = 23 <= x <= 31 and abs(y - 16) <= (x - 23) * 0.95 + 1  # 尾巴（三角）
            if in_body:
                px[yy][xx] = belly if (y > 18 and ex * ex + ((y - 16) / 8.5) ** 2 <= .75) else body
            elif in_tail:
                px[yy][xx] = body
            if (x - 8) ** 2 + (y - 14) ** 2 <= 2.6:                   # 眼睛
                px[yy][xx] = dark
    xor = b"".join(bytes(px[yy][xx]) for yy in range(size - 1, -1, -1) for xx in range(size))
    row = ((size + 31) // 32) * 4
    andmask = bytes(row * size)                                       # 全 0：交給 alpha 決定透明
    bih = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(xor) + len(andmask), 0, 0, 0, 0)
    img = bih + xor + andmask
    head = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(img), 6 + 16)
    return head + entry + img


# ---------------------------------------------------------------------------
# Windows 部分
# ---------------------------------------------------------------------------
def main():
    if os.name != "nt":
        print("系統匣小魚只能在 Windows 上用。")
        return 1
    import ctypes
    import urllib.request
    from ctypes import wintypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    user32, shell32, kernel32 = ctypes.windll.user32, ctypes.windll.shell32, ctypes.windll.kernel32
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                    ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                    ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]

    class MSG(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT), ("wParam", wintypes.WPARAM),
                    ("lParam", wintypes.LPARAM), ("time", wintypes.DWORD), ("pt", wintypes.POINT)]

    def sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)

    H, U, I = wintypes.HWND, wintypes.UINT, ctypes.c_int
    sig(user32.DefWindowProcW, LRESULT, H, U, wintypes.WPARAM, wintypes.LPARAM)
    sig(user32.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WNDCLASSW))
    sig(user32.CreateWindowExW, H, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        I, I, I, I, H, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
    sig(user32.LoadImageW, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, U, I, I, U)
    sig(user32.LoadIconW, wintypes.HICON, wintypes.HINSTANCE, ctypes.c_void_p)
    sig(user32.RegisterHotKey, wintypes.BOOL, H, I, U, U)
    sig(user32.UnregisterHotKey, wintypes.BOOL, H, I)
    sig(user32.CreatePopupMenu, wintypes.HMENU)
    sig(user32.AppendMenuW, wintypes.BOOL, wintypes.HMENU, U, ctypes.c_size_t, wintypes.LPCWSTR)
    sig(user32.TrackPopupMenu, wintypes.BOOL, wintypes.HMENU, U, I, I, I, H, ctypes.c_void_p)
    sig(user32.DestroyMenu, wintypes.BOOL, wintypes.HMENU)
    sig(user32.SetForegroundWindow, wintypes.BOOL, H)
    sig(user32.GetForegroundWindow, H)
    sig(user32.PostMessageW, wintypes.BOOL, H, U, wintypes.WPARAM, wintypes.LPARAM)
    sig(user32.ShowWindow, wintypes.BOOL, H, I)
    sig(user32.IsWindowVisible, wintypes.BOOL, H)
    sig(user32.IsIconic, wintypes.BOOL, H)
    sig(user32.IsWindow, wintypes.BOOL, H)
    sig(user32.GetWindowRect, wintypes.BOOL, H, ctypes.POINTER(wintypes.RECT))
    sig(user32.SetWindowPos, wintypes.BOOL, H, H, I, I, I, I, U)
    sig(user32.EnumWindows, wintypes.BOOL, ENUMPROC, wintypes.LPARAM)
    sig(user32.GetWindowThreadProcessId, wintypes.DWORD, H, ctypes.POINTER(wintypes.DWORD))
    sig(user32.GetWindowTextW, I, H, wintypes.LPWSTR, I)
    sig(user32.GetClassNameW, I, H, wintypes.LPWSTR, I)
    sig(user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
    sig(user32.SetTimer, ctypes.c_size_t, H, ctypes.c_size_t, U, ctypes.c_void_p)
    sig(user32.GetMessageW, wintypes.BOOL, ctypes.POINTER(MSG), H, U, U)
    sig(user32.TranslateMessage, wintypes.BOOL, ctypes.POINTER(MSG))
    sig(user32.DispatchMessageW, LRESULT, ctypes.POINTER(MSG))
    sig(user32.RegisterWindowMessageW, U, wintypes.LPCWSTR)
    sig(user32.GetSystemMetrics, I, I)
    sig(user32.AllowSetForegroundWindow, wintypes.BOOL, wintypes.DWORD)
    sig(shell32.Shell_NotifyIconW, wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
    sig(kernel32.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR)
    sig(kernel32.GetConsoleWindow, H)
    sig(kernel32.OpenProcess, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    sig(kernel32.TerminateProcess, wintypes.BOOL, wintypes.HANDLE, U)
    sig(kernel32.WaitForSingleObject, wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD)
    sig(kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)

    WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_HOTKEY, WM_TIMER, WM_NULL = 0x0002, 0x0010, 0x0111, 0x0312, 0x0113, 0
    WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_LBUTTONUP = 0x0203, 0x0205, 0x0202
    WM_TRAY = 0x8000 + 1
    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
    SW_HIDE, SW_SHOW, SW_MINIMIZE, SW_RESTORE = 0, 5, 6, 9
    MF_STRING, MF_SEPARATOR, MF_CHECKED, MF_GRAYED = 0, 0x800, 0x8, 0x1
    TPM_RETURNCMD, TPM_RIGHTBUTTON = 0x100, 0x2
    SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
    HK_CHAT, HK_HIDE = 1, 2
    CMD_CHAT, CMD_HIDE, CMD_MUTE, CMD_QUIT = 101, 102, 103, 199
    CMD_WEB, CMD_GAMES, CMD_CAL = 104, 105, 106          # 🖥️ 全部功能（手機版那一套）

    cfg = read_settings(HERE / "settings.txt")
    ui_token = os.environ.get("DAFEIYU_UI_TOKEN", "")
    ui_port = os.environ.get("DAFEIYU_UI_PORT", "")
    st = {"hidden": [], "muted": False, "chat": None, "chat_rect": None, "restored": False,
          "chat_key": "", "hide_key": "", "quitting": False}

    # ---- 找視窗 ----
    def windows_of(match):
        out = []

        def cb(hwnd, _):
            if match(hwnd):
                out.append(hwnd)
            return True

        user32.EnumWindows(ENUMPROC(cb), 0)
        return out

    def pid_of(hwnd):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        return p.value

    def text_of(hwnd, fn=user32.GetWindowTextW):
        buf = ctypes.create_unicode_buffer(256)
        fn(hwnd, buf, 256)
        return buf.value

    def stage_pid():
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        try:
            files = sorted((home / ".dsh").glob("**/endpoint.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except Exception:
            return None
        for f in files:
            try:
                pid = json.loads(f.read_text(encoding="utf-8-sig")).get("pid")
                if pid:
                    return int(pid)
            except Exception:
                pass
        return None

    def pet_windows():
        pid = stage_pid()
        if not pid:
            return []
        return windows_of(lambda h: pid_of(h) == pid and user32.IsWindowVisible(h))

    def find_chat():
        h = st["chat"]
        if h and user32.IsWindow(h) and text_of(h) == CHAT_TITLE:
            return h
        spid = stage_pid()
        hs = windows_of(lambda h: text_of(h) == CHAT_TITLE and text_of(h, user32.GetClassNameW) == "Chrome_WidgetWin_1"
                        and pid_of(h) != spid)
        st["chat"] = hs[0] if hs else None
        return st["chat"]

    def rect_of(h):
        r = wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        return [r.left, r.top, r.right - r.left, r.bottom - r.top]

    def virt():
        return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))

    def find_edge():
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                p = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                if p.exists():
                    return str(p)
        return None

    def open_chat():
        """聊天視窗被關掉了：重新開一個，開在上次的位置。"""
        if not ui_port:
            return
        url = "http://127.0.0.1:%s/" % ui_port
        args = ["--app=" + url]
        saved = load_pos().get("chat")
        if isinstance(saved, list) and len(saved) == 4:
            x, y, w, h = clamp_rect(saved, virt())
            args += ["--window-size=%d,%d" % (w, h), "--window-position=%d,%d" % (x, y)]
        else:
            args += ["--window-size=460,780"]
        edge = find_edge()
        try:
            if edge:
                subprocess.Popen([edge] + args)
            else:
                os.startfile(url)
        except Exception as e:
            print("[小魚] 開聊天視窗失敗：%s" % e)

    # ---- 動作 ----
    def toggle_chat():
        h = find_chat()
        if not h:
            open_chat()
            return
        if user32.IsWindowVisible(h) and not user32.IsIconic(h) and user32.GetForegroundWindow() == h:
            user32.ShowWindow(h, SW_MINIMIZE)
        else:
            user32.ShowWindow(h, SW_RESTORE if user32.IsIconic(h) else SW_SHOW)
            user32.SetForegroundWindow(h)

    def toggle_hide():
        if st["hidden"]:
            for h in st["hidden"]:
                if user32.IsWindow(h):
                    user32.ShowWindow(h, SW_SHOW)
            st["hidden"] = []
            notify(f"{_PN}回來了", "")
        else:
            hs = pet_windows()            # 移動鍵看不到她就會自己藏起來
            c = find_chat()
            if c and user32.IsWindowVisible(c):
                hs.append(c)
            for h in hs:
                user32.ShowWindow(h, SW_HIDE)
            st["hidden"] = hs
            notify(f"{_PN}先躲起來了", "再按 %s 或點小魚選單就會回來。" % (st["hide_key"] or "選單"))
        update_tip()

    def set_mute(on):
        if not (ui_token and ui_port):
            notify("靜音沒成功", "要從 start_ui.bat 啟動。")
            return

        def work():
            try:
                req = urllib.request.Request("http://127.0.0.1:%s/api/mute" % ui_port,
                                             json.dumps({"on": on}).encode(),
                                             {"X-UI-Token": ui_token, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=5) as r:
                    ok = json.loads(r.read().decode("utf-8")).get("ok")
            except Exception as e:
                ok = False
                print("[小魚] 靜音沒送到聊天程式：%s" % e)
            if ok:
                st["muted"] = on
                update_tip()

        threading.Thread(target=work, daemon=True).start()

    def open_web(feature):
        if not (ui_token and ui_port):
            notify("沒打開", "要從 start_ui.bat 啟動。")
            return

        def work():
            try:
                req = urllib.request.Request("http://127.0.0.1:%s/api/desk/open" % ui_port,
                                             json.dumps({"open": feature}).encode(),
                                             {"X-UI-Token": ui_token, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    r.read()
            except Exception as e:
                print("[小魚] 全部功能沒打開：%s" % e)
                notify("沒打開", "聊天程式（start_ui.bat）有開著嗎？")

        threading.Thread(target=work, daemon=True).start()

    def kill_pid(pid, wait_ms=0):
        hp = kernel32.OpenProcess(0x0001 | 0x00100000, False, pid)     # TERMINATE | SYNCHRONIZE
        if not hp:
            return
        try:
            if wait_ms and kernel32.WaitForSingleObject(hp, wait_ms) == 0:
                return
            kernel32.TerminateProcess(hp, 0)
        finally:
            kernel32.CloseHandle(hp)

    def quit_all():
        st["quitting"] = True
        for h in st["hidden"]:
            if user32.IsWindow(h):
                user32.ShowWindow(h, SW_SHOW)
        c = find_chat()
        if c:
            remember_chat(c)
            user32.PostMessageW(c, WM_CLOSE, 0, 0)
        pid = stage_pid()
        if pid:
            for h in windows_of(lambda h: pid_of(h) == pid):
                user32.PostMessageW(h, WM_CLOSE, 0, 0)
            kill_pid(pid, 2500)                     # 給她 2.5 秒自己關，關不掉才強制
        for h in windows_of(lambda h: text_of(h) == "移動"):   # 移動鍵
            user32.PostMessageW(h, WM_CLOSE, 0, 0)
        tray(NIM_DELETE)
        con = kernel32.GetConsoleWindow()
        if con:                                     # 關掉黑視窗＝聊天程式、移動鍵、這隻小魚一起結束
            user32.PostMessageW(con, WM_CLOSE, 0, 0)
        time.sleep(1.2)
        try:                                        # 黑視窗沒關成（例如 Windows Terminal）：直接結束聊天程式
            kill_pid(os.getppid())
        except Exception:
            pass
        os._exit(0)

    # ---- 記住聊天視窗位置 ----
    def remember_chat(h):
        if user32.IsWindowVisible(h) and not user32.IsIconic(h):
            r = rect_of(h)
            if r[2] > 100 and r[3] > 100 and r != st["chat_rect"]:
                st["chat_rect"] = r
                save_pos("chat", r)

    def on_timer():
        if st["quitting"]:
            return
        h = find_chat()
        if not h:
            st["restored"] = False                  # 下次再出現（例如重開）也要放回原處
            return
        if not st["restored"]:
            st["restored"] = True
            saved = load_pos().get("chat")
            if isinstance(saved, list) and len(saved) == 4 and not user32.IsIconic(h):
                x, y, w, hh = clamp_rect(saved, virt())
                user32.SetWindowPos(h, None, x, y, w, hh, SWP_NOZORDER | SWP_NOACTIVATE)
                st["chat_rect"] = [x, y, w, hh]
            return
        remember_chat(h)

    # ---- 系統匣 ----
    hinst = kernel32.GetModuleHandleW(None)
    try:
        if not ICON_FILE.exists():
            ICON_FILE.write_bytes(fish_ico(32))
        hicon = user32.LoadImageW(None, str(ICON_FILE), 1, 0, 0, 0x10 | 0x40)   # IMAGE_ICON, LOADFROMFILE|DEFAULTSIZE
    except Exception:
        hicon = None
    if not hicon:
        hicon = user32.LoadIconW(None, ctypes.c_void_p(32512))   # IDI_APPLICATION

    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.uID = 1
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = hicon

    def tip_text():
        parts = [f"{_PN}"]
        if st["hidden"]:
            parts.append("（躲起來中）")
        if st["muted"]:
            parts.append("（靜音）")
        if st["chat_key"]:
            parts.append("\n%s 聊天" % st["chat_key"])
        return "".join(parts)[:127]

    def tray(op, info=None):
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.szTip = tip_text()
        if info:
            nid.uFlags |= NIF_INFO
            nid.szInfoTitle, nid.szInfo = info[0][:63], (info[1] or " ")[:255]
        return shell32.Shell_NotifyIconW(op, ctypes.byref(nid))

    def update_tip():
        tray(NIM_MODIFY)

    def notify(title, body):
        tray(NIM_MODIFY, (title, body))

    def show_menu(hwnd):
        m = user32.CreatePopupMenu()
        chat_lbl = "叫出／收起聊天視窗" + ("\t" + st["chat_key"] if st["chat_key"] else "")
        hide_lbl = (f"讓{_PN}回來" if st["hidden"] else f"隱藏{_PN}") + ("\t" + st["hide_key"] if st["hide_key"] else "")
        user32.AppendMenuW(m, MF_STRING, CMD_CHAT, chat_lbl)
        user32.AppendMenuW(m, MF_STRING, CMD_HIDE, hide_lbl)
        user32.AppendMenuW(m, MF_STRING | (MF_CHECKED if st["muted"] else 0) | (0 if ui_token else MF_GRAYED),
                           CMD_MUTE, "靜音")
        user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        web_ok = 0 if ui_token else MF_GRAYED
        user32.AppendMenuW(m, MF_STRING | web_ok, CMD_WEB, "全部功能（跟手機版一樣）")
        user32.AppendMenuW(m, MF_STRING | web_ok, CMD_GAMES, "玩小遊戲")
        user32.AppendMenuW(m, MF_STRING | web_ok, CMD_CAL, "行事曆")
        user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(m, MF_STRING, CMD_QUIT, f"全部關閉（{_PN}、聊天、移動鍵）")
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(m, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, None)
        user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(m)
        if cmd == CMD_CHAT:
            toggle_chat()
        elif cmd == CMD_HIDE:
            toggle_hide()
        elif cmd == CMD_MUTE:
            set_mute(not st["muted"])
        elif cmd in (CMD_WEB, CMD_GAMES, CMD_CAL):
            open_web({CMD_WEB: "menu", CMD_GAMES: "小遊戲", CMD_CAL: "cal"}[cmd])
        elif cmd == CMD_QUIT:
            threading.Thread(target=quit_all, daemon=True).start()

    taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

    def wndproc(hwnd, msg, wp, lp):
        try:
            if msg == WM_TRAY:
                ev = lp & 0xFFFF
                if ev == WM_LBUTTONDBLCLK:
                    toggle_chat()
                elif ev == WM_RBUTTONUP:
                    show_menu(hwnd)
                return 0
            if msg == WM_HOTKEY:
                if wp == HK_CHAT:
                    toggle_chat()
                elif wp == HK_HIDE:
                    toggle_hide()
                return 0
            if msg == WM_TIMER:
                on_timer()
                return 0
            if msg == taskbar_created and taskbar_created:   # 檔案總管重開：小魚重新放回去
                tray(NIM_ADD)
                return 0
            if msg == WM_DESTROY:
                tray(NIM_DELETE)
                user32.PostQuitMessage(0)
                return 0
        except Exception as e:
            print("[小魚] %s" % e)
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    proc = WNDPROC(wndproc)                         # 留著參考，不然會被回收
    wc = WNDCLASSW()
    wc.lpfnWndProc = proc
    wc.hInstance = hinst
    wc.lpszClassName = "DafeiyuTrayFish"
    user32.RegisterClassW(ctypes.byref(wc))
    hwnd = user32.CreateWindowExW(0, wc.lpszClassName, f"{_PN} 小魚", 0, 0, 0, 0, 0, None, None, hinst, None)
    if not hwnd:
        print("[小魚] 建立視窗失敗，系統匣小魚沒開。")
        return 1
    nid.hWnd = hwnd

    # ---- 快捷鍵 ----
    def register(hid, text, fallback=None):
        for cand in [text] + ([fallback] if fallback else []):
            try:
                hk = parse_hotkey(cand)
            except ValueError as e:
                print("[小魚] %s" % e)
                continue
            if hk is None:
                return ""
            if user32.RegisterHotKey(hwnd, hid, hk[0] | MOD_NOREPEAT, hk[1]):
                return hotkey_label(cand)
            print("[小魚] 快捷鍵 %s 被別的程式佔用了。" % hotkey_label(cand))
        return ""

    chat_cfg = cfg.get("HOTKEY_CHAT", "alt+space")
    st["chat_key"] = register(HK_CHAT, chat_cfg, "ctrl+alt+space" if chat_cfg.lower().replace(" ", "") == "alt+space" else None)
    st["hide_key"] = register(HK_HIDE, cfg.get("HOTKEY_HIDE", "ctrl+alt+h"))

    if not tray(NIM_ADD):
        print("[小魚] 放不進系統匣（可能被收進「^」隱藏區，或系統匣還沒準備好）。")
    user32.SetTimer(hwnd, 1, 2000, None)
    keys = "、".join(x for x in ("%s＝聊天視窗" % st["chat_key"] if st["chat_key"] else "",
                                f"%s＝隱藏／顯示{_PN}" % st["hide_key"] if st["hide_key"] else "") if x)
    print("系統匣小魚：右下角小魚右鍵有選單（隱藏、靜音、全部關閉）。快捷鍵：%s" % (keys or "沒有"))

    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
