# -*- coding: utf-8 -*-
"""
桌寵的「小移動鍵」：貼在她腳下的一個小把手，按住拖曳就能搬動整隻她。只支援 Windows。

  * 把手是獨立的小視窗，永遠在最上層；她開了「穿透」（Ctrl+Alt+L）也照樣能拖
  * 拖曳：按住把手移動　　雙擊：回到螢幕右下角　　右鍵：關掉把手（不影響她）
  * 旁邊的小 📷：按一下，她會看一眼你現在的螢幕（只有按的時候才截，截圖只送給你的 Gemini，不存檔）
  * Demo.exe 沒開或重開時，把手會自動隱藏／跟上去
  * 她的位置記在 window_pos.json，Demo.exe 重開後會被搬回上次的地方
  * 📎 把檔案（圖片、文字檔、Word、PDF）拖到她身上或這個把手上，她會看完跟你說（settings.txt 的 DROP=0 可關閉）

用法：python pet_handle.py        （stage_ui.py 啟動時會自動帶起來；HANDLE=0 可關閉）
"""
import ctypes
import json
import os
import sys
from pathlib import Path

MOVE_W, CAM_W, HANDLE_H = 74, 30, 24
HANDLE_W = MOVE_W + CAM_W
MARGIN_BOTTOM = 36          # 把手離她視窗底邊的距離（像素）
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010


# ---------------------------------------------------------------------------
# 純計算（可在任何系統測試）
# ---------------------------------------------------------------------------
def handle_pos(pet_rect, screen):
    """把手的左上角：她視窗底邊中央偏上；若那裡已超出螢幕就拉回畫面內。"""
    x, y, w, h = pet_rect
    sw, sh = screen
    hx = x + (w - HANDLE_W) // 2
    hy = y + h - MARGIN_BOTTOM - HANDLE_H
    hx = max(0, min(hx, sw - HANDLE_W))
    hy = max(0, min(hy, sh - HANDLE_H))
    return hx, hy


def clamp_pet(new_x, new_y, pet_size, screen):
    """搬動時別讓把手跑出螢幕（把手永遠要抓得到）。她的視窗本身可以有一部分在螢幕外。"""
    w, h = pet_size
    sw, sh = screen
    min_x = -(w - HANDLE_W) // 2 - 0
    max_x = sw - (w + HANDLE_W) // 2
    min_y = HANDLE_H + MARGIN_BOTTOM - h
    max_y = sh - h + MARGIN_BOTTOM
    return max(min_x, min(new_x, max_x)), max(min_y, min(new_y, max_y))


POS_FILE = Path(__file__).resolve().with_name("window_pos.json")


def load_pet_pos(path=POS_FILE):
    try:
        v = json.loads(Path(path).read_text(encoding="utf-8")).get("pet")
        if isinstance(v, list) and len(v) == 2:
            return int(v[0]), int(v[1])
    except Exception:
        pass
    return None


def save_pet_pos(x, y, path=POS_FILE):
    """只改 "pet" 這一格（系統匣小魚會在同一個檔記聊天視窗的位置）。"""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    d["pet"] = [int(x), int(y)]
    tmp = Path(str(path) + ".h.tmp")
    try:
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except Exception:
        pass


def corner_br(pet_size, screen):
    w, h = pet_size
    return screen[0] - w, screen[1] - h


# ---------------------------------------------------------------------------
# Windows 部分
# ---------------------------------------------------------------------------
def main():
    if os.name != "nt":
        print("小移動鍵只能在 Windows 上用。")
        return 1
    import queue
    import threading
    import tkinter as tk
    import urllib.request
    from ctypes import wintypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)     # 座標用實際像素，高 DPI 螢幕才不會偏
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]

    def screen_size():
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def pid_from_endpoint():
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

    def pet_window():
        """回傳 (hwnd, x, y, w, h)；找不到回傳 None。取該程式最大的可見視窗。"""
        pid = pid_from_endpoint()
        if not pid:
            return None
        found = []
        cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _):
            p = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                w, h = r.right - r.left, r.bottom - r.top
                if w > 100 and h > 100:
                    found.append((hwnd, r.left, r.top, w, h))
            return True

        user32.EnumWindows(cb_type(cb), 0)
        return max(found, key=lambda t: t[3] * t[4]) if found else None

    def move_pet(hwnd, x, y):
        return bool(user32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE))

    root = tk.Tk()
    root.title("移動")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.6)
    root.configure(bg="#17375f")
    label = tk.Label(root, text="⠿ 移動", fg="#eaf3ff", bg="#17375f", font=("Microsoft JhengHei", 9),
                     cursor="fleur", width=0)
    label.place(x=0, y=0, width=MOVE_W, height=HANDLE_H)
    cam = tk.Label(root, text="📷", fg="#eaf3ff", bg="#245a8c", font=("Segoe UI Emoji", 9), cursor="hand2")
    cam.place(x=MOVE_W, y=0, width=CAM_W, height=HANDLE_H)
    root.geometry("%dx%d+0+0" % (HANDLE_W, HANDLE_H))
    root.withdraw()

    state = {"pet": None, "drag": None, "visible": False, "looking": False,
             "restored_pid": None, "seen": 0}
    results = queue.Queue()
    ui_token = os.environ.get("DAFEIYU_UI_TOKEN", "")
    ui_port = os.environ.get("DAFEIYU_UI_PORT", "")

    def place(pet):
        hx, hy = handle_pos(pet[1:], screen_size())
        root.geometry("%dx%d+%d+%d" % (HANDLE_W, HANDLE_H, hx, hy))

    def tick():
        while not results.empty():
            icon, msg = results.get()
            state["looking"] = False
            cam.config(text=icon)
            if msg:
                print("[截圖] " + msg)
            root.after(1800, lambda: cam.config(text="📷") if not state["looking"] else None)
        if state["drag"] is None:                       # 拖曳中不重抓，避免跟手時抖動
            pet = pet_window()
            state["pet"] = pet
            if pet is None:
                if state["visible"]:
                    root.withdraw()
                    state["visible"] = False
            else:
                pet = restore_once(pet)
                state["pet"] = pet
                place(pet)
                if not state["visible"]:
                    root.deiconify()
                    root.attributes("-topmost", True)
                    state["visible"] = True
                else:
                    root.lift()
        root.after(600, tick)

    def restore_once(pet):
        """Demo.exe 剛出現時，把她搬回上次的位置（每次 Demo.exe 啟動只做一次）。"""
        pid = pid_from_endpoint()
        if pid == state["restored_pid"]:
            return pet
        state["seen"] += 1
        if state["seen"] < 3:                   # 等她自己先站好（約 1 秒），免得被她蓋回去
            return pet
        state["restored_pid"], state["seen"] = pid, 0
        saved = load_pet_pos()
        if saved is None:
            return pet
        nx, ny = clamp_pet(saved[0], saved[1], (pet[3], pet[4]), screen_size())
        if (nx, ny) != (pet[1], pet[2]) and move_pet(pet[0], nx, ny):
            return (pet[0], nx, ny, pet[3], pet[4])
        return pet

    def press(e):
        pet = state["pet"] or pet_window()
        if pet is None:
            return
        state["pet"] = pet
        state["drag"] = (e.x_root, e.y_root, pet[1], pet[2])
        root.attributes("-alpha", 0.9)

    def motion(e):
        d = state["drag"]
        pet = state["pet"]
        if d is None or pet is None:
            return
        sx, sy, px, py = d
        nx, ny = clamp_pet(px + e.x_root - sx, py + e.y_root - sy, (pet[3], pet[4]), screen_size())
        if move_pet(pet[0], nx, ny):
            state["pet"] = (pet[0], nx, ny, pet[3], pet[4])
            place(state["pet"])

    def release(_e):
        if state["drag"] is not None and state["pet"] is not None:
            save_pet_pos(state["pet"][1], state["pet"][2])
        state["drag"] = None
        root.attributes("-alpha", 0.6)

    def to_corner(_e=None):
        pet = pet_window()
        if pet is None:
            return
        nx, ny = corner_br((pet[3], pet[4]), screen_size())
        if move_pet(pet[0], nx, ny):
            save_pet_pos(nx, ny)

    def look(_e=None):
        if state["looking"]:
            return "break"
        if not ui_token or not ui_port:
            cam.config(text="✗")
            print("[截圖] 要從 start_ui.bat 啟動（它會把連線資訊傳給小截圖鍵）。")
            return "break"
        state["looking"] = True
        cam.config(text="…")

        def work():
            try:
                req = urllib.request.Request("http://127.0.0.1:%s/api/look" % ui_port, b"{}",
                                             {"X-UI-Token": ui_token, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    j = json.loads(r.read().decode("utf-8"))
                results.put(("✓", "") if j.get("ok") else ("✗", j.get("error", "失敗")))
            except Exception as e:
                results.put(("✗", "連不上聊天程式：%s" % e))

        threading.Thread(target=work, daemon=True).start()
        return "break"

    # 綁在最上層視窗上，子元件的事件會冒泡上來（不要兩個都綁，會觸發兩次）
    root.bind("<ButtonPress-1>", press)
    root.bind("<B1-Motion>", motion)
    root.bind("<ButtonRelease-1>", release)
    root.bind("<Double-Button-1>", to_corner)
    root.bind("<Button-3>", lambda e: root.destroy())
    cam.bind("<ButtonPress-1>", look)           # 回傳 break：按相機不會變成拖曳
    cam.bind("<B1-Motion>", lambda e: "break")
    cam.bind("<ButtonRelease-1>", lambda e: "break")
    cam.bind("<Double-Button-1>", lambda e: "break")

    # ---------- 📎 拖檔案到她身上 ----------
    drop_on = read_drop_setting()
    if drop_on and ui_token and ui_port:
        try:
            setup_drop(root, state, pet_window, ui_port, ui_token)
        except Exception as e:
            print("[拖檔案] 沒辦法接檔案（%s），還是可以拖到聊天視窗" % e)

    print("小移動鍵已啟動：按住拖曳＝搬動她，雙擊＝回右下角，右鍵＝關掉把手。")
    tick()
    root.mainloop()
    return 0


def read_drop_setting():
    try:
        for line in POS_FILE.with_name("settings.txt").read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("DROP=") or line.startswith("DROP ="):
                return line.split("=", 1)[1].strip().lower() not in ("0", "false", "off", "no")
    except Exception:
        pass
    return True


def send_file(path, ui_port, ui_token):
    """把檔案丟給 stage_ui.py（它看完會在聊天視窗和她頭上回你）。"""
    import threading
    import urllib.parse
    import urllib.request

    def work():
        try:
            p = Path(path)
            if p.is_dir():
                data, name = b"", p.name + "（資料夾）"
            else:
                if p.stat().st_size > 15 * 1024 * 1024:
                    print("[拖檔案] %s 太大了（最多 15 MB）" % p.name)
                    return
                data, name = p.read_bytes(), p.name
            if not data:
                data = b" "
            req = urllib.request.Request("http://127.0.0.1:%s/api/desk/drop" % ui_port, data,
                                         {"X-UI-Token": ui_token, "Content-Type": "application/octet-stream",
                                          "X-Filename": urllib.parse.quote(name)})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=30) as r:
                j = json.loads(r.read().decode("utf-8"))
            if j.get("error"):
                print("[拖檔案] " + j["error"])
        except Exception as e:
            print("[拖檔案] 傳不過去：%s" % e)
    threading.Thread(target=work, daemon=True).start()


def setup_drop(root, state, pet_window, ui_port, ui_token):
    """讓把手和「她身上」都能接 Windows 檔案總管拖過來的檔案。
    她是別的程式（Demo.exe）的視窗，沒辦法直接接；所以拖檔案經過她身上時，
    在她上面鋪一層幾乎透明的接收板，放開就收下，然後馬上收起來（不會擋到摸她）。"""
    import tkinter as tk
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    sh = ctypes.WinDLL("shell32")
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    sh.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    sh.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    sh.DragQueryFileW.restype = wintypes.UINT
    sh.DragFinish.argtypes = [ctypes.c_void_p]
    setlp = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
    setlp.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    setlp.restype = ctypes.c_void_p
    u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.CallWindowProcW.restype = LRESULT
    u.GetAsyncKeyState.argtypes = [ctypes.c_int]
    u.GetAsyncKeyState.restype = ctypes.c_short
    keep = []                                   # 回呼函式要一直留著，不然會被回收

    def hook(hwnd):
        old = [None]

        def proc(h, msg, wp, lp):
            if msg == 0x0233:                   # WM_DROPFILES
                try:
                    n = sh.DragQueryFileW(ctypes.c_void_p(wp), 0xFFFFFFFF, None, 0)
                    for i in range(min(n, 3)):
                        buf = ctypes.create_unicode_buffer(1024)
                        sh.DragQueryFileW(ctypes.c_void_p(wp), i, buf, 1024)
                        print("[拖檔案] " + os.path.basename(buf.value))
                        send_file(buf.value, ui_port, ui_token)
                finally:
                    sh.DragFinish(ctypes.c_void_p(wp))
                return 0
            return u.CallWindowProcW(old[0], h, msg, wp, lp)
        cb = WNDPROC(proc)
        keep.append(cb)
        sh.DragAcceptFiles(hwnd, True)
        old[0] = setlp(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))

    def hook_widget(w):
        w.update_idletasks()
        ids = {w.winfo_id()}
        try:
            ids.add(int(w.wm_frame(), 16))
        except Exception:
            pass
        for hid in ids:
            if hid:
                hook(hid)

    hook_widget(root)
    for child in root.winfo_children():
        try:
            hook(child.winfo_id())
        except Exception:
            pass

    pad = tk.Toplevel(root)
    pad.overrideredirect(True)
    pad.attributes("-topmost", True)
    pad.attributes("-alpha", 0.02)
    pad.configure(bg="#17375f")
    pad.geometry("10x10+0+0")
    pad.withdraw()
    hook_widget(pad)
    st = {"down": False, "from_outside": False, "shown": False, "hide_at": 0}

    def inside(pt, rect):
        x, y, w, h = rect
        return x <= pt[0] < x + w and y <= pt[1] < y + h

    def poll():
        try:
            pet = state.get("pet")
            down = bool(u.GetAsyncKeyState(0x01) & 0x8000)
            pt = root.winfo_pointerxy()
            if down and not st["down"]:          # 剛按下：從她身上或把手開始的是摸她／搬她，不是拖檔案
                hx, hy = root.winfo_rootx(), root.winfo_rooty()
                on_handle = hx <= pt[0] < hx + root.winfo_width() and hy <= pt[1] < hy + root.winfo_height()
                st["from_outside"] = not on_handle and not (pet and inside(pt, pet[1:]))
            st["down"] = down
            if down and st["from_outside"] and pet and inside(pt, pet[1:]) and state.get("drag") is None:
                if not st["shown"]:
                    x, y, w, h = pet[1:]
                    pad.geometry("%dx%d+%d+%d" % (w, h, x, y))
                    pad.deiconify()
                    pad.attributes("-topmost", True)
                    pad.lift()
                    st["shown"] = True
                st["hide_at"] = 0
            elif st["shown"]:
                if not st["hide_at"]:
                    st["hide_at"] = 5               # 放開後再等一下，讓檔案先送到
                st["hide_at"] -= 1
                if st["hide_at"] <= 0:
                    pad.withdraw()
                    st["shown"] = False
        except Exception:
            pass
        root.after(80, poll)

    poll()
    print("📎 拖檔案給她：把檔案拖到她身上或移動鍵上（settings.txt 設 DROP=0 可關閉）")


if __name__ == "__main__":
    sys.exit(main())
