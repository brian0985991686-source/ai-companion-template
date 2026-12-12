# -*- coding: utf-8 -*-
"""
陪看：讀螢幕上的字幕，讓角色知道你們正在看什麼   watch_along.py

點子和斷句規則派生自「鱼搭子」dsh-fish-buddy 的陪看（https://github.com/Yuuyuko-uu/dsh-fish-buddy，
原作者 Yuuyuko-uu，「Yuuyuko-uu 插件许可 1.2」，全文見 LICENSE-fish-memory.txt）。
改了哪些：程式重寫成 Python 單檔；OCR 改用 pip 套件 rapidocr_onnxruntime（同樣是 PP-OCR 模型，
第一次會自己帶模型，不用另外下載）；框字幕改用 tkinter；不含原版的角色圖、字型、彈幕、遊戲模式。

  * 先「框字幕」：拖一個框蓋住影片字幕那一行，之後只讀框裡的字，不會讀整個螢幕。
  * 全部在你電腦上辨識，畫面不上傳。字幕文字只在她回話時當背景給 LLM 看（最近 90 秒、最多 40 句）。
  * 斷句三條規則（照原版）：同一段字連續 3 幀才算出現；很像（≥0.6）就當同一句、留比較完整的版本；
    字幕消失或換成另一句才定稿，一句只記一次。
  * 她會每隔幾分鐘擲一次骰子，中了就自己對劇情說一句（只有中了才呼叫 LLM）。

聊天視窗指令：
    /陪看                 開始／停止（也可以按上方 📺）
    /陪看 框字幕           重新框字幕的位置
settings.txt：
    WATCH_TALK_MINUTES=3  幾分鐘擲一次骰子（0＝她不主動講，只在你跟她說話時參考字幕）
    WATCH_TALK_CHANCE=0.4 每次擲中的機率
    WATCH_INTERVAL=0.5    幾秒讀一次字幕
需要先雙擊「安裝陪看.bat」（pip install rapidocr_onnxruntime）。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGION_FILE = HERE / "watch_region.json"

STABLE_FRAMES = 3
EMPTY_FRAMES = 2
SIMILAR = 0.6
KEEP_SEC = 90
KEEP_LINES = 40


def lcs_ratio(a, b):
    """最長公共子序列 ÷ 長的那句。"""
    if not a or not b:
        return 0.0
    if len(a) > 120 or len(b) > 120:
        a, b = a[:120], b[:120]
    prev = [0] * (len(b) + 1)
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b):
            cur.append(prev[j] + 1 if ca == cb else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1] / max(len(a), len(b))


def _f(v, d, lo, hi):
    try:
        v = float(v)
    except Exception:
        return d
    return max(lo, min(hi, v))


class LineSplitter:
    """把一幀一幀的 OCR 結果變成「一句一句定稿的字幕」。純邏輯，方便測試。"""

    def __init__(self):
        self.cand = ""
        self.cand_n = 0
        self.current = ""
        self.empty_n = 0

    def feed(self, text):
        """餵一幀的文字，回傳這一幀定稿的句子（沒有就回 None）。"""
        text = (text or "").strip()
        done = None
        if not text:
            self.empty_n += 1
            self.cand, self.cand_n = "", 0
            if self.current and self.empty_n >= EMPTY_FRAMES:
                done, self.current = self.current, ""
            return done
        self.empty_n = 0
        if self.current and lcs_ratio(text, self.current) >= SIMILAR:
            if len(text) > len(self.current):
                self.current = text                     # 字幕淡入時前幾幀不完整，留完整的
            self.cand, self.cand_n = "", 0
            return None
        if self.cand and lcs_ratio(text, self.cand) >= SIMILAR:
            self.cand_n += 1
            if len(text) > len(self.cand):
                self.cand = text
        else:
            self.cand, self.cand_n = text, 1
        if self.cand_n >= STABLE_FRAMES:
            done = self.current or None                 # 換成另一句 → 上一句定稿
            self.current, self.cand, self.cand_n = self.cand, "", 0
        return done

    def flush(self):
        done, self.current = self.current, ""
        return done or None


def load_region():
    try:
        r = json.loads(REGION_FILE.read_text("utf-8"))
        if all(isinstance(r.get(k), int) for k in ("x", "y", "w", "h")) and r["w"] > 10 and r["h"] > 5:
            return r
    except Exception:
        pass
    return None


def _dpi_aware():
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def pick_region():
    """蓋一層半透明遮罩，拖一個框；放開就存檔。Esc 取消。（獨立行程執行）"""
    _dpi_aware()
    import tkinter as tk
    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.35)
    root.configure(bg="black", cursor="crosshair")
    cv = tk.Canvas(root, bg="black", highlightthickness=0)
    cv.pack(fill="both", expand=True)
    cv.create_text(root.winfo_screenwidth() // 2, 60, fill="white", font=("Microsoft JhengHei", 22),
                   text="拖一個框蓋住字幕那一行（放開就好，Esc 取消）")
    st = {"x": 0, "y": 0, "rect": None}

    def down(e):
        st["x"], st["y"] = e.x_root, e.y_root
        st["rect"] = cv.create_rectangle(e.x, e.y, e.x, e.y, outline="#7fd6ff", width=3)

    def move(e):
        if st["rect"]:
            cv.coords(st["rect"], st["x"] - root.winfo_rootx(), st["y"] - root.winfo_rooty(), e.x, e.y)

    def up(e):
        x1, y1, x2, y2 = st["x"], st["y"], e.x_root, e.y_root
        x, y, w, h = min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)
        if w > 20 and h > 8:
            REGION_FILE.write_text(json.dumps({"x": x, "y": y, "w": w, "h": h}), "utf-8")
            print("框好了：%d,%d %dx%d" % (x, y, w, h))
        root.destroy()

    cv.bind("<ButtonPress-1>", down)
    cv.bind("<B1-Motion>", move)
    cv.bind("<ButtonRelease-1>", up)
    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()


class Watch:
    def __init__(self, cfg, on_talk=None):
        cfg = cfg or {}
        self.interval = _f(cfg.get("WATCH_INTERVAL"), 0.5, 0.2, 3)
        self.talk_min = _f(cfg.get("WATCH_TALK_MINUTES"), 3, 0, 60)
        self.talk_chance = _f(cfg.get("WATCH_TALK_CHANCE"), 0.4, 0, 1)
        self.on_talk = on_talk
        self.on = False
        self.lines = []                 # [(時間, 文字)]
        self.lock = threading.Lock()
        self.split = LineSplitter()
        self.engine = None
        self.err = ""
        self.last_talk = 0.0
        self.talked_upto = 0.0
        self.thread = None

    # ---------- 開關 ----------
    def ocr_ready(self):
        try:
            import rapidocr_onnxruntime  # noqa: F401
            from PIL import ImageGrab  # noqa: F401
            return True
        except Exception:
            return False

    def start(self):
        if self.on:
            return "已經在陪看了。"
        if not self.ocr_ready():
            return "還沒裝讀字幕的工具：請先雙擊「安裝陪看.bat」（只要裝一次），再重開 start_ui.bat。"
        if not load_region():
            self.pick()
            return "先框字幕：畫面會變暗，拖一個框蓋住影片字幕那一行。框好之後再按一次 📺。"
        self.on = True
        self.split = LineSplitter()
        self.last_talk = time.time()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return None

    def stop(self):
        self.on = False
        with self.lock:
            done = self.split.flush()
            if done:
                self.lines.append((time.time(), done))

    def pick(self):
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--pick"])

    # ---------- 讀字幕 ----------
    def _ocr(self, img):
        if self.engine is None:
            from rapidocr_onnxruntime import RapidOCR
            self.engine = RapidOCR()
        import numpy as np
        res, _ = self.engine(np.array(img.convert("RGB")))
        if not res:
            return ""
        res = sorted(res, key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))   # 由上而下、由左而右
        return " ".join(str(r[1]).strip() for r in res if float(r[2]) >= 0.6 and str(r[1]).strip())

    def _loop(self):
        _dpi_aware()
        from PIL import ImageGrab
        last_sig = None
        last_text = ""
        while self.on:
            t0 = time.time()
            r = load_region()
            try:
                img = ImageGrab.grab(bbox=(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]), all_screens=True)
                small = img.convert("L").resize((48, 8))
                sig = bytes(v // 16 for v in small.tobytes())
                text = last_text if sig == last_sig else self._ocr(img)   # 畫面沒變就不重讀
                last_sig, last_text = sig, text
                with self.lock:
                    done = self.split.feed(text)
                    if done:
                        self.lines.append((time.time(), done))
                        cut = time.time() - KEEP_SEC
                        self.lines = [x for x in self.lines if x[0] >= cut][-KEEP_LINES:]
                self.err = ""
            except Exception as e:
                if not self.err:
                    print("[陪看] 讀字幕失敗：%s" % str(e)[:160])
                self.err = str(e)[:160]
            self._maybe_talk()
            time.sleep(max(0.05, self.interval - (time.time() - t0)))

    def recent(self, sec=KEEP_SEC):
        cut = time.time() - sec
        with self.lock:
            out = [t for ts, t in self.lines if ts >= cut]
            if self.split.current:
                out.append(self.split.current)
        return out[-KEEP_LINES:]

    def _maybe_talk(self):
        if not self.on_talk or self.talk_min <= 0:
            return
        now = time.time()
        if now - self.last_talk < self.talk_min * 60:
            return
        self.last_talk = now
        with self.lock:
            fresh = [t for ts, t in self.lines if ts > self.talked_upto]
        if len(fresh) < 2 or random.random() >= self.talk_chance:
            return                                      # 沒新字幕或沒擲中：不花 token
        self.talked_upto = now
        try:
            self.on_talk(self.recent())
        except Exception as e:
            print("[陪看] 她想說話但沒說成：%s" % str(e)[:160])

    # ---------- 給 LLM 的那一段 ----------
    def prompt_text(self):
        if not self.on:
            return ""
        lines = self.recent()
        if not lines:
            return f"【陪看】你正在陪{_PU}看影片，目前還沒讀到字幕。"
        return (f"【你正在陪{_PU}看的影片，最近 90 秒的字幕】\n" + "\n".join(lines[-20:]) +
                "\n你們坐在一起看。想吐槽或有感想可以自然地帶到，不用每句都回，也不要把字幕整段念出來。")

    def status(self):
        r = load_region()
        return {"on": self.on, "region": r, "lines": self.recent()[-5:], "error": self.err,
                "ready": self.ocr_ready()}

    @staticmethod
    def parse(text):
        t = (text or "").strip()
        if t in ("/陪看", "陪看", "/陪看 開始", "/陪看 停", "/陪看 停止", "/陪看 關"):
            return "toggle" if t in ("/陪看", "陪看") else ("start" if t.endswith("開始") else "stop")
        if t.startswith("/陪看") and ("框" in t):
            return "pick"
        return None


if __name__ == "__main__":
    if "--pick" in sys.argv:
        pick_region()
