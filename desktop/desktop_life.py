# -*- coding: utf-8 -*-
"""
她的「住在桌面」功能包   desktop_life.py        （stage_ui.py 會自動載入；只用 Python 內建功能）

每一個功能都可以在 settings.txt 單獨關掉（填 0），沒寫就是開著：

  FOCUS=1          專注陪伴：開讀書／寫程式的程式時她安靜下來、戴眼鏡；打電動／看影片太久、
                   書開著人卻不見（多半在滑手機）她會念你
  SIT_REMIND=1     久坐提醒：連續用電腦 60 分鐘，她伸懶腰叫你起來動一動
  DROP=1           拖檔案給她：把圖片、文字檔、Word、PDF 拖到她身上（或聊天視窗），她幫你看、摘要、吐槽
  CLIPBOARD=1      剪貼簿小幫手：複製一段英文，她問要不要翻譯；10 秒內再按一次 Ctrl+C 就翻
  WALK=1           在螢幕下緣走來走去，偶爾跳到視窗上緣站著；你拖動那個視窗她會掉下來；
                   也會原地蹦蹦跳跳、往上游到半空中漂一會兒再慢慢沉下來（她是鯨魚）
  TIME_LOOK=1      依時間換裝、換表情：晚上換長裙，深夜睡眼惺忪
  GREET=1          開機打招呼、關機／睡眠前說晚安、鎖螢幕跟你說掰掰
  SYNC=1           跟網頁版同步：提醒、行事曆、待辦、記帳、好感度、她主動傳的訊息會在桌面跳出來；
                   也會跟雲端說「你在電腦前／鎖螢幕／關機」和每段專注多久（手機的睡眠紀錄、每週報告用）
  PTT=1            按住快捷鍵（預設 F8）講話，放開就送出，不用打字

其他可調的（都可以不寫）：
  OWNER_NAME=                   她怎麼叫你（沒填就用 persona/character.json 的 user_name）
  DESK_LLM=1                    念你、打招呼時讓 AI 想台詞（0＝只用固定台詞，省額度）
  FOCUS_PLAY_MINUTES=45         打電動／看影片幾分鐘開始念
  FOCUS_IDLE_MINUTES=15         書開著、人不動幾分鐘算在滑手機
  FOCUS_STUDY_APPS=             另外要算「讀書／寫程式」的程式（exe 名稱，逗號分隔）
  FOCUS_STUDY_TITLES=           視窗標題含這些字也算讀書（例如 Overleaf,LeetCode）
  FOCUS_PLAY_APPS=              另外要算「打電動」的程式
  FOCUS_PLAY_TITLES=            視窗標題含這些字算在玩（預設已有 YouTube、Netflix、巴哈…）
  SIT_MINUTES=60                連續用多久提醒
  SIT_BREAK_MINUTES=5           離開電腦多久算休息過
  WALK_EVERY=60                 大約幾秒動一次（30～600）
  WALK_PERCH=1                  0＝不跳到視窗上，只在下面走
  WALK_HOP=1                    0＝不要蹦蹦跳跳
  WALK_SWIM=1                   0＝不要往上游
  WALK_FOOT=                    她的腳離她視窗底邊幾個像素（她浮在半空或陷下去時調這個；預設＝視窗高度的 4%）
  WEB_TOKEN=                    （舊版才要）現在雲端認得 REMOTE_TOKEN，這行留空就好；填了也照樣能用
  SYNC_SECONDS=60               多久跟網頁版對一次
  PTT_KEY=f8                    按住講話的鍵：f1～f12、rctrl、ralt、capslock，或 ctrl+alt+v 這種組合

聊天視窗打的指令：
  /今天            今天的總覽（日程、提醒、待辦、記帳、好感度）
  /走走、/別走      讓她走動／站好
  /游、/跳          叫她現在往上游一圈／蹦蹦跳跳
  /翻譯 一段文字    翻譯
  /功能            打開「全部功能」視窗：跟手機版一模一樣的 ☰ 選單（Edge 小視窗，不用再輸入網頁密碼）
  /玩遊戲          直接打開遊戲間；/相簿 /記帳 /待辦 /打卡 /睡眠 /週報 /讀書 /禮物 /聽歌 /運勢 /日記
                   /天氣 /紀念日 /新聞 /她的一天 /講電話 /聲線 /主題 /備份 /用量 /行事曆 也一樣
                   （聊天視窗右上角 ☰、系統匣小魚右鍵選單也可以點）
"""
import base64
import hmac
import json
import secrets
import os
import random
import re
import struct
import subprocess
import threading
import time
import urllib.parse
import zipfile
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import stage_chat as sc
from persona import NAME as _PN, USER as _PU

TW = timezone(timedelta(hours=8))
HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "desk_state.json"
MAX_DROP = 15 * 1024 * 1024


# ============================================================================
# 小工具（純計算，任何系統都能測）
# ============================================================================
def is_on(cfg, key, default="1"):
    v = str(cfg.get(key, "") or "").strip().lower()
    if not v:
        v = default
    return v not in ("0", "false", "off", "no")


def num(cfg, key, default, lo, hi):
    try:
        v = float(str(cfg.get(key, "") or "").strip())
    except ValueError:
        v = default
    return max(lo, min(hi, v))


def csv_list(cfg, key, default=""):
    raw = str(cfg.get(key, "") or "")
    items = [x.strip().lower() for x in (default + "," + raw).split(",")]
    return [x for x in items if x]


STUDY_APPS = ("code.exe,devenv.exe,pycharm64.exe,idea64.exe,clion64.exe,webstorm64.exe,rider64.exe,"
              "goland64.exe,datagrip64.exe,android studio.exe,studio64.exe,sublime_text.exe,notepad++.exe,"
              "cursor.exe,zed.exe,windsurf.exe,winword.exe,excel.exe,powerpnt.exe,onenote.exe,onenoteim.exe,"
              "notion.exe,obsidian.exe,acrord32.exe,acrobat.exe,sumatrapdf.exe,foxitpdfreader.exe,matlab.exe,"
              "rstudio.exe,anki.exe,xournalpp.exe,typora.exe,texstudio.exe,eclipse.exe,spyder.exe,jupyter-lab.exe")
CODE_APPS = ("code.exe,devenv.exe,pycharm64.exe,idea64.exe,clion64.exe,webstorm64.exe,rider64.exe,goland64.exe,"
             "studio64.exe,sublime_text.exe,notepad++.exe,cursor.exe,zed.exe,windsurf.exe,eclipse.exe,spyder.exe,"
             "windowsterminal.exe,cmd.exe,powershell.exe,pwsh.exe,wt.exe,conhost.exe,mintty.exe")
STUDY_TITLES = "overleaf,leetcode,colab,jupyter,google 文件,google docs,google 簡報,google slides,均一,quizlet,coursera,hackmd,notion"
PLAY_APPS = ("leagueclient.exe,league of legends.exe,valorant-win64-shipping.exe,valorant.exe,genshinimpact.exe,"
             "yuanshen.exe,starrail.exe,zenlesszonezero.exe,robloxplayerbeta.exe,minecraft.exe,minecraft.windows.exe,"
             "cs2.exe,csgo.exe,dota2.exe,overwatch.exe,fortniteclient-win64-shipping.exe,apex_legends.exe,r5apex.exe,"
             "pubg.exe,tslgame.exe,eldenring.exe,hollow_knight.exe,terraria.exe,stardew valley.exe,osu!.exe,"
             "maplestory.exe,blue archive.exe,bluearchive.exe,umamusume.exe,wutheringwaves.exe,client-win64-shipping.exe")
PLAY_TITLES = ("youtube,bilibili,嗶哩嗶哩,哔哩哔哩,netflix,twitch,動畫瘋,disney+,抖音,tiktok,instagram,facebook,threads,"
               "dcard,ptt,巴哈姆特,小說,漫畫,webtoon,爱奇艺,愛奇藝,friday影音,line tv,kktv,crunchyroll")
BROWSERS = "msedge.exe,chrome.exe,firefox.exe,brave.exe,opera.exe,vivaldi.exe,arc.exe"


def classify(exe, title, fullscreen, lists):
    """'study'／'play'／'other'"""
    exe = (exe or "").lower()
    t = (title or "").lower()
    if exe in lists["play_apps"] or any(k in t for k in lists["play_titles"]):
        return "play"
    if exe in lists["study_apps"] or any(k in t for k in lists["study_titles"]):
        return "study"
    if fullscreen and exe not in lists["browsers"] and exe not in ("explorer.exe", "") and not exe.startswith("python"):
        return "play"                      # 不認識的程式全螢幕：多半是遊戲
    return "other"


CJK_RE = re.compile(r"[㐀-鿿぀-ヿ가-힯]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]+")
CODE_RE = re.compile(r"(^|\n)\s*(def |class |import |from |#include|function |const |let |var |public |private |return\b|if\s*\(|for\s*\(|<\w+[^>]*>)")


def looks_english(text):
    """一段像「句子」的英文才問要不要翻：不是網址、不是程式碼、不是一兩個字。"""
    t = (text or "").strip()
    if not (25 <= len(t) <= 4000):
        return False
    if re.fullmatch(r"\S+", t) and ("/" in t or "." in t):        # 網址、路徑、檔名
        return False
    if len(CJK_RE.findall(t)) > len(t) * 0.05:
        return False
    words = WORD_RE.findall(t)
    if len(words) < 5:
        return False
    letters = sum(len(w) for w in words)
    body = len(re.sub(r"\s", "", t)) or 1
    if letters / body < 0.7:
        return False
    sym = sum(t.count(c) for c in "{}();=<>[]_\\$|`")
    if sym / body > 0.05 or CODE_RE.search(t):
        return False
    return True


def wav_bytes(pcm, rate=16000):
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


def pcm_level(pcm):
    """回傳 (有聲音的 0.1 秒段數, 最大音量 0～1)"""
    n = len(pcm) // 2
    if n == 0:
        return 0, 0.0
    vals = struct.unpack("<%dh" % n, pcm[:n * 2])
    loud, peak, step = 0, 0, 1600
    for i in range(0, n, step):
        seg = vals[i:i + step]
        if not seg:
            continue
        rms = (sum(v * v for v in seg[::4]) / max(1, len(seg[::4]))) ** 0.5
        if rms > 500:
            loud += 1
        peak = max(peak, max(abs(v) for v in seg))
    return loud, peak / 32768.0


def boost(pcm, peak):
    if peak <= 0 or peak > 0.45:
        return pcm
    g = min(6.0, 0.8 / peak)
    n = len(pcm) // 2
    vals = struct.unpack("<%dh" % n, pcm[:n * 2])
    return struct.pack("<%dh" % n, *[max(-32768, min(32767, int(v * g))) for v in vals])


def phase_of(hour):
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 18:
        return "day"
    if 18 <= hour < 23:
        return "evening"
    return "night"


def parse_key(text):
    """'f8'、'rctrl'、'ctrl+alt+v' → 要同時按住的 virtual-key 清單；看不懂回 None"""
    names = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
             "lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4, "ralt": 0xA5, "lshift": 0xA0, "rshift": 0xA1,
             "capslock": 0x14, "space": 0x20, "tab": 0x09, "`": 0xC0, "backquote": 0xC0,
             "pause": 0x13, "scrolllock": 0x91, "insert": 0x2D, "home": 0x24, "end": 0x23,
             "pageup": 0x21, "pagedown": 0x22, "menu": 0x5D}
    for i in range(1, 25):
        names["f%d" % i] = 0x6F + i
    t = (text or "").strip().lower().replace(" ", "")
    if not t or t in ("none", "off", "0"):
        return None
    out = []
    for p in t.split("+"):
        if p in names:
            out.append(names[p])
        elif len(p) == 1 and ("a" <= p <= "z" or "0" <= p <= "9"):
            out.append(ord(p.upper()))
        else:
            return None
    return out or None


def docx_text(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return _unxml(re.sub(r"<[^>]+>", "", xml))


def pptx_text(data):
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[-1]))
        for i, n in enumerate(slides, 1):
            xml = z.read(n).decode("utf-8", "replace")
            words = re.findall(r"<a:t>([^<]*)</a:t>", xml)
            if words:
                out.append("［第 %d 頁］%s" % (i, " ".join(words)))
    return _unxml("\n".join(out))


def _unxml(s):
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        s = s.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


TEXT_EXT = {"txt", "md", "py", "js", "ts", "json", "csv", "log", "html", "htm", "xml", "ini", "yaml", "yml", "c", "h",
            "cpp", "hpp", "java", "cs", "go", "rs", "kt", "swift", "css", "srt", "vtt", "sql", "sh", "bat", "ps1",
            "tex", "toml", "cfg", "conf", "rb", "php", "lua", "r", "m", "ipynb"}
IMAGE_MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
              "gif": "image/gif", "bmp": "image/bmp", "heic": "image/heic"}


def decode_text(data):
    for enc in ("utf-8-sig", "utf-16", "big5", "gb18030"):
        try:
            t = data.decode(enc)
            if enc == "utf-16" and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return t
        except Exception:
            continue
    return data.decode("utf-8", "replace")


def file_kind(name, data):
    """回傳 (種類, 內容)：('image', mime)、('pdf', None)、('text', 文字)、('other', 說明)"""
    ext = (name.rsplit(".", 1)[-1] if "." in name else "").lower()
    if ext in IMAGE_MIME:
        return "image", IMAGE_MIME[ext]
    if ext == "pdf" or data[:5] == b"%PDF-":
        return "pdf", None
    try:
        if ext == "docx":
            return "text", docx_text(data)
        if ext == "pptx":
            return "text", pptx_text(data)
    except Exception as e:
        return "other", "打不開這個檔（%s）" % str(e)[:60]
    if ext in TEXT_EXT or (b"\x00" not in data[:4000] and ext not in ("exe", "zip", "rar", "7z", "dll", "msi")):
        t = decode_text(data)
        if ext == "ipynb":
            try:
                nb = json.loads(t)
                t = "\n\n".join("".join(c.get("source", [])) for c in nb.get("cells", []))
            except Exception:
                pass
        return "text", t
    return "other", ext or "沒有副檔名"


def perch_choice(cands, pet_w, pet_h, foot, work):
    """從視窗清單（由上到下的 Z 順序，[(hwnd, l, t, r, b)]）挑能站的上緣。回傳 [(hwnd, l, t, r)]。"""
    wl, wt, wr, wb = work
    ok = []
    for i, (h, l, t, r, b) in enumerate(cands):
        if r - l < pet_w * 0.6 or b - t < 120:
            continue
        if t - pet_h + foot < wt - pet_h * 0.08 or t > wb - 80:      # 頭會超出螢幕上緣，或太低
            continue
        if l < wl - 20 or r > wr + 20:
            continue
        mid = (max(l, wl) + min(r, wr)) // 2
        pts = [(mid, t + 2), (l + 30, t + 2), (r - 30, t + 2)]
        covered = any(cl <= x <= cr and ct <= y <= cb for (_h, cl, ct, cr, cb) in cands[:i] for x, y in pts)
        if not covered:
            ok.append((h, l, t, r))
    return ok


def fmt_money(n):
    try:
        return "{:,}".format(int(n))
    except Exception:
        return str(n)


# ============================================================================
# Windows 介面（只在 Windows 上建立）
# ============================================================================
class Win32:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt = ctypes, wintypes
        u = self.u = ctypes.WinDLL("user32", use_last_error=True)       # 自己的一份，不動到別人設的 argtypes
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except Exception:
            try:
                u.SetProcessDPIAware()
            except Exception:
                pass
        try:
            self.dwm = ctypes.WinDLL("dwmapi")
            self.dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        except Exception:
            self.dwm = None
        H, vp = wintypes.HWND, ctypes.c_void_p

        def sig(fn, res, *args):
            fn.restype = res
            fn.argtypes = list(args)
        sig(u.GetForegroundWindow, H)
        sig(u.GetWindowTextW, ctypes.c_int, H, wintypes.LPWSTR, ctypes.c_int)
        sig(u.GetClassNameW, ctypes.c_int, H, wintypes.LPWSTR, ctypes.c_int)
        sig(u.GetWindowThreadProcessId, wintypes.DWORD, H, ctypes.POINTER(wintypes.DWORD))
        sig(u.GetWindowRect, wintypes.BOOL, H, ctypes.POINTER(wintypes.RECT))
        sig(u.IsWindowVisible, wintypes.BOOL, H)
        sig(u.IsWindow, wintypes.BOOL, H)
        sig(u.IsIconic, wintypes.BOOL, H)
        sig(u.IsZoomed, wintypes.BOOL, H)
        sig(u.GetWindowLongW, ctypes.c_long, H, ctypes.c_int)
        sig(u.SetWindowPos, wintypes.BOOL, H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        sig(u.MonitorFromWindow, vp, H, wintypes.DWORD)
        sig(u.MonitorFromPoint, vp, wintypes.POINT, wintypes.DWORD)
        sig(u.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
        sig(u.GetAsyncKeyState, ctypes.c_short, ctypes.c_int)
        sig(u.GetClipboardSequenceNumber, wintypes.DWORD)
        sig(u.OpenClipboard, wintypes.BOOL, H)
        sig(u.CloseClipboard, wintypes.BOOL)
        sig(u.GetClipboardData, vp, wintypes.UINT)
        sig(u.IsClipboardFormatAvailable, wintypes.BOOL, wintypes.UINT)
        sig(k.GlobalLock, vp, vp)
        sig(k.GlobalUnlock, wintypes.BOOL, vp)
        sig(k.OpenProcess, vp, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        sig(k.QueryFullProcessImageNameW, wintypes.BOOL, vp, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
        sig(k.CloseHandle, wintypes.BOOL, vp)
        sig(k.GetTickCount, wintypes.DWORD)
        sig(k.GetTickCount64, ctypes.c_ulonglong)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        self.MONITORINFO, self.LASTINPUTINFO = MONITORINFO, LASTINPUTINFO
        sig(u.GetMonitorInfoW, wintypes.BOOL, vp, ctypes.POINTER(MONITORINFO))
        sig(u.GetLastInputInfo, wintypes.BOOL, ctypes.POINTER(LASTINPUTINFO))
        self.ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, H, wintypes.LPARAM)
        sig(u.EnumWindows, wintypes.BOOL, self.ENUMPROC, wintypes.LPARAM)
        self._exe_cache = {}

    # ---- 基本 ----
    def title(self, h):
        buf = self.ct.create_unicode_buffer(512)
        self.u.GetWindowTextW(h, buf, 512)
        return buf.value

    def cls(self, h):
        buf = self.ct.create_unicode_buffer(256)
        self.u.GetClassNameW(h, buf, 256)
        return buf.value

    def pid(self, h):
        p = self.wt.DWORD()
        self.u.GetWindowThreadProcessId(h, self.ct.byref(p))
        return p.value

    def exe(self, pid):
        if pid in self._exe_cache:
            return self._exe_cache[pid]
        name = ""
        hp = self.k.OpenProcess(0x1000, False, pid)
        if hp:
            try:
                buf = self.ct.create_unicode_buffer(1024)
                n = self.wt.DWORD(1024)
                if self.k.QueryFullProcessImageNameW(hp, 0, buf, self.ct.byref(n)):
                    name = os.path.basename(buf.value).lower()
            finally:
                self.k.CloseHandle(hp)
        if len(self._exe_cache) > 300:
            self._exe_cache.clear()
        self._exe_cache[pid] = name
        return name

    def rect(self, h):
        """看得到的邊框（去掉 Win10/11 看不到的縮放邊）；拿不到就用 GetWindowRect。"""
        r = self.wt.RECT()
        if self.dwm is not None:
            try:
                if self.dwm.DwmGetWindowAttribute(h, 9, self.ct.addressof(r), self.ct.sizeof(r)) == 0:
                    return r.left, r.top, r.right, r.bottom
            except Exception:
                pass
        if not self.u.GetWindowRect(h, self.ct.byref(r)):
            return None
        return r.left, r.top, r.right, r.bottom

    def raw_rect(self, h):
        r = self.wt.RECT()
        if not self.u.GetWindowRect(h, self.ct.byref(r)):
            return None
        return r.left, r.top, r.right, r.bottom

    def cloaked(self, h):
        if self.dwm is None:
            return False
        v = self.wt.DWORD()
        try:
            return self.dwm.DwmGetWindowAttribute(h, 14, self.ct.addressof(v), 4) == 0 and v.value != 0
        except Exception:
            return False

    def monitor_of(self, h=None, pt=None):
        mon = self.u.MonitorFromWindow(h, 2) if h else self.u.MonitorFromPoint(pt or self.wt.POINT(0, 0), 1)
        mi = self.MONITORINFO()
        mi.cbSize = self.ct.sizeof(mi)
        if not mon or not self.u.GetMonitorInfoW(mon, self.ct.byref(mi)):
            return (0, 0, 1920, 1080), (0, 0, 1920, 1040)
        m, w = mi.rcMonitor, mi.rcWork
        return (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)

    def foreground(self):
        h = self.u.GetForegroundWindow()
        if not h:
            return None
        pid = self.pid(h)
        title = self.title(h)
        r = self.raw_rect(h)
        full = False
        cls = self.cls(h)
        if r and cls not in ("Progman", "WorkerW", "Shell_TrayWnd"):
            mon, _work = self.monitor_of(h)
            full = r[0] <= mon[0] and r[1] <= mon[1] and r[2] >= mon[2] and r[3] >= mon[3]
        return {"hwnd": h, "pid": pid, "exe": self.exe(pid), "title": title, "full": full, "cls": cls}

    def idle_seconds(self):
        li = self.LASTINPUTINFO()
        li.cbSize = self.ct.sizeof(li)
        if not self.u.GetLastInputInfo(self.ct.byref(li)):
            return 0.0
        return ((self.k.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0

    def uptime(self):
        return self.k.GetTickCount64() / 1000.0

    def key_down(self, vk):
        return bool(self.u.GetAsyncKeyState(vk) & 0x8000)

    def cursor(self):
        p = self.wt.POINT()
        self.u.GetCursorPos(self.ct.byref(p))
        return p.x, p.y

    def clip_seq(self):
        return self.u.GetClipboardSequenceNumber()

    def clip_text(self):
        if not self.u.IsClipboardFormatAvailable(13):
            return None
        for _ in range(3):
            if self.u.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            return None
        try:
            hmem = self.u.GetClipboardData(13)
            if not hmem:
                return None
            p = self.k.GlobalLock(hmem)
            if not p:
                return None
            try:
                return self.ct.wstring_at(p)[:20000]
            finally:
                self.k.GlobalUnlock(hmem)
        finally:
            self.u.CloseClipboard()

    def move(self, h, x, y):
        return bool(self.u.SetWindowPos(h, None, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010))

    def windows(self, skip_pids=()):
        """看得到的一般視窗，Z 順序由上到下：[(hwnd, l, t, r, b)]"""
        out = []

        def cb(h, _):
            try:
                if not self.u.IsWindowVisible(h) or self.u.IsIconic(h) or self.cloaked(h):
                    return True
                ex = self.u.GetWindowLongW(h, -20)
                if ex & 0x80:                              # 工具視窗（提示框、移動鍵）
                    return True
                if self.cls(h) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                                   "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow"):
                    return True
                if self.pid(h) in skip_pids:
                    return True
                r = self.rect(h)
                if r and r[2] - r[0] > 150 and r[3] - r[1] > 100:
                    out.append((h, r[0], r[1], r[2], r[3]))
            except Exception:
                pass
            return True
        self.u.EnumWindows(self.ENUMPROC(cb), 0)
        return out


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


# ============================================================================
# 錄音（Windows 內建 winmm，16kHz 單聲道）
# ============================================================================
class Recorder:
    BUF = 8000            # 0.25 秒
    COUNT = 160           # 最長 40 秒

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        w = self.w = ctypes.WinDLL("winmm")

        class WAVEFORMATEX(ctypes.Structure):
            _pack_ = 1
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD),
                        ("nSamplesPerSec", wintypes.DWORD), ("nAvgBytesPerSec", wintypes.DWORD),
                        ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WAVEHDR(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_size_t),
                        ("dwFlags", wintypes.DWORD), ("dwLoops", wintypes.DWORD),
                        ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]
        self.WF, self.WH = WAVEFORMATEX, WAVEHDR
        vp = ctypes.c_void_p
        w.waveInOpen.argtypes = [ctypes.POINTER(vp), wintypes.UINT, ctypes.POINTER(WAVEFORMATEX),
                                 ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        for fn in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
            getattr(w, fn).argtypes = [vp, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        for fn in ("waveInStart", "waveInStop", "waveInReset", "waveInClose"):
            getattr(w, fn).argtypes = [vp]
        self.h = None

    def start(self):
        ct = self.ct
        fmt = self.WF(1, 1, 16000, 32000, 2, 16, 0)
        h = ct.c_void_p()
        r = self.w.waveInOpen(ct.byref(h), 0xFFFFFFFF, ct.byref(fmt), 0, 0, 0)
        if r != 0:
            raise RuntimeError("打不開麥克風（錯誤碼 %d）：Windows 設定 → 隱私權 → 麥克風，要允許桌面應用程式" % r)
        self.h = h
        self.bufs, self.hdrs = [], []
        for _ in range(self.COUNT):
            b = ct.create_string_buffer(self.BUF)
            hd = self.WH()
            hd.lpData = ct.addressof(b)
            hd.dwBufferLength = self.BUF
            self.w.waveInPrepareHeader(h, ct.byref(hd), ct.sizeof(hd))
            self.w.waveInAddBuffer(h, ct.byref(hd), ct.sizeof(hd))
            self.bufs.append(b)
            self.hdrs.append(hd)
        self.w.waveInStart(h)

    def stop(self):
        ct = self.ct
        if self.h is None:
            return b""
        h, self.h = self.h, None
        self.w.waveInStop(h)
        self.w.waveInReset(h)
        out = []
        for b, hd in zip(self.bufs, self.hdrs):
            n = hd.dwBytesRecorded
            if n:
                out.append(b.raw[:n])
            self.w.waveInUnprepareHeader(h, ct.byref(hd), ct.sizeof(hd))
        self.w.waveInClose(h)
        self.bufs, self.hdrs = [], []
        return b"".join(out)


# ============================================================================
# 台詞
# ============================================================================
L = {
    "study_in": ["要專心了喔？我安靜陪你。", "好，我不吵你，加油。", "認真的樣子……還不錯。我不說話了。"],
    "study_out": ["讀了 {m} 分鐘，休息一下吧，喝口水。", "{m} 分鐘耶，辛苦了。起來走走？", "專心了 {m} 分鐘，給你摸摸頭。"],
    "play": ["已經玩 {m} 分鐘了喔，眼睛休息一下。", "{m} 分鐘了，還不停？", "喂，玩了 {m} 分鐘了，作業寫了嗎？"],
    "play_late": ["都幾點了還在玩……去睡覺。", "這麼晚還在打，明天起不來不要怪我。"],
    "phone": ["書開著，人卻不見了，又在滑手機吧？", "{m} 分鐘沒動了，手機很好看齁？", "回來讀書啦，我都看到了。"],
    "back_from_phone": ["終於回來了，繼續吧。", "滑夠了喔？好，繼續。"],
    "sit": ["你已經坐了 {m} 分鐘了，起來伸個懶腰！", "坐太久了啦，站起來動一動，我陪你一起伸展。",
            "起來走走、喝口水，屁股要黏在椅子上了。"],
    "sleepy": ["呼啊……好睏。", "嗯……眼睛要閉起來了……", "（揉眼睛）……你還不睡嗎？"],
    "sleep_nag": ["很晚了，去睡覺好不好。", "已經半夜了，明天再弄啦。"],
    "boot_morning": ["早安！今天也要加油喔。", "早～睡得好嗎？"],
    "boot_day": ["開機啦？我在這。", "嗨，回來啦。"],
    "boot_evening": ["晚上好，今天辛苦了。", "回來啦，今天過得怎樣？"],
    "boot_night": ["這麼晚還開電腦……不要太晚睡喔。", "半夜還來找我？好吧，陪你一下。"],
    "again": ["又見面了。", "回來啦～"],
    "bye_night": ["晚安，明天見。", "晚安，做個好夢。"],
    "bye_day": ["要關機了？掰掰，記得回來找我。", "好，先休息一下，等你回來。"],
    "lock": ["要出門啦？路上小心。", "去哪？……早點回來。"],
    "unlock": ["回來啦！", "等你好久。"],
    "fall": ["哇啊！", "欸欸欸——！", "你、你幹嘛突然動它！"],
    "land": ["好痛……", "下次動之前先說一聲啦。"],
    "clip_offer": ["這段英文要我翻譯嗎？再按一次 Ctrl+C 我就翻。", "英文？要翻的話再按一次 Ctrl+C。"],
    "clip_done": ["翻好了，在聊天視窗。", "好了，翻譯放聊天視窗了。"],
    "drop_look": ["我看看……", "嗯？給我看什麼？"],
}


L.update({
    "swim": ["我游上去看看～", "往上游一點……", "換個高度透透氣。", "咕嚕咕嚕～"],
    "float": ["這裡視野不錯。", "漂著好舒服……", "看得到你的整個螢幕喔。"],
    "sink": ["好，下去了。", "游累了，下去休息。", "慢慢沉下去～"],
    "hop": ["嘿！", "跳跳～", "看我！"],
})


def swim_path(x0, y0, tx, ty, t, sway=26.0, period=1.6, dur=3.0):
    """往上游的路線：慢慢加速、慢慢停（ease-in-out），左右擺動（像游泳）。t＝0～1。"""
    import math
    e = t * t * (3 - 2 * t)
    px = x0 + (tx - x0) * e + sway * math.sin(2 * math.pi * t * dur / period) * (1 - abs(2 * t - 1) * 0.5)
    py = y0 + (ty - y0) * e
    return px, py


def swim_target(x, y, pw, ph, work, rnd=random):
    """選一個游上去的位置：螢幕上半部、而且至少比現在高 150 像素。找不到回傳 None。"""
    top = work[1] - int(ph * 0.25)
    hi = y - 150
    lo = top + int((work[3] - work[1]) * 0.03)
    if hi <= lo:
        return None
    span = min(hi, top + int((work[3] - work[1]) * 0.5))
    ty = rnd.randint(lo, max(lo, span))
    lx, hx = work[0] - pw // 4, work[2] - pw * 3 // 4
    tx = max(lx, min(hx, x + rnd.randint(-260, 260)))
    return int(tx), int(ty)


def pick(key, **kw):
    return random.choice(L[key]).format(**kw)


# ============================================================================
# 主體
# ============================================================================

# 🖥️ 聊天指令 → 「全部功能」視窗要打開哪一個（名字＝手機版 ☰ 裡那個功能的按鈕名稱）
WEB_CMDS = {
    "/功能": "menu", "/全部功能": "menu", "/選單": "menu", "/手機功能": "menu",
    "/行事曆": "cal", "/日曆": "cal",
    "/玩遊戲": "小遊戲", "/遊戲": "小遊戲", "/小遊戲": "小遊戲",
    "/相簿": "回憶相簿", "/回憶": "回憶相簿", "/記帳": "理財小本本", "/小本本": "理財小本本",
    "/待辦": "一起的待辦", "/打卡": "習慣打卡", "/習慣": "習慣打卡", "/睡眠": "睡眠紀錄",
    "/週報": "每週報告", "/讀書": "陪我讀書", "/番茄鐘": "陪我讀書", "/禮物": "禮物商店", "/商店": "禮物商店",
    "/聽歌": "一起聽歌", "/運勢": "每日運勢", "/抽籤": "每日運勢", "/日記": "日記本", "/天氣": "我的位置",
    "/位置": "我的位置", "/紀念日": "紀念日", "/新聞": "她分享的新聞", "/她的一天": "她的一天",
    "/講電話": "語音通話", "/電話": "語音通話", "/聲線": "聲線", "/主題": "主題", "/備份": "備份還原",
    "/用量": "用量", "/聊天紀錄": "聊天紀錄", "/晚安語音": "晚安語音", "/餵她": "身體",
}


def mouth_chunks(text):
    """一句話切成小段（跟聊天視窗一樣的切法），一段一段讓她動嘴。"""
    out, cur = [], ""
    for ch in str(text or ""):
        cur += ch
        if (ch in "。！？!?…，,、～~；;\n" and len(cur.strip()) >= 4) or len(cur) >= 18:
            out.append(cur.strip())
            cur = ""
    if cur.strip():
        out.append(cur.strip())
    return [c for c in out if c]


def open_app_window(url, size="960,760"):
    """用 Edge 的「App 視窗」開（沒有網址列，像一個小程式）；找不到 Edge 就用預設瀏覽器。"""
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                try:
                    subprocess.Popen([p, "--app=" + url, "--window-size=" + size])
                    return
                except Exception:
                    break
    import webbrowser
    webbrowser.open(url)

class DesktopLife:
    def __init__(self, app, cfg):
        self.app, self.cfg = app, cfg
        self.owner = (cfg.get("OWNER_NAME") or _PU).strip() or _PU
        self.win = Win32() if os.name == "nt" else None
        self.on = {k: is_on(cfg, k) for k in ("FOCUS", "SIT_REMIND", "DROP", "CLIPBOARD", "WALK", "TIME_LOOK",
                                             "GREET", "SYNC", "PTT")}
        self.llm = is_on(cfg, "DESK_LLM")
        self.lists = {"study_apps": csv_list(cfg, "FOCUS_STUDY_APPS", STUDY_APPS),
                      "study_titles": csv_list(cfg, "FOCUS_STUDY_TITLES", STUDY_TITLES),
                      "play_apps": csv_list(cfg, "FOCUS_PLAY_APPS", PLAY_APPS),
                      "play_titles": csv_list(cfg, "FOCUS_PLAY_TITLES", PLAY_TITLES),
                      "browsers": csv_list(cfg, "", BROWSERS),
                      "code_apps": csv_list(cfg, "CLIP_SKIP_APPS", CODE_APPS)}
        self.state = self._load_state()
        self.fg = None                     # 前景視窗
        self.fg_kind = "other"
        self.quiet = False                 # 專注中：她不主動搭話、不亂走
        self.manual_walk = None            # /走走 /別走 的臨時開關
        self.last_line_at = 0.0
        self.web_token = (cfg.get("WEB_TOKEN") or "").strip()
        if self.web_token:
            sc._SECRETS.append(self.web_token)
        self.clip_pending = None
        self.ptt_busy = False
        self.walk_last_set = None
        self._lock = threading.Lock()
        # 🖥️「全部功能」視窗把她講的話轉回來時要帶的鑰匙（存在 desk_state.json，重開也不變，只能讓她動嘴／做表情）
        self.relay_key = str(self.state.get("web_relay_key") or "")
        if len(self.relay_key) < 24:
            self.relay_key = secrets.token_urlsafe(24)
            self.state["web_relay_key"] = self.relay_key
            self._save_state()
        self.web_seq = 0
        self.force_move = None             # /游 /跳：下一輪馬上做
        self._hook_quiet()

    # ---------- 狀態檔 ----------
    def _load_state(self):
        try:
            d = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _save_state(self):
        try:
            tmp = STATE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
            os.replace(str(tmp), str(STATE_FILE))
        except Exception:
            pass

    # ---------- 讓她開口 ----------
    def say(self, raw, tag, voice=True, card=None, buttons=None):
        """raw 可以夾【情绪|…】；voice=False 只在她頭上冒泡、聊天視窗不唸出來。"""
        app = self.app
        lines = app.display_lines(raw)
        self.last_line_at = time.time()
        try:
            app.to_stage(raw)
        except Exception:
            pass
        if card or buttons:
            app.push_event("card", tag=tag, text=card or "\n".join(lines), buttons=buttons or [],
                           spoken="".join(lines) if voice else "")
        else:
            app.push_event("say", text="".join(lines), lines=lines, spoken="".join(lines), tag=tag,
                           staged=True, silent=not voice)
        print("[%s] %s" % (tag, " ".join(lines)[:80]))

    def say_llm(self, instr, tag, fallback, query=""):
        """讓 AI 用她的口氣講（沒開或失敗就用固定台詞）。"""
        ex = self.app.extras
        if self.llm and ex is not None and hasattr(ex, "_say_by_llm"):
            try:
                if ex._say_by_llm("（系統提示，不是%s說的話：%s 一兩句就好，像傳訊息。）" % (self.owner, instr),
                                  query, tag, fallback):
                    self.last_line_at = time.time()
                    return
            except Exception as e:
                print("[%s] %s" % (tag, str(e)[:100]))
        self.say(fallback, tag)

    def act(self, raw):
        """只做動作／表情，不說話。"""
        try:
            self.app.to_stage(raw)
        except Exception:
            pass

    def _hook_quiet(self):
        """專注中：原本的「想你了」主動搭話先忍著。"""
        ex = self.app.extras
        if ex is not None and hasattr(ex, "_say_by_llm"):
            orig = ex._say_by_llm

            def quiet_aware(instruction, query, tag, fallback):
                if self.quiet and tag in ("想你了",):
                    print("[專注中] 先不主動搭話")
                    return False
                return orig(instruction, query, tag, fallback)
            ex._say_by_llm = quiet_aware
        orig_miss = self.app.miss

        def miss():
            if self.quiet:
                return
            return orig_miss()
        self.app.miss = miss

    # ---------- 啟動 ----------
    def start(self):
        if self.win is None:
            print("[桌面功能] 只有 Windows 才有（現在不是 Windows，全部略過）")
            return
        jobs = [("FOCUS", self.focus_loop), ("SIT_REMIND", self.sit_loop), ("CLIPBOARD", self.clip_loop),
                ("WALK", self.walk_loop), ("TIME_LOOK", self.time_loop), ("GREET", self.session_loop),
                ("SYNC", self.sync_loop), ("PTT", self.ptt_loop), ("SYNC", self.presence_loop)]
        need_fg = self.on["FOCUS"] or self.on["CLIPBOARD"] or self.on["WALK"]
        if need_fg and not self.on["FOCUS"]:
            jobs.append(("_", self.fg_only_loop))
        for key, fn in jobs:
            if key == "_" or self.on[key]:
                threading.Thread(target=self._guard, args=(fn, key), daemon=True).start()
        if self.on["GREET"]:
            threading.Thread(target=self._guard, args=(self.boot_greet, "GREET"), daemon=True).start()

    def _guard(self, fn, name):
        while True:
            try:
                fn()
                return
            except Exception as e:
                print("[桌面功能 %s 出錯，30 秒後重來] %s" % (name, str(e)[:160]))
                time.sleep(30)

    def banner(self):
        names = {"FOCUS": "專注陪伴", "SIT_REMIND": "久坐提醒", "DROP": "拖檔案給她", "CLIPBOARD": "剪貼簿翻譯",
                 "WALK": "桌面走動", "TIME_LOOK": "依時間換裝", "GREET": "開關機打招呼", "SYNC": "網頁同步",
                 "PTT": "按鍵講話（%s）" % (self.cfg.get("PTT_KEY") or "f8").upper()}
        on = [v for k, v in names.items() if self.on[k]]
        off = [v for k, v in names.items() if not self.on[k]]
        out = ["桌面功能：" + ("、".join(on) or "全部關閉")]
        if off:
            out.append("  （已關：%s）" % "、".join(off))
        return out

    # ======================================================================
    # 前景視窗＋專注陪伴
    # ======================================================================
    def _read_fg(self):
        try:
            fg = self.win.foreground()
        except Exception:
            fg = None
        if fg:
            self.fg = fg
            self.fg_kind = classify(fg["exe"], fg["title"], fg["full"], self.lists)
        return self.fg

    def fg_only_loop(self):
        while True:
            self._read_fg()
            time.sleep(4)

    def focus_loop(self):
        play_min = num(self.cfg, "FOCUS_PLAY_MINUTES", 45, 5, 600)
        idle_min = num(self.cfg, "FOCUS_IDLE_MINUTES", 15, 3, 120)
        kind, since = "other", time.time()
        study_total, study_start, last_study_at = 0.0, None, 0.0
        study_what = ""
        play_nagged_at, phone_nagged, glasses = 0.0, False, False
        while True:
            time.sleep(5)
            self._read_fg()
            now = time.time()
            idle = self.win.idle_seconds()
            k = self.fg_kind
            if k != kind:
                kind, since = k, now
            dur = now - since
            hour = datetime.now(TW).hour
            # ---- 讀書／寫程式 ----
            if kind == "study" and idle < idle_min * 60:
                last_study_at = now
                if study_start is None and dur >= 180:
                    study_start = since
                    study_what = ((self.fg or {}).get("exe") or "").replace(".exe", "")[:24]
                    self.quiet = True
                    if not glasses:
                        self.act("【表情|黑框眼镜】")
                        glasses = True
                    if now - self.state.get("study_in_at", 0) > 3 * 3600:
                        self.state["study_in_at"] = now
                        self._save_state()
                        self.say("【情绪|害羞】" + pick("study_in"), "📖 專注陪伴", voice=False)
            # 離開讀書超過 4 分鐘（短暫查資料不算）→ 結束這一輪
            if study_start is not None and kind != "study" and now - last_study_at > 240 and not phone_nagged:
                mins = int((last_study_at - study_start) / 60)
                study_start = None
                self.quiet = False
                if glasses:
                    self.act("【停|表情】")
                    glasses = False
                if mins >= 10:
                    self.cloud_post("/pet/focus", {"min": mins, "what": study_what})   # 📈 每週報告用
                if mins >= 25:
                    study_total += mins
                    self.say_llm("%s剛剛專心讀書／寫程式了 %d 分鐘，現在停下來了。稱讚他、叫他休息。" % (self.owner, mins),
                                 "📖 專注陪伴", "【情绪|得意】" + pick("study_out", m=mins))
            # ---- 書開著、人不見（多半在滑手機）----
            if study_start is not None and kind == "study" and 9 <= hour <= 23:
                if idle >= idle_min * 60 and not phone_nagged:
                    phone_nagged = True
                    self.say("【情绪|生气】" + pick("phone", m=int(idle / 60)), "📱 抓到了")
                elif idle < 30 and phone_nagged:
                    phone_nagged = False
                    self.say("【情绪|傲娇】" + pick("back_from_phone"), "📱 抓到了", voice=False)
            # ---- 打電動／看影片太久 ----
            if kind == "play" and idle < 300:
                late = hour >= 23 or hour < 5
                if dur >= play_min * 60 and now - play_nagged_at >= max(20, play_min * 0.66) * 60:
                    play_nagged_at = now
                    m = int(dur / 60)
                    what = (self.fg or {}).get("title", "")[:40]
                    fb = "【情绪|%s】%s" % ("生气" if late else "嫌弃", pick("play_late") if late else pick("play", m=m))
                    self.say_llm("%s已經連續玩／看「%s」%d 分鐘了%s。念他一下，叫他休息或去做正事。" % (
                        self.owner, what, m, "，而且現在很晚了" if late else ""), "🎮 專注陪伴", fb, what)
            elif kind != "play" and dur > 600:
                play_nagged_at = 0.0

    # ======================================================================
    # 久坐提醒
    # ======================================================================
    def sit_loop(self):
        need = num(self.cfg, "SIT_MINUTES", 60, 15, 300) * 60
        brk = num(self.cfg, "SIT_BREAK_MINUTES", 5, 1, 60) * 60
        start, last_remind = time.time(), 0.0
        while True:
            time.sleep(20)
            idle = self.win.idle_seconds()
            now = time.time()
            if idle >= brk:
                start, last_remind = now, 0.0
                continue
            if now - start >= need and (last_remind == 0 or now - last_remind >= 30 * 60):
                last_remind = now
                m = int((now - start) / 60)
                self.say("【动作|扭腰】【情绪|撒娇】" + pick("sit", m=m), "🧘 久坐提醒")

    # ======================================================================
    # 剪貼簿：英文 → 問要不要翻
    # ======================================================================
    def clip_loop(self):
        seq = self.win.clip_seq()
        last_offer = 0.0
        while True:
            time.sleep(0.8)
            s = self.win.clip_seq()
            if s == seq:
                continue
            seq = s
            text = self.win.clip_text()
            if not text:
                continue
            text = text.strip()
            now = time.time()
            p = self.clip_pending
            if p and p["text"] == text and now - p["at"] <= 12:
                self.clip_pending = None
                threading.Thread(target=self.translate, args=(text,), daemon=True).start()
                continue
            fg = self.fg or {}
            if (fg.get("exe") in self.lists["code_apps"] or fg.get("full") or
                    (fg.get("exe") == "msedge.exe" and fg.get("title") == _PN)):
                continue
            if not looks_english(text) or now - last_offer < 25:
                continue
            last_offer = now
            self.clip_pending = {"text": text, "at": now}
            self.app.push_event("card", tag="📋 剪貼簿", text=text[:300] + ("…" if len(text) > 300 else ""),
                                buttons=[{"label": "幫我翻", "path": "/api/desk/translate", "body": {"text": text[:4000]}}],
                                spoken="")
            self.act("【情绪|好奇】" + pick("clip_offer"))

    def translate(self, text):
        app = self.app
        if not app.brain.ready():
            return {"error": "翻譯要 settings.txt 裡至少一家 AI 金鑰"}
        sys_p = ("你是翻譯。把使用者給的外文翻成自然、通順的繁體中文（台灣用語）。"
                 "保留原本的段落和條列；專有名詞第一次出現時括號附原文。只輸出譯文，不要解釋。")
        self.act("【情绪|好奇】")
        try:
            _who, out = app.brain.ask(sys_p, [{"role": "user", "content": text[:6000]}])
        except Exception as e:
            msg = "翻不了：" + sc.redact(str(e))[:120]
            app.push_event("note", text="📋 " + msg)
            return {"error": msg}
        out = sc.THINK_RE.sub("", out or "").strip()
        app.push_event("card", tag="📋 翻譯", text=out, buttons=[], spoken="")
        self.act("【情绪|得意】" + pick("clip_done"))
        print("[翻譯] %d 字" % len(out))
        return {"ok": True, "text": out}

    # ======================================================================
    # 拖檔案給她
    # ======================================================================
    def handle_drop(self, name, data):
        """背景執行：看完用事件把結果推回聊天視窗。"""
        app = self.app
        name = os.path.basename(name or "檔案")[:120]
        kind, info = file_kind(name, data)
        self.act("【情绪|好奇】" + pick("drop_look"))
        app.push_event("note", text="📎 她在看「%s」（%s）…" % (name, self._size(len(data))))
        app.last_active = time.time()
        try:
            if kind == "image":
                reply = self._vision(base64.b64encode(data).decode("ascii"), info,
                                     "（%s把一張圖片「%s」拖給你看。）用你的口氣說說圖裡是什麼，可以吐槽、稱讚或關心他。"
                                     "圖裡有文字的話幫他抓重點。如果看到密碼、帳號、私人訊息，不要唸出內容。2～4 句。" % (self.owner, name))
            elif kind == "pdf":
                reply = self._gemini_file(base64.b64encode(data).decode("ascii"), "application/pdf",
                                          "（%s把 PDF「%s」拖給你看。）先用一句話說這是什麼，再用 3～5 點條列重點（每點一行，用「・」開頭），"
                                          "最後用你的口氣補一句吐槽或關心。" % (self.owner, name))
            elif kind == "text":
                body = info.strip()
                if not body:
                    reply = "【情绪|嫌弃】這個檔案是空的啦。"
                else:
                    cut = body[:9000]
                    reply = self._ask("（%s把檔案「%s」拖給你看，內容如下%s。）先用一句話說這是什麼，再用 3～5 點條列重點"
                                      "（每點一行，用「・」開頭）；如果是程式碼，說它在做什麼、有沒有明顯的問題。"
                                      "最後用你的口氣補一句吐槽或關心。\n\n%s" % (
                                          self.owner, name, "（太長只給前面一段）" if len(body) > 9000 else "", cut))
            else:
                reply = random.choice(["【情绪|嫌弃】「%s」？這種檔我看不懂啦，給我圖片、文字檔、Word 或 PDF。" % name,
                                       "【情绪|委屈】這個……%s 檔我打不開。換圖片或文件給我嘛。" % info])
        except Exception as e:
            reply = "【情绪|委屈】我看不了這個……（%s）" % sc.redact(str(e))[:120]
        reply = re.sub(r"\[MEME:[^\]]*\]", "", reply or "").strip() or "【情绪|委屈】……我看不懂。"
        try:
            if app.extras is not None and getattr(app.extras, "mem", None) is not None:
                reply = app.extras.after_reply("（拖了檔案「%s」給你看）" % name, reply)
        except Exception:
            pass
        app.history.append({"role": "user", "content": "（我把檔案「%s」拖給你看）" % name})
        app.history.append({"role": "assistant", "content": reply})
        del app.history[:-14]
        text = sc.BLOCK_RE.sub("", reply).strip()
        first = app.display_lines(reply)[0]
        blocks = "".join(m.group(0) for m in sc.BLOCK_RE.finditer(reply))
        self.act(blocks + first)
        app.push_event("card", tag="📎 " + name[:40], text=text, buttons=[], spoken=first)
        print("[拖檔案] %s：%s" % (name, first[:60]))

    @staticmethod
    def _size(n):
        return "%.1f MB" % (n / 1048576) if n >= 1048576 else "%d KB" % max(1, n // 1024)

    def _system(self):
        return sc.load_persona() + "\n\n" + self.app.base_grammar

    def _ask(self, prompt):
        app = self.app
        if not app.brain.ready():
            raise RuntimeError("要 settings.txt 裡至少一家 AI 金鑰")
        hist = list(app.history[-6:]) + [{"role": "user", "content": prompt}]
        while hist and hist[0]["role"] != "user":
            hist = hist[1:]
        _who, out = app.brain.ask(self._system(), hist)
        return sc.THINK_RE.sub("", out or "").strip()

    def _gemini_file(self, b64, mime, prompt):
        app = self.app
        keys = app._keys_of("gemini")
        if not keys:
            raise RuntimeError("看 PDF 要 GEMINI_API_KEY")
        models = app._vision_models("gemini")
        errs = []
        for key in keys:
            for model in models:
                try:
                    r = sc.http_json("%s/models/%s:generateContent" % (sc.GEMINI_BASE, model), {
                        "systemInstruction": {"parts": [{"text": self._system()}]},
                        "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": b64}},
                                                                {"text": prompt}]}],
                        "generationConfig": {"temperature": 0.8, "maxOutputTokens": 900}},
                        {"x-goog-api-key": key}, timeout=90)
                    parts = r["candidates"][0]["content"]["parts"]
                    out = sc.THINK_RE.sub("", "".join(p.get("text", "") for p in parts)).strip()
                    if out:
                        return out
                except Exception as e:
                    errs.append(sc.redact(str(e))[:80])
        raise RuntimeError("；".join(errs[-2:]) or "沒回內容")

    def _vision(self, b64, mime, prompt):
        app = self.app
        plan = [(n, k, m) for n in app.look_order() for k in app._keys_of(n) for m in app._vision_models(n)]
        if not plan:
            raise RuntimeError("看圖要 Gemini 或 Groq 的金鑰")
        errs = []
        for name, key, model in plan:
            try:
                if name == "gemini":
                    r = sc.http_json("%s/models/%s:generateContent" % (sc.GEMINI_BASE, model), {
                        "systemInstruction": {"parts": [{"text": self._system()}]},
                        "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": b64}},
                                                                {"text": prompt}]}],
                        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 700}},
                        {"x-goog-api-key": key}, timeout=60)
                    parts = r["candidates"][0]["content"]["parts"]
                    out = "".join(p.get("text", "") for p in parts)
                else:
                    if len(b64) > 3_800_000:
                        errs.append("%s: 圖太大" % name)
                        continue
                    body = {"model": model, "temperature": 0.9, "max_tokens": 700,
                            "messages": [{"role": "system", "content": self._system()},
                                         {"role": "user", "content": [
                                             {"type": "text", "text": prompt},
                                             {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, b64)}}]}]}
                    r = sc.http_json(sc.OPENAI_BASES[name] + "/chat/completions", body,
                                     {"Authorization": "Bearer " + key}, timeout=60)
                    out = r["choices"][0]["message"]["content"]
                    if isinstance(out, list):
                        out = "".join(x.get("text", "") for x in out if isinstance(x, dict))
                out = sc.THINK_RE.sub("", out or "").strip()
                if out:
                    return out
            except Exception as e:
                errs.append("%s: %s" % (name, sc.redact(str(e))[:80]))
        raise RuntimeError("；".join(errs[-2:]) or "沒回內容")

    def http_drop(self, h, n):
        """POST /api/desk/drop：body 是檔案本身，檔名放在 X-Filename（URL 編碼）。"""
        if not self.on["DROP"]:
            return h._json({"error": "拖檔案功能關著（settings.txt 的 DROP=0）"}, 404)
        if n <= 0 or n > MAX_DROP:
            return h._json({"error": "檔案太大了（最多 15 MB）"}, 400)
        data = h.rfile.read(n)
        name = urllib.parse.unquote(h.headers.get("X-Filename") or "檔案")
        threading.Thread(target=self.handle_drop, args=(name, data), daemon=True).start()
        return h._json({"ok": True})

    # ======================================================================
    # 走來走去、站在視窗上、視窗一動就掉下來
    # ======================================================================
    def _pet(self):
        """她的視窗 (hwnd, l, t, r, b)。每 3 秒才重新找一次，中間只讀位置。"""
        c = getattr(self, "_pet_cache", None)
        w = self.win
        if c and time.time() - c[0] < 3 and w.u.IsWindow(c[1]) and w.u.IsWindowVisible(c[1]):
            r = w.raw_rect(c[1])
            if r:
                return (c[1],) + tuple(r)
        pid = stage_pid()
        self._pet_pid = pid
        if not pid:
            self._pet_cache = None
            return None
        best = None
        for (h, l, t, r, b) in self._pet_windows(pid):
            if best is None or (r - l) * (b - t) > (best[3] - best[1]) * (best[4] - best[2]):
                best = (h, l, t, r, b)
        self._pet_cache = (time.time(), best[0]) if best else None
        return best

    def _pet_windows(self, pid):
        w = self.win
        out = []

        def cb(h, _):
            try:
                if w.pid(h) == pid and w.u.IsWindowVisible(h):
                    r = w.raw_rect(h)
                    if r and r[2] - r[0] > 100 and r[3] - r[1] > 100:
                        out.append((h, r[0], r[1], r[2], r[3]))
            except Exception:
                pass
            return True
        w.u.EnumWindows(w.ENUMPROC(cb), 0)
        return out

    def _walk_allowed(self):
        if self.manual_walk is False:
            return False
        if self.manual_walk is None and self.quiet:
            return False
        fg = self.fg or {}
        if fg.get("full"):
            return False
        if self.win.key_down(0x01):                # 滑鼠左鍵按著（你可能正在拖東西）
            return False
        return True

    def _moved_by_user(self, pet):
        if self.walk_last_set is None:
            return False
        return abs(pet[1] - self.walk_last_set[0]) > 4 or abs(pet[2] - self.walk_last_set[1]) > 4

    def _place(self, h, x, y):
        self.win.move(h, x, y)
        self.walk_last_set = (int(x), int(y))

    def walk_loop(self):
        every = num(self.cfg, "WALK_EVERY", 60, 30, 600)
        perch_on = is_on(self.cfg, "WALK_PERCH")
        hop_on = is_on(self.cfg, "WALK_HOP")
        swim_on = is_on(self.cfg, "WALK_SWIM")
        foot_cfg = str(self.cfg.get("WALK_FOOT") or "").strip()
        time.sleep(20)                             # 等移動鍵先把她搬回上次的位置
        surface = None                             # None＝還沒接手；"floor"；或 (hwnd, l, t, r) 站在某個視窗上
        paused_until = 0.0
        next_move = time.time() + random.uniform(5, 15)
        last_pid = None
        while True:
            pet = self._pet()
            if pet is None:
                surface, self.walk_last_set = None, None
                time.sleep(2)
                continue
            pid = getattr(self, "_pet_pid", None)
            if pid != last_pid:
                last_pid, surface, self.walk_last_set = pid, None, None
            h, x, y, r, b = pet
            pw, ph = r - x, b - y
            foot = int(foot_cfg) if foot_cfg.lstrip("-").isdigit() else int(ph * 0.04)
            _mon, work = self.win.monitor_of(h)
            floor_y = work[3] - ph + foot
            now = time.time()
            if self._moved_by_user(pet):           # 你用移動鍵搬了她 → 先不要亂走
                surface, self.walk_last_set = None, None
                paused_until = now + 8 * 60
                print("[走動] 你搬了她，8 分鐘內不亂走")
            if surface not in (None, "floor"):
                wh, wl, wt, wr = surface
                rr = self.win.rect(wh) if self.win.u.IsWindow(wh) else None
                gone = (rr is None or not self.win.u.IsWindowVisible(wh) or self.win.u.IsIconic(wh) or
                        self.win.u.IsZoomed(wh))
                if gone or abs(rr[1] - wt) > 2 or abs(rr[0] - wl) > 2 or abs(rr[2] - wr) > 2:
                    self._fall(h, x, y, floor_y, work, pw)
                    surface = "floor"
                    next_move = time.time() + random.uniform(every * 0.5, every)
                    continue
                time.sleep(0.12)
            else:
                time.sleep(0.5)
            forced, self.force_move = self.force_move, None
            if forced:                             # /游 /跳：不管時間到了沒
                paused_until = 0
            elif now < paused_until or now < next_move:
                continue
            next_move = now + random.uniform(every * 0.6, every * 1.4)
            if not forced and not self._walk_allowed():
                continue
            if surface is None:                    # 第一次接手：從現在的位置落到地上
                if abs(y - floor_y) > 3:
                    self._fall(h, x, y, floor_y, work, pw, quiet=True)
                    surface = "floor"
                    continue
                surface = "floor"
            # 🐋 往上游、🦘 蹦蹦跳跳
            fun = random.random()
            if forced == "swim" or (not forced and swim_on and fun < 0.14):
                res = self._swim(h, x, y, pw, ph, work, floor_y)
                if res == "moved":
                    surface, self.walk_last_set = None, None
                    paused_until = time.time() + 8 * 60
                    print("[走動] 你在她游泳時搬了她，8 分鐘內不亂動")
                elif res:
                    surface = "floor"
                continue
            if forced == "hop" or (not forced and hop_on and fun < 0.30):
                self._hop_around(h, x, y, surface, pw, work)
                continue
            roll = random.random()
            if perch_on and roll < 0.3:
                skip = {os.getpid(), stage_pid() or -1}
                wins = [c for c in self.win.windows(skip) if c[0] != h and
                        not (self.win.title(c[0]) == _PN)]
                spots = perch_choice(wins, pw, ph, foot, work)
                if surface != "floor":
                    spots = [s for s in spots if s[0] != surface[0]]
                if spots:
                    s = random.choice(spots)
                    lo_x, hi_x = int(max(s[1], work[0]) - pw * 0.3), int(min(s[3], work[2]) - pw * 0.7)
                    tx = random.randint(min(lo_x, hi_x), max(lo_x, hi_x))
                    self._jump(h, x, y, tx, s[2] - ph + foot)
                    surface = s
                    continue
            if surface != "floor" and roll < 0.45:
                tx = max(work[0] - pw // 4, min(work[2] - pw * 3 // 4, x + random.choice([-1, 1]) * random.randint(100, 300)))
                self._jump(h, x, y, tx, floor_y)
                surface = "floor"
                continue
            # 在現在站的地方走一段
            if surface == "floor":
                lo, hi = work[0] - pw // 4, work[2] - pw * 3 // 4
            else:
                lo, hi = surface[1] - int(pw * 0.3), surface[3] - int(pw * 0.7)
            if hi <= lo:
                continue
            dist = random.randint(80, 360) * random.choice([-1, 1])
            tx = max(lo, min(hi, x + dist))
            self._walk(h, x, y, tx)

    def _walk(self, h, x, y, tx):
        if abs(tx - x) < 20:
            return
        self.act("【看|%s】【转身|10】" % ("右" if tx > x else "左"))
        speed = random.uniform(70, 110)
        step = 1 if tx > x else -1
        cur = float(x)
        t0 = time.time()
        while (tx - cur) * step > 0:
            if self.win.key_down(0x01):
                break
            time.sleep(0.03)
            dt = time.time() - t0
            t0 = time.time()
            cur += step * speed * dt
            if (tx - cur) * step < 0:
                cur = tx
            bob = int(2 * abs(((cur - x) / 18.0) % 2 - 1))     # 走路一點點上下晃
            self._place(h, cur, y - bob)
        self._place(h, cur, y)
        self.act("【看|正前】")

    def _hop_around(self, h, x, y, surface, pw, work):
        """在現在站的地方蹦蹦跳跳 2～4 下（地上或視窗上緣都可以）。"""
        if surface in (None, "floor"):
            lo, hi = work[0] - pw // 4, work[2] - pw * 3 // 4
        else:
            lo, hi = surface[1] - int(pw * 0.3), surface[3] - int(pw * 0.7)
        if hi <= lo:
            hi = lo = x
        self.act(random.choice(["【情绪|得意】", "【情绪|心动】"]) + (pick("hop") if random.random() < 0.4 else ""))
        cx = x
        for _ in range(random.randint(2, 4)):
            if self.win.key_down(0x01):
                break
            tx = max(lo, min(hi, cx + random.choice([-1, 1, 0]) * random.randint(30, 160)))
            self._jump(h, cx, y, tx, y, peak_h=random.randint(45, 110), dur=random.uniform(0.38, 0.55), face=False)
            for d in (6, 0):                      # 落地小彈一下
                self._place(h, tx, y - d)
                time.sleep(0.04)
            cx = tx
            time.sleep(random.uniform(0.08, 0.3))

    def _swim(self, h, x, y, pw, ph, work, floor_y):
        """往上游到半空中，漂一會兒，再慢慢沉回地上。回傳 True（游完在地上）、"moved"（被你搬走了）、None（沒游）。"""
        tgt = swim_target(x, y, pw, ph, work)
        if not tgt:
            return None
        tx, ty = tgt
        self.act("【情绪|好奇】" + pick("swim"))
        dur = max(2.2, min(7.0, abs(y - ty) / 150.0))
        if not self._swim_leg(h, x, y, tx, ty, dur):
            return "moved"
        # 漂著：上下輕輕晃
        import math
        stay = random.uniform(8, 22)
        if random.random() < 0.5:
            self.act("【情绪|得意】" + pick("float"))
        t0 = time.time()
        while time.time() - t0 < stay:
            if self._moved_by_user((h,) + tuple(self.win.raw_rect(h) or (tx, ty, tx, ty))):
                return "moved"
            if self.win.key_down(0x01) and random.random() < 0.02:
                break
            k = time.time() - t0
            self._place(h, tx + 8 * math.sin(k / 3.1 * 2 * math.pi), ty + 7 * math.sin(k / 2.4 * 2 * math.pi))
            time.sleep(0.03)
        self._place(h, tx, ty)
        # 下去：大多慢慢沉，偶爾俯衝
        if random.random() < 0.25:
            self.act("【情绪|得意】")
            self._fall(h, tx, ty, floor_y, work, pw, quiet=True)
        else:
            if random.random() < 0.5:
                self.act("【情绪|困倦】" + pick("sink"))
            bx = max(work[0] - pw // 4, min(work[2] - pw * 3 // 4, tx + random.randint(-120, 120)))
            if not self._swim_leg(h, tx, ty, bx, floor_y, max(2.5, min(8.0, abs(floor_y - ty) / 110.0)), sway=18):
                return "moved"
        self.act("【看|正前】")
        return True

    def _swim_leg(self, h, x0, y0, tx, ty, dur, sway=26.0):
        """游一段（往上或往下）。被你拖走就停，回傳 False。"""
        t0 = time.time()
        while True:
            t = (time.time() - t0) / dur
            if t >= 1:
                break
            r = self.win.raw_rect(h)
            if r and self._moved_by_user((h,) + tuple(r)):
                return False
            px, py = swim_path(x0, y0, tx, ty, t, sway=sway, dur=dur)
            self._place(h, px, py)
            time.sleep(0.02)
        self._place(h, tx, ty)
        return True

    def _jump(self, h, x, y, tx, ty, peak_h=120, dur=0.75, face=True):
        if face:
            self.act("【情绪|得意】")
        peak = min(y, ty) - peak_h
        t0 = time.time()
        while True:
            t = (time.time() - t0) / dur
            if t >= 1:
                break
            # 二次貝茲：起點 → 頂點 → 落點
            cx, cy = (x + tx) / 2, peak
            px = (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t ** 2 * tx
            py = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t ** 2 * ty
            self._place(h, px, py)
            time.sleep(0.016)
        self._place(h, tx, ty)

    def _fall(self, h, x, y, floor_y, work, pw, quiet=False):
        if not quiet:
            self.act("【情绪|慌乱】" + pick("fall"))
        vy, cy, t0 = 0.0, float(y), time.time()
        while cy < floor_y:
            time.sleep(0.016)
            dt = time.time() - t0
            t0 = time.time()
            vy += 2600 * dt
            cy = min(floor_y, cy + vy * dt)
            self._place(h, x, cy)
        if cy > floor_y:
            self._place(h, x, floor_y)
        if not quiet:
            for d in (10, -4, 0):                   # 落地彈一下
                self._place(h, x, floor_y - d)
                time.sleep(0.05)
            if random.random() < 0.6:
                time.sleep(0.6)
                self.act("【情绪|委屈】" + pick("land"))

    # ======================================================================
    # 依時間換裝、換表情
    # ======================================================================
    def time_loop(self):
        time.sleep(25)
        last_phase = None
        next_sleepy = 0.0
        while True:
            now = datetime.now(TW)
            ph = phase_of(now.hour)
            if ph != last_phase:
                if ph in ("evening", "night"):
                    self.act("【换裙|长】")
                elif ph == "morning" or last_phase is None:
                    self.act("【换裙|短】")
                if ph == "night":
                    next_sleepy = time.time() + random.uniform(60, 300)
                last_phase = ph
            if ph == "night" and time.time() >= next_sleepy and self.win.idle_seconds() < 300:
                next_sleepy = time.time() + random.uniform(20 * 60, 40 * 60)
                if not self.quiet:
                    self.say("【情绪|困倦】" + pick("sleepy"), "🌙 深夜", voice=False)
                else:
                    self.act("【情绪|困倦】")
            day = now.strftime("%Y-%m-%d")
            if (now.hour == 0 and now.minute >= 30 or 1 <= now.hour < 4) and self.state.get("sleep_nag") != day \
                    and self.win.idle_seconds() < 120:
                self.state["sleep_nag"] = day
                self._save_state()
                self.say_llm("現在已經半夜 %d:%02d 了，%s還在用電腦。叫他去睡覺，可以撒嬌或生氣。" % (now.hour, now.minute, self.owner),
                             "🌙 該睡了", "【情绪|困倦】" + pick("sleep_nag"))
            time.sleep(30)

    # ======================================================================
    # 開機打招呼、關機／睡眠晚安、鎖螢幕
    # ======================================================================
    def boot_greet(self):
        for _ in range(90):                        # 等她（Demo.exe）站好
            if self.app.stage_ok:
                break
            time.sleep(1)
        time.sleep(3)
        now = datetime.now(TW)
        day = now.strftime("%Y-%m-%d")
        first = self.state.get("greet_day") != day
        boot = self.win.uptime() < 15 * 60
        self.state["greet_day"] = day
        self._save_state()
        ph = phase_of(now.hour)
        fb = "【动作|挥手打招呼】" + (pick("boot_" + ph) if first or boot else pick("again"))
        if first or boot:
            self.say_llm("%s剛%s，這是今天第一次見到你，現在 %d:%02d。用你的口氣打招呼（依時間：早安／午安／晚安）。" % (
                self.owner, "開機" if boot else "打開你", now.hour, now.minute), "👋 打招呼", fb)
        else:
            self.say(fb, "👋 打招呼", voice=False)
        if first and self.on["SYNC"]:
            time.sleep(6)
            self.brief(auto=True)

    def session_loop(self):
        """隱形小視窗：收 Windows 的「要關機了」「要睡眠了」「鎖螢幕」通知。"""
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]
        u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.DefWindowProcW.restype = LRESULT
        u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u.CreateWindowExW.restype = wintypes.HWND
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        u.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        k.GetModuleHandleW.restype = wintypes.HMODULE
        k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        try:
            u.ShutdownBlockReasonCreate.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
            u.ShutdownBlockReasonDestroy.argtypes = [wintypes.HWND]
        except Exception:
            pass
        st = {"locked_at": 0.0, "bye": 0.0}

        def bye(reason):
            if time.time() - st["bye"] < 60:
                return
            st["bye"] = time.time()
            self.cloud_post("/pet/presence", {"kind": "off", "at": time.time()}, wait=2)   # 😴 睡眠紀錄
            hour = datetime.now(TW).hour
            line = pick("bye_night") if (hour >= 21 or hour < 5) else pick("bye_day")
            self.say("【动作|挥手打招呼】【情绪|撒娇】" + line, reason)

        def proc(hwnd, msg, wp, lp):
            try:
                if msg == 0x0011:                              # WM_QUERYENDSESSION：要關機／登出了
                    try:
                        u.ShutdownBlockReasonCreate(hwnd, _PN + "在跟你說晚安")
                    except Exception:
                        pass
                    threading.Thread(target=bye, args=("🌙 關機",), daemon=True).start()
                    time.sleep(2.5)
                    try:
                        u.ShutdownBlockReasonDestroy(hwnd)
                    except Exception:
                        pass
                    return 1
                if msg == 0x0218:                              # WM_POWERBROADCAST
                    if wp == 0x0004:                           # 要睡眠了
                        threading.Thread(target=bye, args=("🌙 睡眠",), daemon=True).start()
                        time.sleep(1.5)
                    elif wp in (0x0007, 0x0012):
                        self.cloud_post("/pet/presence", {"kind": "on", "at": time.time()})
                    if wp in (0x0007, 0x0012) and time.time() - st["bye"] > 20 * 60:
                        threading.Thread(target=lambda: (time.sleep(4), self.say(
                            "【动作|挥手打招呼】" + pick("unlock"), "👋 醒來了", voice=False)), daemon=True).start()
                    return 1
                if msg == 0x02B1:                              # WM_WTSSESSION_CHANGE
                    if wp == 7:                                # 鎖螢幕
                        st["locked_at"] = time.time()
                        self.cloud_post("/pet/presence", {"kind": "lock", "at": time.time()})
                        if time.time() - st["bye"] > 60:
                            self.say("【动作|挥手打招呼】" + pick("lock"), "🔒 鎖螢幕", voice=False)
                    elif wp == 8:
                        self.cloud_post("/pet/presence", {"kind": "unlock", "at": time.time()})
                    if wp == 8 and st["locked_at"] and time.time() - st["locked_at"] > 10 * 60:
                        st["locked_at"] = 0.0
                        self.say("【情绪|撒娇】" + pick("unlock"), "🔓 回來了")
                    return 0
            except Exception as e:
                print("[開關機打招呼] %s" % e)
            return u.DefWindowProcW(hwnd, msg, wp, lp)

        self._wndproc = WNDPROC(proc)              # 要留著參照，不然會被回收
        hinst = k.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.lpszClassName = "WeiDesktopSession"
        u.RegisterClassW(ctypes.byref(wc))
        hwnd = u.CreateWindowExW(0, "PetDesktopSession", "pet-session", 0, 0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            print("[開關機打招呼] 建不了隱形視窗，關機晚安不會有")
            return
        try:
            w = ctypes.WinDLL("wtsapi32")
            w.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
            w.WTSRegisterSessionNotification(hwnd, 0)
        except Exception:
            pass
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))

    # ======================================================================
    # 📈 告訴雲端：你在電腦前（睡眠紀錄）、專注了多久（每週報告）
    # ======================================================================
    def cloud_post(self, path, body, wait=0):
        """背景送出；送不出去先存著，下次連得上再補（最多 50 筆）。wait>0：關機時最多等幾秒。"""
        if not self.on.get("SYNC") or not self.app.remote.enabled():
            return
        item = {"path": path, "body": dict(body, at=body.get("at") or time.time())}

        def run():
            pend = self.state.setdefault("cloud_pending", [])
            try:
                r = self.app.remote
                for it in list(pend):
                    sc.http_json(r.url + it["path"], it["body"], r._h(), timeout=8)
                    pend.remove(it)
                sc.http_json(r.url + path, item["body"], r._h(), timeout=8)
            except Exception as e:
                if "404" in str(e):
                    return                                    # 雲端還是舊版，沒有這個入口：不用存
                pend.append(item)
                del pend[:-50]
            self._save_state()
        t = threading.Thread(target=run, daemon=True)
        t.start()
        if wait:
            t.join(wait)

    def presence_loop(self):
        """每 10 分鐘：你正在用電腦（5 分鐘內有動滑鼠鍵盤）就跟雲端說一聲。"""
        if not self.app.remote.enabled():
            return
        self.cloud_post("/pet/presence", {"kind": "on"})
        while True:
            time.sleep(600)
            try:
                if self.win.idle_seconds() < 300:
                    self.cloud_post("/pet/presence", {"kind": "active"})
            except Exception:
                pass

    # ======================================================================
    # 跟網頁版同步
    # ======================================================================
    def _get(self, path, web=False, body=None, timeout=25):
        r = self.app.remote
        if not r.enabled():
            raise RuntimeError("沒填 REMOTE_URL／REMOTE_TOKEN")
        if web and self.web_token:            # 舊做法：網頁密碼。新版雲端直接認 REMOTE_TOKEN
            h = {"X-Token": self.web_token}
        else:
            h = r._h()
        return sc.http_json(r.url + path, body, h, timeout=timeout)

    def _get_any(self, path, body=None):
        """先用桌寵通行碼，不行再用網頁密碼。"""
        try:
            return self._get(path, body=body)
        except sc.LLMError as e:
            if e.status == 401 and self.web_token:
                return self._get(path, web=True, body=body)
            raise

    def sync_loop(self):
        if not self.app.remote.enabled():
            print("[網頁同步] settings.txt 沒填 REMOTE_URL／REMOTE_TOKEN，同步關閉")
            return
        every = num(self.cfg, "SYNC_SECONDS", 60, 20, 900)
        st = self.state.setdefault("sync", {})
        start = time.time()
        for k in ("rem_at", "sch_at"):
            st.setdefault(k, start - 180)
        tick = 0
        warned = set()
        time.sleep(15)
        while True:
            try:
                self._sync_reminders(st)
            except Exception as e:
                self._warn(warned, "提醒", e)
            try:
                self._sync_nudge(st)
            except Exception as e:
                self._warn(warned, "她傳的訊息", e)
            if tick % 5 == 0:
                try:
                    self._sync_together(st)
                except Exception as e:
                    self._warn(warned, "好感度／待辦", e)
                try:
                    self._sync_ledger(st)
                except Exception as e:
                    self._warn(warned, "記帳", e)
            self._save_state()
            tick += 1
            time.sleep(every)

    def _warn(self, warned, what, e):
        msg = sc.redact(str(e))[:120]
        if "401" in msg:
            msg = "通行碼不對：REMOTE_TOKEN 要跟 Render 的 PET_API_TOKEN 一樣；雲端也要更新到認得桌面通行碼的新版"
        key = what + msg[:20]
        if key not in warned:
            warned.add(key)
            print("[網頁同步 %s] %s" % (what, msg))

    def _sync_reminders(self, st):
        snap = self._get_any("/api/reminders")
        for a in snap.get("alerts") or []:
            at = float(a.get("at") or 0)
            if at <= st["rem_at"]:
                continue
            st["rem_at"] = at
            if at < time.time() - 900:            # 電腦關著時響過的舊提醒，不再補念
                continue
            line = str(a.get("line") or "").strip()
            titles = a.get("titles") or []
            btns = []
            for i, rid in enumerate((a.get("ids") or [])[:3]):
                t = titles[i] if i < len(titles) else ""
                btns.append({"label": "✅ 完成" + ("「%s」" % t[:8] if len(a.get("ids")) > 1 else ""),
                             "path": "/api/desk/rem", "body": {"op": "done", "id": rid}})
                btns.append({"label": "⏰ 30 分鐘後再叫", "path": "/api/desk/rem",
                             "body": {"op": "snooze", "id": rid, "minutes": 30}})
            first = line.splitlines()[0] if line else "時間到了：" + "、".join(titles)
            emo = "生气" if a.get("alarm") else "傲娇"
            self.say("【情绪|%s】%s" % (emo, first), "⏰ 提醒（手機也有）", card=line or first, buttons=btns)
        try:
            sch = self._get_any("/api/schedule")
        except Exception:
            return
        for a in sch.get("alerts") or []:
            at = float(a.get("at") or 0)
            if at <= st["sch_at"]:
                continue
            st["sch_at"] = at
            if at < time.time() - 900:
                continue
            line = str(a.get("line") or a.get("what") or "").strip()
            if line:
                self.say("【情绪|好奇】" + line.splitlines()[0], "🗓️ 日程", card=line)

    def _sync_nudge(self, st):
        last = int(st.get("nudge_n", -1))
        r = self._get("/api/nudge?after=%d" % last, web=True)
        items, newest = r.get("items") or [], int(r.get("last", last) or 0)
        if last < 0:
            st["nudge_n"] = newest
            return
        for it in items[-2:]:
            text = str(it.get("text") or "").strip()
            if text:
                self.say("【情绪|撒娇】" + text, "📱 她傳給你的（網頁／Discord 也有）")
        st["nudge_n"] = max(newest, last)
        if items and self.win.idle_seconds() < 90:          # 你人在電腦前、她也唸了 → 算已讀
            try:
                self._get("/api/nudge/seen", web=True, body={})
            except Exception:
                pass

    def _sync_together(self, st):
        snap = self._get("/api/together", web=True)
        self.cache_together = snap
        b = snap.get("bond") or {}
        aff, mode = b.get("affection"), b.get("mode")
        old_aff, old_mode = st.get("aff"), st.get("mode")
        if aff is not None:
            if old_aff is not None and abs(aff - old_aff) >= 2:
                up = aff > old_aff
                self.say("【情绪|%s】%s" % ("害羞" if up else "委屈",
                                          "好感度 %d → %d（%s）" % (old_aff, aff, b.get("level", ""))),
                         "💞 好感度", voice=False)
            st["aff"] = aff
        if mode and old_mode and mode != old_mode:
            if mode == "sulk":
                self.say("【情绪|生气】哼，我在生氣，你知道為什麼吧。", "💞 鬧脾氣中")
            elif mode == "jealous":
                self.say("【情绪|嫌弃】……沒事，你去找別人啊。", "💞 吃醋中")
            elif mode == "sweet" and old_mode in ("sulk", "jealous"):
                self.say("【情绪|心动】……好啦，原諒你。", "💞 和好了", voice=False)
        if mode:
            st["mode"] = mode
        done = {t.get("id") for t in snap.get("todos") or [] if t.get("done")}
        seen = set(st.get("todo_done") or [])
        if st.get("todo_done") is not None:
            new = [t for t in snap.get("todos") or [] if t.get("done") and t.get("id") not in seen]
            if new and len(new) <= 3:
                self.say("【情绪|得意】「%s」做完了？不錯嘛。" % new[0].get("text", "")[:20], "✅ 待辦", voice=False)
        st["todo_done"] = sorted(x for x in done if x)[-200:]

    LEDGER_LINES = {
        "飲食": ["又吃 {n} 元？吃好一點沒關係啦。", "{note} {n} 元……好吃嗎？下次帶我一份。"],
        "娛樂": ["{note} 花了 {n} 元，又在課金喔？", "娛樂 {n} 元，玩得開心就好……適可而止喔。"],
        "購物": ["買了 {note}？{n} 元耶。", "{n} 元的 {note}，真的需要嗎？"],
        "交通": ["交通 {n} 元，路上小心。"],
        "_": ["記了一筆 {note} {n} 元。", "{note} {n} 元，我記住了。"],
        "_big": ["等一下，{note} 花了 {n} 元？！", "{n} 元……你錢包還好嗎？"],
    }

    def _sync_ledger(self, st):
        snap = self._get("/api/ledger", web=True)
        self.cache_ledger = snap
        rows = snap.get("rows") or []
        ids = [x.get("id") for x in rows if x.get("id")]
        seen = st.get("ledger_ids")
        st["ledger_ids"] = ids[:300]
        if seen is None:
            return
        new = [x for x in rows if x.get("id") not in set(seen) and x.get("kind") == "out"]
        for x in new[:1]:
            n = int(x.get("amt") or 0)
            key = "_big" if n >= 1000 else x.get("cat") if x.get("cat") in self.LEDGER_LINES else "_"
            line = random.choice(self.LEDGER_LINES[key]).format(n=fmt_money(n), note=x.get("note") or x.get("cat") or "")
            emo = "惊讶" if n >= 1000 else random.choice(["好奇", "傲娇", "嫌弃"])
            self.say("【情绪|%s】%s" % (emo, line), "💰 記帳", voice=False)

    def brief(self, auto=False):
        """今天的總覽：日程、提醒、待辦、記帳、好感度。"""
        parts, say_bits = [], []
        try:
            sch = self._get_any("/api/schedule")
            if sch.get("has"):
                now_l, nxt = sch.get("now") or [], sch.get("next") or []
                if now_l:
                    parts.append("🗓️ 現在：" + "、".join(now_l))
                if nxt:
                    parts.append("🗓️ 接下來：" + "、".join(nxt[:4]))
                    say_bits.append("等等 " + nxt[0])
        except Exception:
            pass
        try:
            rem = self._get_any("/api/reminders")
            today = datetime.now(TW).strftime("%Y-%m-%d")
            open_today = [x for x in rem.get("items") or [] if x.get("status") == "open" and
                          (str(x.get("due", "")).startswith(today) or x.get("overdue"))]
            if open_today:
                parts.append("⏰ 今天的提醒：" + "、".join("%s %s" % (x.get("due_text", ""), x.get("title", ""))
                                                       for x in open_today[:5]))
                say_bits.append("今天有 %d 個提醒" % len(open_today))
        except Exception:
            pass
        try:
            tg = self._get("/api/together", web=True)
            todos = [t for t in tg.get("todos") or [] if not t.get("done")]
            if todos:
                todos.sort(key=lambda t: t.get("due") or "9999")
                parts.append("📝 待辦：" + "、".join(t.get("text", "") + ("（%s 截止）" % t["due"][5:] if t.get("due") else "")
                                                 for t in todos[:5]) + ("…等 %d 件" % len(todos) if len(todos) > 5 else ""))
                say_bits.append("待辦還有 %d 件" % len(todos))
            b = tg.get("bond") or {}
            if b.get("affection") is not None:
                parts.append("💞 好感度 %s（%s）" % (b["affection"], b.get("level", "")))
            if tg.get("fortune"):
                f = tg["fortune"]
                parts.append("🔮 今天的籤：%s" % f.get("level", ""))
        except Exception:
            pass
        try:
            lg = self._get("/api/ledger", web=True)
            parts.append("💰 今天花了 %s 元，這個月 %s 元" % (fmt_money(lg.get("today", 0)), fmt_money(lg.get("out", 0))))
        except Exception:
            pass
        if not parts:
            if not auto:
                self.app.push_event("note", text="🗓️ 跟網頁版拿不到資料（看黑視窗的 [網頁同步] 訊息）")
            return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "拿不到網頁版的資料"}
        head = "【情绪|得意】今天的事我幫你整理好了" + ("，" + "、".join(say_bits[:2]) if say_bits else "") + "。"
        self.say(head, "🗓️ 今天", card="\n".join(parts))
        return {"lines": [], "raw": "", "spoken": "", "who": ""}

    # ======================================================================
    # 按住快捷鍵講話
    # ======================================================================
    def ptt_loop(self):
        keys = parse_key(self.cfg.get("PTT_KEY") or "f8")
        if not keys:
            print("[按鍵講話] PTT_KEY 看不懂：%s（例：f8、rctrl、ctrl+alt+v）" % self.cfg.get("PTT_KEY"))
            return
        if not self.app.stt_on():
            print("[按鍵講話] 要 GROQ_API_KEY 或 GEMINI_API_KEY 才能聽寫，先關閉")
            return
        rec = Recorder()
        down, t0 = False, 0.0
        while True:
            time.sleep(0.03)
            held = all(self.win.key_down(k) for k in keys)
            if held and not down and not self.ptt_busy:
                try:
                    rec.start()
                except Exception as e:
                    print("[按鍵講話] %s" % e)
                    self.app.push_event("note", text="🎙️ " + str(e))
                    time.sleep(3)
                    continue
                down, t0 = True, time.time()
                self.act("【情绪|好奇】【看|鼠标】")
                self.app.push_event("note", text="🎙️ 聽著呢…（放開按鍵就送出）")
            elif down and (not held or time.time() - t0 > 39):
                down = False
                pcm = rec.stop()
                if time.time() - t0 < 0.4:
                    continue
                self.ptt_busy = True
                threading.Thread(target=self._ptt_send, args=(pcm,), daemon=True).start()

    def _ptt_send(self, pcm):
        app = self.app
        try:
            loud, peak = pcm_level(pcm)
            if loud < 3:
                app.push_event("note", text="🎙️ 沒聽到聲音（麥克風太小聲，或 Windows 沒允許桌面程式用麥克風）")
                return
            text, err = app.transcribe(wav_bytes(boost(pcm, peak)))
            text = (text or "").strip()
            if not text:
                app.push_event("note", text="🎙️ " + (("聽寫失敗：" + err) if err else "沒聽清楚，再說一次"))
                return
            print("[按鍵講話] %s" % text[:60])
            if time.time() - getattr(app, "last_poll", 0) < 8:
                app.push_event("ptt_text", text=text)          # 聊天視窗開著：照一般聊天流程（會唸出來）
                return
            r = app.chat(text)                                 # 聊天視窗沒開：直接回、讓她冒泡
            if r.get("raw"):
                app.to_stage(r["raw"])
            elif r.get("error"):
                print("[按鍵講話] %s" % r["error"])
        finally:
            self.ptt_busy = False

    # ======================================================================
    # 聊天指令、HTTP
    # ======================================================================
    def command(self, text):
        t = (text or "").strip()
        if t in ("/今天", "/今日", "/同步"):
            if not self.app.remote.enabled():
                return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "要先在 settings.txt 填 REMOTE_URL／REMOTE_TOKEN"}
            threading.Thread(target=self.brief, daemon=True).start()
            return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "🗓️ 去網頁版拿今天的資料…"}
        if t in ("/游", "/游泳", "/游上去", "/跳", "/跳一跳", "/跳跳"):
            if not self.on["WALK"]:
                return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "settings.txt 的 WALK=0（走動關掉了），她不會動喔"}
            self.force_move = "swim" if "游" in t else "hop"
            return {"lines": [], "raw": "", "spoken": "", "who": "",
                    "note": "🐋 她要游上去了" if self.force_move == "swim" else "🦘 她要跳一跳"}
        if t in ("/走走", "/別走", "/不要走"):
            self.manual_walk = (t == "/走走")
            return {"lines": [], "raw": "", "spoken": "", "who": "",
                    "note": "🚶 她會到處走走（專注時也會）" if self.manual_walk else "🧍 她會乖乖站著（重開 start_ui.bat 恢復）"}
        if t in WEB_CMDS:
            return {"lines": [], "raw": "", "spoken": "", "who": "", "note": self.open_web(WEB_CMDS[t])}
        m = re.match(r"^/翻譯\s+(.+)$", t, re.S)
        if m:
            threading.Thread(target=self.translate, args=(m.group(1),), daemon=True).start()
            return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "📋 翻譯中…"}
        return None

    # ======================================================================
    # 🖥️ 全部功能：用 Edge 小視窗打開手機版（桌面模式），同一份資料
    # ======================================================================
    def open_web(self, feature="menu", size="480,860"):
        """打開「全部功能」視窗。先用桌寵通行碼跟雲端拿一次性通行碼，就不用再輸入網頁密碼。"""
        r = self.app.remote
        if not r.url:
            return "要先在 settings.txt 填 REMOTE_URL（手機網頁版的網址）"
        port = getattr(self.app, "ui_port", 0) or 8765
        frag = urllib.parse.urlencode([("open", feature or "menu"), ("port", str(port)), ("key", self.relay_key)])

        def run():
            path = "/?desk=1"
            if r.token:
                try:
                    res = sc.http_json(r.url + "/api/desk/pass", {}, r._h(), timeout=70)
                    if str(res.get("path") or "").startswith("/desk?code="):
                        path = res["path"]
                except Exception as e:
                    print("[全部功能] 拿不到通行碼（雲端還沒更新到 12/09 版？）：%s。這次要輸入網頁密碼，之後會記住。"
                          % sc.redact(str(e))[:120])
            open_app_window(r.url.rstrip("/") + path + "#" + frag, size)
        threading.Thread(target=run, daemon=True).start()
        name = {"menu": "全部功能", "cal": "行事曆"}.get(feature, feature)
        return "📱 打開「%s」中…（雲端在睡覺的話要等半分鐘）" % name

    def _cors_origin(self, h):
        """只接受自己的網頁版（REMOTE_URL）來的請求。"""
        origin = (h.headers.get("Origin") or "").strip().rstrip("/")
        u = urllib.parse.urlsplit(self.app.remote.url or "")
        mine = ("%s://%s" % (u.scheme, u.netloc)).lower() if u.scheme and u.netloc else ""
        return origin if mine and origin.lower() == mine else ""

    def _cors_send(self, h, code, obj, origin):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else b""
        h.send_response(code)
        if origin:
            h.send_header("Access-Control-Allow-Origin", origin)
            h.send_header("Vary", "Origin")
            h.send_header("Access-Control-Allow-Methods", "POST")
            h.send_header("Access-Control-Allow-Headers", "Content-Type")
            h.send_header("Access-Control-Allow-Private-Network", "true")
            h.send_header("Access-Control-Max-Age", "600")
        if data:
            h.send_header("Content-Type", "application/json; charset=utf-8")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        if data:
            h.wfile.write(data)

    def webline_options(self, h):
        o = self._cors_origin(h)
        self._cors_send(h, 204 if o else 403, None, o)

    def webline(self, h, n):
        """POST /api/webline：「全部功能」視窗裡她講話／做表情 → 桌面上的她跟著動嘴、換表情。"""
        o = self._cors_origin(h)
        if not o:
            return self._cors_send(h, 403, {"error": "forbidden"}, "")
        if n <= 0 or n > 8000:
            return self._cors_send(h, 400, {"error": "bad length"}, o)
        try:
            data = json.loads(h.rfile.read(n).decode("utf-8"))
        except Exception:
            return self._cors_send(h, 400, {"error": "bad json"}, o)
        if not hmac.compare_digest(str(data.get("key") or "").encode(), self.relay_key.encode()):
            return self._cors_send(h, 401, {"error": "unauthorized"}, o)
        raw = str(data.get("raw") or "")[:600]
        text = re.sub(r"【[^】]*】", "", str(data.get("text") or ""))[:300].strip()
        if raw:
            threading.Thread(target=self.act, args=(raw,), daemon=True).start()
        if text:
            self.web_seq += 1
            threading.Thread(target=self._web_mouth, args=(text, self.web_seq), daemon=True).start()
        return self._cors_send(h, 200, {"ok": True}, o)

    def _web_mouth(self, text, seq):
        for c in mouth_chunks(text):
            if seq != self.web_seq:
                return                          # 她已經講下一句了
            self.app.mouth_say(c)
            time.sleep(min(4.2, 0.3 + len(c) * 0.19))

    def handle_post(self, h, path, data):
        if path == "/api/desk/embed":           # 聊天視窗的 ☰：功能直接在視窗裡打開（iframe）
            r = self.app.remote
            if not r.url:
                return h._json({"error": "要先在 settings.txt 填 REMOTE_URL（手機網頁版的網址）"}, 400) or True
            path_ = "/?desk=1&embed=1"
            if r.token:
                try:
                    res = sc.http_json(r.url + "/api/desk/pass", {}, r._h(), timeout=70)
                    if str(res.get("path") or "").startswith("/desk?code="):
                        path_ = res["path"] + "&embed=1"
                except Exception as e:
                    print("[全部功能] 拿不到通行碼（雲端還沒更新？）：%s" % sc.redact(str(e))[:120])
            port = getattr(self.app, "ui_port", 0) or 8765
            frag = urllib.parse.urlencode([("port", str(port)), ("key", self.relay_key)])
            u = urllib.parse.urlsplit(r.url)
            return h._json({"url": r.url.rstrip("/") + path_ + "#" + frag,
                            "origin": "%s://%s" % (u.scheme, u.netloc)}) or True
        if path == "/api/desk/open":            # 聊天視窗 ☰、系統匣小魚
            feature = str(data.get("open") or "menu")[:20]
            return h._json({"ok": True, "note": self.open_web(feature)}) or True
        if path == "/api/desk/translate":
            text = str(data.get("text") or "")[:4000]
            if not text.strip():
                h._json({"error": "沒有文字"}, 400)
                return True
            self.clip_pending = None
            threading.Thread(target=self.translate, args=(text,), daemon=True).start()
            h._json({"ok": True, "note": "📋 翻譯中…"})
            return True
        if path == "/api/desk/rem":
            op = str(data.get("op") or "")
            if op not in ("done", "snooze"):
                h._json({"error": "bad op"}, 400)
                return True
            body = {"op": op, "id": str(data.get("id") or "")[:40]}
            if op == "snooze":
                body["minutes"] = int(data.get("minutes") or 30)
            try:
                r = self._get_any("/api/reminders", body=body)
                h._json({"ok": True, "note": r.get("message") or "好了"})
            except Exception as e:
                h._json({"error": sc.redact(str(e))[:160]}, 502)
            return True
        return False
