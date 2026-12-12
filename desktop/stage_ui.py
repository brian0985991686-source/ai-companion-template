# -*- coding: utf-8 -*-
"""
桌寵聊天視窗（精緻版）  stage_ui.py

跟 stage_chat.py 一樣的大腦（雲端角色優先、失敗退回本機 LLM），但是：
  * 用一個漂亮的聊天視窗（Edge 無邊框視窗，不是黑色命令列）
  * 她回話時會「出聲」（瀏覽器內建語音，預設選 zh-TW 的 HsiaoChen，跟 Discord 機器人同一個聲線）
  * 可以按麥克風對她說話（瀏覽器內建語音辨識）
  * 每小時整點叫你喝水（跟 Discord 一樣 9～22 點），她會同時做表情、說話

只用 Python 標準函式庫。用法：  python stage_ui.py        （或雙擊 start_ui.bat）
settings.txt 可選設定：
    UI_PORT=8765          聊天視窗的本機連接埠（改了的話麥克風權限要重新允許一次）
    UI_BROWSER=edge       edge（預設）／default（用預設瀏覽器）／none（不要自動開）
    WATER_REMINDER=1      0＝關閉喝水提醒
    WATER_START=9         幾點開始
    WATER_END=22          幾點結束
    LOOK=1                0＝關閉截圖鍵（她腳下的 📷）
    LOOK_MODEL=           看螢幕用的 Gemini 模型（留空＝用 GEMINI_MODEL 的第一個）
    LOOK_ORDER=gemini,groq   看螢幕走哪些家（預設只有這兩家；可加 openrouter,mistral,nvidia，
                          但免費方案可能拿你的輸入去訓練／留存，螢幕截圖很私密，請自己判斷）
    LOOK_GROQ_MODEL=      各家看圖模型可覆蓋：LOOK_MISTRAL_MODEL、LOOK_OPENROUTER_MODEL、LOOK_NVIDIA_MODEL
    LOOK_WIDTH=1024       截圖縮到多寬再送出（越小越省額度、也越看不清小字）
    EDGE_VOICE=zh-TW-HsiaoChenNeural   裝了 edge-tts 時用的聲線
    EDGE_RATE=+0%
    PROACTIVE=1           0＝關閉「久沒理她就來找你」
    PROACTIVE_MINUTES=90

  本機 GPT-SoVITS 語音（可選；沒填就用瀏覽器語音，連不上也會自動退回）：
    TTS_URL=http://127.0.0.1:9880     GPT-SoVITS api_v2.py 的位址
    TTS_REF=D:\\參考音檔\\ref.wav        參考音檔（3～10 秒）
    TTS_PROMPT=參考音檔裡說的那句話    要和音檔內容一致
    TTS_PROMPT_LANG=zh                參考音檔的語言：zh 或 ja
    TTS_TEXT_LANG=zh                  要念的語言；填 ja 會先把台詞送去 Google 翻成日文（隱私見說明）
    TTS_SPEED=1.0

  桌面新功能（desktop_life.py；每個都能在 settings.txt 填 0 關掉，詳見那個檔案最上面）：
    FOCUS=1  SIT_REMIND=1  DROP=1  CLIPBOARD=1  WALK=1  TIME_LOOK=1  GREET=1  SYNC=1  PTT=1
    WEB_TOKEN=            網頁版登入密碼（同步記帳、待辦、好感度要它）
    PTT_KEY=f8            按住講話的鍵
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import base64
import hashlib
import hmac
import json
import tempfile
import urllib.parse
import urllib.request
import os
import random
import re
import secrets
import subprocess
import sys
import threading
import time
import struct
import webbrowser
import zlib
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import stage_chat as sc
try:
    import media_tools as mt          # 出圖／梗圖／撈影片（ComfyUI、YouTube 官方 API）
except Exception as _e:              # 檔案沒放或壞掉也不影響聊天
    print("[出圖功能沒載入] %s" % _e)
    mt = None
try:
    import endocrine as en            # 內分泌系統（改寫自 dsh-fatfish-endocrine）
except Exception as _e:
    print("[內分泌系統沒載入] %s" % _e)
    en = None
try:
    import desktop_life as dl         # 住在桌面：專注陪伴、久坐、拖檔案、剪貼簿翻譯、走動、換裝、開關機、網頁同步、按鍵講話
except Exception as _e:
    dl = None
    print("[桌面功能沒載入] %s" % _e)
try:
    import extras as ex               # 記憶星圖、心情、陪看、擲骰主動搭話（改寫自 Yuuyuko-uu 的 DSH 外掛）
except Exception as _e:
    print("[記憶星圖／心情／陪看沒載入] %s" % _e)
    ex = None
MEME_TAG_RE = re.compile(r"\[MEME:\s*([^\]]*)\]", re.IGNORECASE)

TW = timezone(timedelta(hours=8))

# 跟 Discord 機器人（bot.py）同一組喝水台詞
WATER_LINES = [
    "喝水了沒？",
    f"{_PU}，水杯拿起來，現在。",
    "又一小時了欸，去喝水。",
    "你是不是又忘記了，喝水啦。",
    "喂，水。不要跟我說等一下。",
    "再不喝水你會變魚乾喔。",
    "我猜你一整個小時都沒喝，對吧。去喝。",
    "喝口水再繼續，不差那一分鐘。",
]
WATER_EMOTIONS = ["傲娇", "撒娇", "生气"]
# 久沒理她時主動來找你（固定台詞，不呼叫 LLM、不進共用記憶）
MISS_LINES = [
    "人呢？",
    f"{_PU}，你是不是忘記我還在這裡。",
    "喂，不理我是吧。",
    "再不理我，我就一直吵到你回為止。",
    "你在忙什麼，比我還重要嗎。",
    "過來陪我一下，不准拒絕。",
]
MISS_EMOTIONS = ["委屈", "生气", "撒娇"]
MAX_BODY = 4000


def strip_for_voice(text):
    text = sc.BLOCK_RE.sub("", text or "")
    return re.sub(r"[*_`#>~]+", "", text).strip()


def now_text():
    """【現在時間】台灣時間（日期、星期、幾點）。雲端模式時 Render 那邊自己會加。"""
    n = datetime.now(timezone(timedelta(hours=8)))
    h = n.hour
    part = ("凌晨" if h < 5 else "早上" if h < 11 else "中午" if h < 13 else
            "下午" if h < 18 else "晚上")
    return ("【現在時間】台灣時間 %d年%d月%d日（星期%s）%s %d:%02d（24 小時制 %02d:%02d）。"
            "說早安晚安、吃飯、睡覺、星期幾、幾點這類事就照這個時間；沒被問就不用特別報時。"
            % (n.year, n.month, n.day, "一二三四五六日"[n.weekday()], part, h % 12 or 12, n.minute,
               h, n.minute))


class LocalTTS:
    """本機 GPT-SoVITS（api_v2.py）：POST /tts 回傳 wav。出錯一律回 None，由瀏覽器退回內建語音。"""

    def __init__(self, cfg):
        self.url = (cfg.get("TTS_URL") or "").strip().rstrip("/")
        self.ref = (cfg.get("TTS_REF") or "").strip().strip('"')
        self.prompt = (cfg.get("TTS_PROMPT") or "").strip()
        self.prompt_lang = (cfg.get("TTS_PROMPT_LANG") or "zh").strip().lower()
        self.text_lang = (cfg.get("TTS_TEXT_LANG") or "zh").strip().lower()
        try:
            self.speed = float(cfg.get("TTS_SPEED") or 1.0)
        except ValueError:
            self.speed = 1.0
        self.cache = Path(tempfile.gettempdir()) / "dafeiyu-ui-tts"
        self.lock = threading.Lock()
        self.warned = False
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 本機位址不走系統代理

    def problem(self):
        if not self.url:
            return None
        if not self.url.startswith(("http://127.0.0.1", "http://localhost")):
            return "TTS_URL 只允許本機位址（http://127.0.0.1:9880）。"
        if not self.ref or not os.path.isfile(self.ref):
            return "TTS_REF 找不到參考音檔：%s" % (self.ref or "（沒填）")
        if not self.prompt:
            return "TTS_PROMPT 沒填：GPT-SoVITS 需要參考音檔裡說的那句話。"
        return None

    def enabled(self):
        return bool(self.url) and not self.problem()

    def _translate_ja(self, text):
        q = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=zh-CN&tl=ja&dt=t&q=" + urllib.parse.quote(text)
        req = urllib.request.Request(q, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8"))
        return "".join(p[0] for p in data[0] if p and p[0]).strip()

    def synth(self, text):
        plain = strip_for_voice(text)
        if not plain or len(plain) > 120:
            return None
        try:
            spoken = plain
            if self.text_lang == "ja":
                spoken = self._translate_ja(plain)
                if not spoken:
                    return None
            key = hashlib.sha1("|".join([spoken, self.text_lang, self.prompt_lang, self.prompt, self.ref,
                                         "%.2f" % self.speed]).encode("utf-8")).hexdigest()[:20]
            f = self.cache / (key + ".wav")
            if f.exists() and f.stat().st_size > 1000:
                return f.read_bytes()
            body = json.dumps({
                "text": spoken, "text_lang": self.text_lang, "ref_audio_path": self.ref,
                "prompt_text": self.prompt, "prompt_lang": self.prompt_lang,
                "top_k": 10, "top_p": 1, "temperature": 0.7, "text_split_method": "cut5",
                "batch_size": 1, "speed_factor": self.speed, "media_type": "wav",
                "streaming_mode": False, "parallel_infer": True, "repetition_penalty": 1.35,
            }).encode("utf-8")
            with self.lock:                                   # 一次只合成一句
                req = urllib.request.Request(self.url + "/tts", body, {"Content-Type": "application/json"})
                with self.opener.open(req, timeout=60) as r:
                    audio = r.read()
            if len(audio) < 1000:
                return None
            self.cache.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.write_bytes(audio)
            tmp.replace(f)
            self.warned = False
            return audio
        except Exception as e:
            if not self.warned:
                self.warned = True
                print("[本機語音失敗，改用瀏覽器語音] %s" % sc.redact(str(e))[:160])
            return None


class EdgeTTS:
    """有裝 edge-tts（pip install edge-tts）時，用微軟神經語音合成，不靠瀏覽器內建聲音。"""

    def __init__(self, cfg):
        self.voice = (cfg.get("EDGE_VOICE") or "zh-TW-HsiaoChenNeural").strip()
        self.rate = (cfg.get("EDGE_RATE") or "+0%").strip()
        try:
            import edge_tts  # noqa: F401
            self.ok = True
        except Exception:
            self.ok = False
        self.cache = Path(tempfile.gettempdir()) / "dafeiyu-ui-edge"
        self.warned = False

    def available(self):
        return self.ok

    def synth(self, text):
        plain = strip_for_voice(text)
        if not self.ok or not plain or len(plain) > 200:
            return None
        key = hashlib.sha1(("|".join([plain, self.voice, self.rate])).encode("utf-8")).hexdigest()[:20]
        f = self.cache / (key + ".mp3")
        try:
            if f.exists() and f.stat().st_size > 500:
                return f.read_bytes()
            import edge_tts

            async def go():
                data = b""
                async for ch in edge_tts.Communicate(plain, self.voice, rate=self.rate).stream():
                    if ch.get("type") == "audio":
                        data += ch["data"]
                return data

            audio = asyncio.run(go())
            if len(audio) < 500:
                return None
            self.cache.mkdir(parents=True, exist_ok=True)
            f.write_bytes(audio)
            self.warned = False
            return audio
        except Exception as e:
            if not self.warned:
                self.warned = True
                print("[edge-tts 失敗，改用瀏覽器語音] %s" % str(e)[:160])
            return None


def bgra_to_png(raw, w, h):
    """BGRA 像素 → PNG（純標準函式庫）。"""
    rows = []
    for y in range(h):
        px = raw[y * w * 4:(y + 1) * w * 4]
        row = bytearray(1 + w * 3)
        row[1::3] = px[2::4]
        row[2::3] = px[1::4]
        row[3::3] = px[0::4]
        rows.append(bytes(row))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))


def capture_png(max_w=1280):
    """截主螢幕（縮到最寬 max_w），回傳 PNG。只支援 Windows；不存檔。"""
    if os.name != "nt":
        raise RuntimeError("截圖只支援 Windows")
    import ctypes
    from ctypes import wintypes
    user32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
    vp = ctypes.c_void_p
    user32.GetDC.restype = vp
    user32.GetDC.argtypes = [vp]
    user32.ReleaseDC.argtypes = [vp, vp]
    gdi.CreateCompatibleDC.restype = vp
    gdi.CreateCompatibleDC.argtypes = [vp]
    gdi.CreateCompatibleBitmap.restype = vp
    gdi.CreateCompatibleBitmap.argtypes = [vp, ctypes.c_int, ctypes.c_int]
    gdi.SelectObject.restype = vp
    gdi.SelectObject.argtypes = [vp, vp]
    gdi.StretchBlt.argtypes = [vp, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               vp, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi.GetDIBits.argtypes = [vp, vp, wintypes.UINT, wintypes.UINT, vp, vp, wintypes.UINT]
    gdi.DeleteObject.argtypes = [vp]
    gdi.DeleteDC.argtypes = [vp]
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    tw = min(sw, max_w)
    th = max(1, int(sh * tw / sw))

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    hdc = user32.GetDC(None)
    mdc = gdi.CreateCompatibleDC(hdc)
    bmp = gdi.CreateCompatibleBitmap(hdc, tw, th)
    old = gdi.SelectObject(mdc, bmp)
    try:
        gdi.SetStretchBltMode(mdc, 4)                                   # HALFTONE：縮圖比較清楚
        if not gdi.StretchBlt(mdc, 0, 0, tw, th, hdc, 0, 0, sw, sh, 0x00CC0020 | 0x40000000):
            raise RuntimeError("截圖失敗（StretchBlt）")
        bih = BIH(40, tw, -th, 1, 32, 0, 0, 0, 0, 0, 0)                 # 負高度＝由上而下
        buf = ctypes.create_string_buffer(tw * th * 4)
        if not gdi.GetDIBits(mdc, bmp, 0, th, buf, ctypes.byref(bih), 0):
            raise RuntimeError("截圖失敗（GetDIBits）")
        return bgra_to_png(buf.raw, tw, th)
    finally:
        gdi.SelectObject(mdc, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mdc)
        user32.ReleaseDC(None, hdc)


# Whisper 在沒聽清楚時常編出的「影片片尾字幕」，一律當作沒聽到
HALLUCINATIONS = ("作詞", "作曲", "編曲", "初音ミク", "初音未來", "ご視聴", "ご覧いただき", "チャンネル登録",
                  "字幕由", "字幕提供", "字幕志愿者", "Amara.org", "请不吝点赞", "請不吝點贊", "订阅", "訂閱",
                  "感谢观看", "感謝觀看", "谢谢观看", "謝謝觀看", "下集再见", "下期再見", "Thanks for watching",
                  "Thank you for watching", "MBC", "明镜", "明鏡")


def clean_transcript(text):
    t = (text or "").strip()
    if not t:
        return ""
    if any(h.lower() in t.lower() for h in HALLUCINATIONS):
        return ""
    # 全是假名（日文）但我們說的是中文：多半是幻聽
    kana = sum(1 for ch in t if "\u3040" <= ch <= "\u30ff")
    cjk = sum(1 for ch in t if "\u4e00" <= ch <= "\u9fff")
    if kana and kana >= cjk:
        return ""
    return t


def whisper_text(data):
    """verbose_json：丟掉 Whisper 自己都不確定的片段（沒人聲機率高、信心很低、重複幻聽）。"""
    segs = data.get("segments")
    if not isinstance(segs, list):
        return clean_transcript(data.get("text"))
    keep = []
    for sg in segs:
        nsp = sg.get("no_speech_prob", 0) or 0
        lp = sg.get("avg_logprob", 0) or 0
        cr = sg.get("compression_ratio", 1) or 1
        if (nsp > 0.6 and lp < -1.0) or lp < -1.5 or cr > 2.4:
            continue
        keep.append(sg.get("text", ""))
    return clean_transcript("".join(keep))


def multipart(fields, files):
    b = "----dafeiyu" + secrets.token_hex(8)
    out = []
    for k, v in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8"))
    for k, (fn, ctype, data) in files.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                    % (b, k, fn, ctype)).encode("utf-8") + data + b"\r\n")
    out.append(("--%s--\r\n" % b).encode("utf-8"))
    return b"".join(out), "multipart/form-data; boundary=" + b


def to_int(v, d):
    try:
        return int(str(v).strip())
    except Exception:
        return d


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        sc.DELIVER_MODE = "split" if cfg.get("DELIVER_MODE", "whole").strip().lower() == "split" else "whole"
        for n in sc.KNOWN:
            for suf in ("", "_2", "_3", "_4", "_5"):
                v = cfg.get(n.upper() + "_API_KEY" + suf, "")
                if v:
                    sc._SECRETS.append(v)
        self.stage = sc.Stage(cfg.get("STAGE_DIR") or None)
        self.brain = sc.Brain(cfg)
        _ask = self.brain.ask
        self.brain.ask = lambda system, history: _ask((system or "") + "\n\n" + now_text(), history)   # 本機每次問 AI 都附上現在時間
        self.remote = sc.Remote(cfg)
        if not hasattr(self.remote, "problem"):      # 舊版 stage_chat.py 沒有這個檢查
            self.remote.problem = lambda: None
        self.tts = LocalTTS(cfg)
        self.edge = EdgeTTS(cfg)
        self.look_on = cfg.get("LOOK", "1").strip().lower() not in ("0", "false", "off", "no")
        self.look_model = (cfg.get("LOOK_MODEL") or "").strip()
        self.last_look = 0.0
        self.system = sc.load_persona() + "\n\n" + sc.GRAMMAR
        self.history = []
        self.lock = threading.Lock()          # 一次只處理一句，記憶順序才不會亂
        self.token = secrets.token_urlsafe(16)
        self.events = []
        self.ev_id = 0
        self.ev_lock = threading.Lock()
        self.stage_ok = False
        self.water_on = cfg.get("WATER_REMINDER", "1").strip().lower() not in ("0", "false", "off", "no")
        self.water_start = to_int(cfg.get("WATER_START"), 9)
        self.water_end = to_int(cfg.get("WATER_END"), 22)
        self.miss_on = cfg.get("PROACTIVE", "1").strip().lower() not in ("0", "false", "off", "no")
        self.miss_min = max(10, to_int(cfg.get("PROACTIVE_MINUTES"), 90))
        self.last_active = time.time()
        self.miss_streak = 0
        self.base_grammar = sc.GRAMMAR
        self.media = None
        if mt is not None:
            try:
                self.media = mt.Media(cfg, self.brain)
            except Exception as e:
                print("[出圖功能沒載入] %s" % e)
        self.endo = None
        if en is not None and cfg.get("ENDOCRINE", "1").strip().lower() not in ("0", "false", "off", "no"):
            try:
                self.endo = en.Endocrine(cfg)
            except Exception as e:
                print("[內分泌系統沒載入] %s" % e)
        self.meme_auto = cfg.get("MEME_AUTO", "0").strip().lower() in ("1", "true", "on", "yes")
        # 貼圖像真人：settings.txt 的 STICKER_FREQ（0～100，預設 12）＝冷卻過後這句「可以考慮」傳的機率；
        # 傳完至少隔 6 句。0＝不主動傳（叫她傳還是會傳）。
        self.sticker_freq = max(0, min(100, to_int(cfg.get("STICKER_FREQ"), 12)))
        self.since_sticker = 99
        self.desk = None                      # desktop_life.DesktopLife（main() 裡建立）
        self.last_poll = 0.0                  # 聊天視窗最後一次來拿事件的時間
        self.extras = None
        if ex is not None:
            try:
                self.extras = ex.Extras(self, cfg)
            except Exception as e:
                print("[記憶星圖／心情／陪看沒載入] %s" % e)

    # ---- 她（Demo.exe）----
    def connect_stage(self):
        try:
            self.stage_ok = bool(self.stage.connect(launch=True))
        except sc.StageError as e:
            print("[她] %s" % e)
            self.stage_ok = False

    def mouth_say(self, text):
        """👄 講話動嘴：聊天視窗念到哪一段，就把那一段用 say 丟給桌面上的她（她冒泡時會跟著動嘴）。
        settings.txt 的 MOUTH_SYNC=0 可以關掉。"""
        if str(self.cfg.get("MOUTH_SYNC", "1")).strip() == "0":
            return False
        try:
            if not self.stage.ep and not self.stage.refresh():
                return False
            ms = int(min(4200, 300 + len(text) * 190))
            self.stage.action("say", text=text, ms=ms, priority="NORMAL")
            return True
        except Exception as e:
            print("[動嘴失敗] %s" % str(e)[:120])
            return False

    def to_stage(self, raw):
        try:
            if not self.stage.ep and not self.stage.refresh():
                self.stage.connect(launch=False)
            sc.deliver(self.stage, raw, echo=False)
            self.stage_ok = True
            return True
        except Exception as e:
            self.stage_ok = False
            print("[推給她失敗] %s" % sc.redact(str(e))[:160])
            try:
                self.stage.refresh()
            except Exception:
                pass
            return False

    # ---- 事件（給瀏覽器輪詢）----
    def push_event(self, kind, **kw):
        with self.ev_lock:
            self.ev_id += 1
            self.events.append(dict(id=self.ev_id, kind=kind, **kw))
            del self.events[:-30]
            return self.ev_id

    def events_after(self, after):
        with self.ev_lock:
            return self.ev_id, [e for e in self.events if e["id"] > after]

    def tts_on(self):
        return self.tts.enabled() or self.edge.available()

    def tts_synth(self, text):
        """回傳 (音訊, mime)；GPT-SoVITS 優先，其次 edge-tts；都不行回 (None, '')。"""
        if self.tts.enabled():
            a = self.tts.synth(text)
            if a:
                return a, "audio/wav"
        if self.edge.available():
            a = self.edge.synth(text)
            if a:
                return a, "audio/mpeg"
        return None, ""

    def _keys_of(self, name):
        return [k for _, k in self.brain._keys(name)]

    def stt_on(self):
        return bool(self._keys_of("groq") or self._keys_of("gemini"))

    def transcribe(self, wav):
        """Groq Whisper 優先，失敗再用 Gemini 聽寫。回傳 (文字, 錯誤)。"""
        errs = []
        for key in self._keys_of("groq"):
            try:
                body, ctype = multipart(
                    {"model": "whisper-large-v3-turbo", "language": "zh", "response_format": "verbose_json",
                     "temperature": "0"},
                    {"file": ("voice.wav", "audio/wav", wav)})
                req = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", body,
                                             {"Authorization": "Bearer " + key, "Content-Type": ctype,
                                              "User-Agent": "dafeiyu-stage-ui/1.0"})
                with urllib.request.urlopen(req, timeout=40) as r:
                    return whisper_text(json.loads(r.read().decode("utf-8"))), ""
            except Exception as e:
                errs.append("groq: " + sc.redact(str(e))[:100])
        for key in self._keys_of("gemini"):
            try:
                model = self.look_model or sc.split_models(self.brain.cfg.get("GEMINI_MODEL", "") or sc.DEFAULT_MODELS["gemini"])[0]
                r = sc.http_json("%s/models/%s:generateContent" % (sc.GEMINI_BASE, model), {
                    "contents": [{"role": "user", "parts": [
                        {"text": "逐字轉寫這段音訊，用繁體中文，只輸出說話內容；沒有人聲就輸出空白。"},
                        {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}}]}],
                    "generationConfig": {"temperature": 0, "maxOutputTokens": 300}},
                    {"x-goog-api-key": key}, timeout=40)
                parts = r["candidates"][0]["content"]["parts"]
                return clean_transcript("".join(p.get("text", "") for p in parts)), ""
            except Exception as e:
                errs.append("gemini: " + sc.redact(str(e))[:100])
        return "", "；".join(errs) or "沒有 Groq 或 Gemini 金鑰"

    # ---- 看螢幕 ----
    # 每家預設的「看圖」模型（可用 LOOK_<家>_MODEL 覆蓋；NVIDIA 沒有預設，要自己填才會用）
    VISION_DEFAULTS = {"groq": "meta-llama/llama-4-scout-17b-16e-instruct",
                       "mistral": "mistral-small-latest", "openrouter": "openrouter/free", "nvidia": ""}

    def look_order(self):
        order = [x.strip().lower() for x in (self.brain.cfg.get("LOOK_ORDER") or "gemini,groq").split(",") if x.strip()]
        return [o for o in order if o in sc.KNOWN]

    def _vision_models(self, name):
        if name == "gemini":
            return [self.look_model] if self.look_model else sc.split_models(
                self.brain.cfg.get("GEMINI_MODEL", "") or sc.DEFAULT_MODELS["gemini"])
        m = (self.brain.cfg.get("LOOK_%s_MODEL" % name.upper()) or self.VISION_DEFAULTS.get(name, "")).strip()
        return sc.split_models(m)

    def _vision_call(self, name, key, model, b64, prompt):
        if name == "gemini":
            r = sc.http_json("%s/models/%s:generateContent" % (sc.GEMINI_BASE, model), {
                "systemInstruction": {"parts": [{"text": self.system}]},
                "contents": [{"role": "user", "parts": [
                    {"inline_data": {"mime_type": "image/png", "data": b64}}, {"text": prompt}]}],
                "generationConfig": {"temperature": 0.9, "maxOutputTokens": 600}},
                {"x-goog-api-key": key}, timeout=60)
            parts = r["candidates"][0]["content"]["parts"]
            return sc.THINK_RE.sub("", "".join(p.get("text", "") for p in parts)).strip()
        body = {"model": model, "temperature": 0.9, "max_tokens": 500,
                "messages": [{"role": "system", "content": self.system},
                             {"role": "user", "content": [
                                 {"type": "text", "text": prompt},
                                 {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}]}]}
        if name == "openrouter":
            body["reasoning"] = {"effort": "low", "exclude": True}
            body["max_tokens"] = 1000
        r = sc.http_json(sc.OPENAI_BASES[name] + "/chat/completions", body, {"Authorization": "Bearer " + key}, timeout=60)
        c = r["choices"][0]["message"]["content"]
        if isinstance(c, list):
            c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
        return sc.THINK_RE.sub("", c or "").strip()

    def look(self):
        if not self.look_on:
            return {"error": "截圖功能已關閉（settings.txt 的 LOOK=0）"}
        plan = [(n, k, m) for n in self.look_order() for k in self._keys_of(n) for m in self._vision_models(n)]
        if not plan:
            return {"error": "看螢幕需要 Gemini 或 Groq 的金鑰（settings.txt）；其他家要在 LOOK_ORDER 裡加上才會用"}
        if time.time() - self.last_look < 5:
            return {"error": "太快了，等幾秒再按"}
        if not self.lock.acquire(blocking=False):
            return {"error": "她正在回話，等一下再按"}
        try:
            self.last_look = time.time()
            self.last_active = time.time()
            self.miss_streak = 0
            png = capture_png(to_int(self.brain.cfg.get("LOOK_WIDTH"), 1024))
            b64 = base64.b64encode(png).decode("ascii")
            prompt = (f"（{_PU}按了截圖鍵，讓你看他現在的螢幕。）用你的口氣，一到兩句短句說說他在做什麼——"
                      "可以管他、吐槽、關心他。不要列清單，不要逐項描述畫面；"
                      "如果看到密碼、帳號、銀行或私人訊息，絕對不要唸出內容，只當作沒看到那部分。")
            errs, reply, who = [], None, ""
            for name, key, model in plan:
                if any(e.startswith(name + "/" + model + ":") and ("401" in e or "403" in e) for e in errs):
                    continue                                           # 這家金鑰被拒，不要每個模型都撞一次
                try:
                    reply = self._vision_call(name, key, model, b64, prompt)
                    if reply:
                        who = "%s/%s" % (name, model)
                        break
                    errs.append("%s/%s: 空回覆" % (name, model))
                except Exception as e:
                    errs.append("%s/%s: %s" % (name, model, sc.redact(str(e))[:90]))
            if not reply:
                return {"error": "看不了螢幕：" + "；".join(errs[-2:] or ["模型沒回內容"])}
            self.history.append({"role": "user", "content": "（我按了截圖鍵，讓你看我的螢幕）"})
            self.history.append({"role": "assistant", "content": reply})
            del self.history[:-14]
        except Exception as e:
            return {"error": "截圖失敗：" + str(e)[:120]}
        finally:
            self.lock.release()
        lines = self.display_lines(reply)
        self.to_stage(reply)
        self.push_event("say", text="\n".join(lines), lines=lines, spoken=speech_join(lines),
                        tag="👀 看了你的螢幕（%s）" % who, staged=True)
        print("[看螢幕] %s：%s" % (who, " ".join(lines)[:70]))
        return {"ok": True}

    def mode(self):
        if self.remote.enabled() and not self.remote.problem():
            return "cloud"
        return "local" if self.brain.ready() else "none"

    # ---- 聊天 ----
    @staticmethod
    def display_lines(reply):
        text = sc.BLOCK_RE.sub("", reply or "")
        text = re.sub(r"[*_`#>~]+", "", text)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
        return [ln for ln in lines if ln][:3] or ["……"]

    def chat(self, text):
        text = (text or "").strip()
        if not text or len(text) > 600:
            return {"error": "訊息要在 1～600 字之間。"}
        self.last_active = time.time()
        self.miss_streak = 0
        if re.match(r"^[/!！](?:偷偷|偷餵|偷藥|偷加)", text) and self.endo is None:
            return {"lines": [], "raw": "", "spoken": "", "who": "", "note": "🤫 身體系統沒開（settings.txt 的 ENDOCRINE=0），沒有加。"}
        if self.extras is not None:
            r = self.extras.command(text)
            if r and r.get("_feed"):
                text = r["_feed"]                    # 雲端那份身體已經餵了，接下來讓她自己回
            elif r:
                return r
        if self.media is not None:
            kind, arg = mt.parse_command(text)
            if kind:
                try:
                    return self.media_cmd(kind, arg)
                except Exception as e:
                    print("[出圖／梗圖／影片失敗] %s" % e)
                    return self._reply("【情绪|委屈】這個我弄不出來……（%s）" % str(e)[:160])
        if self.endo is not None:
            kind, arg = self.endo.parse(text)
            if kind == "drug":
                did = self.endo.drug_of(arg)
                r = self.endo.take_drug(did) if did else None
                if not r:
                    return self._reply("【情绪|嫌弃】這是什麼，我不吃。（可以給：大白飯、滷肉飯、珍珠奶茶、炸雞排、蛋糕、咖啡、熱牛奶……）")
                text = en.feed_text(r)               # 讓她知道你給了什麼，用她自己的話回
                kind = None
            if kind:
                return self.endo_cmd(kind, arg)
            self.endo.on_chat()
        hints = []
        if self.extras is not None:
            try:
                hints.append(self.extras.prompt(text))       # 記憶放最前面，才不會被長度上限切掉
            except Exception as e:
                print("[記憶／心情] %s" % e)
        self.since_sticker += 1
        sticker_ok = (self.media is not None and self.sticker_freq > 0 and self.since_sticker > 6
                      and random.random() * 100 < self.sticker_freq)
        if sticker_ok:
            try:
                h = self.media.memes.hint()
                if h:
                    hints.append(h + "\n【這一句可以傳，但不是一定要】真人聊天很少傳貼圖。只有現在的心情和氣氛真的很適合、"
                                 "妳自己很想丟一張的時候才傳；沒有特別感覺就不要傳，正常講話就好。")
            except Exception:
                pass
        if self.endo is not None and not (self.extras is not None and self.extras.remote_ok()):
            try:
                hints.append(self.endo.prompt_text())       # 雲端模式時 Render 會自己加身體狀態
            except Exception as e:
                print("[內分泌] %s" % e)
        hint = "\n".join(h for h in hints if h)[:3400]
        sc.GRAMMAR = self.base_grammar + ("\n" + hint if hint else "")     # 雲端那邊也看得到梗圖清單
        self.system = sc.load_persona() + "\n\n" + sc.GRAMMAR
        with self.lock:
            if text == "/water":
                self.water()
                return {"lines": [], "raw": "", "spoken": "", "who": "喝水提醒測試"}
            reply, who, err = None, "", ""
            if self.remote.enabled():
                if self.remote.problem():
                    err = self.remote.problem()
                else:
                    try:
                        reply, who = self.remote.ask(text)
                        who = "雲端 " + who
                    except sc.LLMError as e:
                        err = "雲端沒回應：" + sc.redact(str(e))[:120]
                        print("[雲端沒回應] %s" % sc.redact(str(e))[:200])
            if reply is None and self.brain.ready():
                self.history.append({"role": "user", "content": text})
                try:
                    who, reply = self.brain.ask(self.system, self.history[-14:])
                    self.history.append({"role": "assistant", "content": reply})
                    del self.history[:-14]
                    if err:
                        who += "（本機，不進共用記憶）"
                except sc.LLMError as e:
                    self.history.pop()
                    err = sc.redact(str(e))[:240]
                    tip = sc.explain(str(e))
                    if tip:
                        err += "\n" + tip
                    reply = None
            if reply is None:
                return {"error": err or "沒有可用的 LLM：請在 settings.txt 填金鑰，或填 REMOTE_URL / REMOTE_TOKEN。"}
        if self.extras is not None:
            reply = self.extras.after_reply(text, reply)        # 拿掉【记忆|…】並記下、背景判心情
        image = None
        m = MEME_TAG_RE.search(reply or "")
        if m and sticker_ok and self.media is not None:       # 這句沒開放就不傳（把標記拿掉）
            it = self.media.memes.get(m.group(1))
            if it:
                image = self.media.meme_payload(it)
                self.since_sticker = 0
        reply = MEME_TAG_RE.sub("", reply or "")
        lines = self.display_lines(reply)
        return {"lines": lines, "raw": reply, "spoken": speech_join(lines), "who": who, "image": image}

    # ---- 出圖／梗圖／撈影片 ----
    def _reply(self, raw, **extra):
        lines = self.display_lines(raw)
        out = {"lines": lines, "raw": raw, "spoken": speech_join(lines), "who": ""}
        out.update(extra)
        return out

    def media_cmd(self, kind, arg):
        md = self.media
        if kind == "meme_list":
            items = md.memes.all()
            if not items:
                return self._reply("【情绪|嫌弃】梗圖庫還是空的。叫我「做一張梗圖」，或把圖片丟進「梗圖」資料夾。")
            return self._reply("【情绪|得意】我的梗圖庫，共 %d 張，最新的在這。" % len(items),
                               gallery=[md.meme_payload(it) for it in items[-12:]])
        if kind == "meme_send":
            self.since_sticker = 0
            it = md.memes.pick(arg)
            if it:
                return self._reply(random.choice(["【动作|捂嘴偷笑】喏，給你。", "【情绪|得意】這張剛好。", "【情绪|傲娇】拿去，不用謝。"]),
                                   image=md.meme_payload(it))
            kind = "meme_make"                       # 庫是空的 → 自己做一張
        if kind == "video":
            if not arg:
                return self._reply("【情绪|好奇】要撈什麼影片？說「撈影片 關鍵字」。")
            items, fallback = mt.search_videos(arg, self.cfg)
            if fallback:
                return self._reply("【情绪|嫌弃】撈不到（沒設 YOUTUBE_API_KEY 或連不上），先給你搜尋頁。",
                                   videos=[dict(title="在網站上搜尋「%s」" % arg, url=fallback, channel="", duration="", thumb="")])
            if not items:
                return self._reply("【情绪|委屈】撈不到「%s」的影片，換個關鍵字？" % arg)
            return self._reply("【情绪|得意】撈到了，「%s」的前 %d 支。" % (arg, len(items)), videos=items)
        if md.busy.locked():
            return self._reply("【情绪|生气】上一張還沒畫完啦，等一下。")
        painter, why = md.painter()
        if painter is None:
            return self._reply("【情绪|委屈】我拿不到畫筆：%s。" % why)
        threading.Thread(target=self._media_job, args=(kind, arg), daemon=True).start()
        if kind == "meme_make":
            return self._reply(random.choice(["【动作|捂嘴偷笑】好，我來想個梗，等我一下。", "【情绪|得意】交給我，保證好笑。"]))
        return self._reply(random.choice(["【情绪|得意】好啦，等我畫一下。", "【情绪|傲娇】哼，畫就畫，等著。"]))

    def endo_cmd(self, kind, arg):
        e = self.endo
        if kind == "status":
            return self._reply("【情绪|傲娇】要看我的身體狀況？給你看就是了。", body=dict(e.snapshot(), menu=e.menu()))
        if kind == "secret":
            return self.secret_give(arg)
        if kind == "drug":
            did = e.drug_of(arg)
            if not did:
                return self._reply("【情绪|嫌弃】這是什麼，我不吃。（可以給：大白飯、滷肉飯、珍珠奶茶、炸雞排、蛋糕、咖啡、熱牛奶……）")
            r = e.take_drug(did)
            if r and r.get("say"):
                line = r["say"]
            elif did in ("coffee", "tea"):
                line = "【情绪|得意】咕嘟……好，精神來了。"
            elif did == "beer":
                line = "【情绪|害羞】一罐而已……才不會醉。"
            elif did in ("glucose", "ors"):
                line = "【情绪|撒娇】甜甜的，還不錯。"
            elif did == "melatonin":
                line = "【情绪|困倦】吃了……等一下應該會想睡。"
            else:
                line = "【情绪|委屈】好苦……吃就吃嘛。"
            if r and r.get("relieved"):
                line += "%s好像有比較好一點。" % r["relieved"]
            return self._reply(line, body=e.snapshot())
        if kind == "scene":
            sid = next((k for k, w in en.SCENE_WORDS.items() if re.search(w, arg)), None)
            label = e.scene(sid) if sid else None
            if not label:
                return self._reply("【情绪|好奇】場景只有：熬夜、驚嚇、飽食、平靜。")
            line = {"stayUp": "【情绪|困倦】熬夜……明天一定會很慘。", "scare": "【情绪|慌乱】哇！不要嚇我啦！",
                    "full": "【情绪|撒娇】吃好飽，想躺著。", "calm": "【情绪|得意】呼……冷靜下來了。"}[sid]
            return self._reply(line, body=e.snapshot())
        if kind == "sick":
            name = e.get_sick(arg)
            if not name:
                return self._reply("【情绪|好奇】沒有這種病。可以用：" + "、".join(d["name"] for d in e.diseases))
            return self._reply("【情绪|委屈】嗚……好像%s了，不太舒服。" % name, body=e.snapshot())
        if kind == "cure":
            hit = e.cure(arg)
            if not hit:
                return self._reply("【情绪|傲娇】我現在好好的，沒生病。")
            return self._reply("【情绪|害羞】……謝謝，%s會慢慢好起來。" % "、".join(hit), body=e.snapshot())
        if kind == "cycle":
            day = e.set_cycle_day(to_int(arg, 1))
            return self._reply("【情绪|嫌弃】……這種事不用特地說出來啦。", body=e.snapshot(), note="週期改成第 %d 天" % day)
        return self._reply("……")

    def secret_give(self, arg, remote=None):
        """🤫 偷偷餵：只改激素。她不回話、不出聲、不進對話紀錄、不進記憶，畫面上只給你一行灰字。"""
        name = (arg or "").strip()
        if remote is not None:
            r = remote({"op": "secret", "name": name}, path="/pet/body")
            ok, msg = bool(r.get("ok")), r.get("message") or ""
        else:
            did = self.endo.drug_of(name)
            r = self.endo.take_drug(did, secret=True) if did else None
            ok = bool(r)
            msg = ("🤫 已經偷偷加了「%s」，她不會知道" % r["name"]) if r else ""
        if not ok:
            msg = msg or "🤫 沒有這個東西：%s" % name[:20]
        return {"lines": [], "raw": "", "spoken": "", "who": "", "secret": True, "note": msg}

    def _media_job(self, kind, arg, auto=False):
        md = self.media
        if not md.busy.acquire(blocking=False):
            return
        t0 = time.time()
        noted = [False]

        def tick(sec):
            if sec >= 40 and not noted[0]:
                noted[0] = True
                self.push_event("note", text="🎨 還在畫…第一次要載入模型會比較久")
        try:
            if kind == "meme_make":
                res = md.make_meme(arg, on_tick=tick)
                line = ("我自己做了一張梗圖，存起來了（%s）。" if auto else "做好了，存進梗圖庫了（%s）。") % res["id"]
                raw = "【动作|捂嘴偷笑】" + line
                tag = "🐋 新梗圖"
                img = dict(url=res["url"], caption=res["caption"], id=res["id"])
            else:
                res = md.draw(arg, on_tick=tick)
                line = "畫好了，看吧。"
                raw = "【情绪|得意】" + line
                tag = "🎨 " + arg[:24]
                img = dict(url=res["url"], gen=res["file"], caption="")
            print("[出圖] %s 用了 %d 秒：%s" % (kind, time.time() - t0, res.get("url")))
            self.to_stage(raw)
            self.push_event("say", text=line, tag=tag, staged=True, image=img)
        except Exception as e:
            msg = str(e)[:300]
            print("[出圖失敗] %s" % msg)
            self.push_event("note", text="🎨 沒畫成：" + msg)
        finally:
            md.busy.release()

    # ---- 喝水提醒 ----
    def water(self):
        line = random.choice(WATER_LINES)
        raw = "【情绪|%s】%s" % (random.choice(WATER_EMOTIONS), line)
        self.to_stage(raw)
        self.push_event("say", text=line, tag="💧 喝水提醒", staged=True)
        print("[喝水提醒] %s" % line)

    def miss(self):
        if (self.meme_auto and self.media is not None and not self.media.busy.locked()
                and random.random() < 0.5 and self.media.painter()[0] is not None):
            topic = random.choice([f"被{_PU}晾在一邊", "鯨魚的日常", f"等{_PU}回訊息", "喝水", "想睡覺", f"加班的{_PU}"])
            threading.Thread(target=self._media_job, args=("meme_make", topic, True), daemon=True).start()
            return
        line = random.choice(MISS_LINES)
        self.to_stage("【情绪|%s】%s" % (random.choice(MISS_EMOTIONS), line))
        self.push_event("say", text=line, tag="想你了", staged=True)
        print("[主動找你] %s" % line)

    def miss_loop(self):
        while True:
            time.sleep(30)
            now = datetime.now(TW)
            if not (self.water_start <= now.hour <= self.water_end) or self.miss_streak >= 2:
                continue
            if time.time() - self.last_active >= self.miss_min * 60:
                self.last_active = time.time()      # 下一次要再等一輪
                self.miss_streak += 1
                try:
                    self.miss()
                except Exception as e:
                    print("[主動找你失敗] %s" % e)

    def water_loop(self):
        last = None
        while True:
            time.sleep(15)
            now = datetime.now(TW)
            key = (now.date(), now.hour)
            if now.minute == 0 and self.water_start <= now.hour <= self.water_end and key != last:
                last = key
                try:
                    self.water()
                except Exception as e:
                    print("[喝水提醒失敗] %s" % e)


def speech_join(lines):
    out = ""
    for ln in lines:
        out += ln if ln[-1] in "。！？!?，、；：…~～" else ln + "，"
    return out.rstrip("，") or "……"


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
APP = None


class Handler(BaseHTTPRequestHandler):
    server_version = "DafeiyuUI/1.0"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _host_ok(self):
        port = self.server.server_port
        return (self.headers.get("Host") or "").lower() in ("127.0.0.1:%d" % port, "localhost:%d" % port)

    def _token_ok(self):
        return hmac.compare_digest((self.headers.get("X-UI-Token") or "").encode(), APP.token.encode())

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE.replace("__TOKEN__", APP.token), "text/html; charset=utf-8")
        if u.path.startswith("/media/") and APP.media is not None:
            t = (parse_qs(u.query).get("t") or [""])[0]
            if not hmac.compare_digest(t.encode(), APP.token.encode()):
                return self._send(401, "unauthorized", "text/plain")
            parts = u.path.split("/", 3)
            f = APP.media.file_for(parts[2], parts[3]) if len(parts) == 4 else None
            if not f:
                return self._send(404, "not found", "text/plain")
            ext = f.suffix.lower().lstrip(".")
            return self._send(200, f.read_bytes(), "image/" + ("jpeg" if ext == "jpg" else ext))
        if u.path == "/api/events":
            if not self._token_ok():
                return self._json({"error": "unauthorized"}, 401)
            after = to_int((parse_qs(u.query).get("after") or ["0"])[0], 0)
            APP.last_poll = time.time()
            latest, evs = APP.events_after(after)
            return self._json({"latest": latest, "events": evs, "stage": APP.stage_ok, "mode": APP.mode(),
                               "watching": bool(APP.extras and APP.extras.watch and APP.extras.watch.on),
                               "water": APP.water_on, "tts": APP.tts_on(),
                               "stt": APP.stt_on(), "look": APP.look_on})
        if APP.extras is not None and APP.extras.handle_get(self, u):
            return
        self._send(404, "not found", "text/plain")

    def do_OPTIONS(self):                           # 🖥️ 「全部功能」視窗（網頁）來的預檢
        if self._host_ok() and urlparse(self.path).path == "/api/webline" and APP.desk is not None:
            return APP.desk.webline_options(self)
        self._send(403, "forbidden", "text/plain")

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        if urlparse(self.path).path == "/api/webline":   # 🖥️ 網頁版讓桌面上的她動嘴（自己帶鑰匙、只認自己的網址）
            if APP.desk is None:
                return self._send(404, "not found", "text/plain")
            return APP.desk.webline(self, to_int(self.headers.get("Content-Length"), 0))
        if not self._token_ok():
            return self._json({"error": "unauthorized"}, 401)
        n = to_int(self.headers.get("Content-Length"), 0)
        path = urlparse(self.path).path
        if path == "/api/desk/drop":                # 📎 拖檔案給她（body 是檔案本身）
            if APP.desk is None:
                return self._json({"error": "桌面功能沒載入"}, 404)
            return APP.desk.http_drop(self, n)
        if path == "/api/stt":
            if n <= 44 or n > 8_000_000:
                return self._json({"error": "bad length"}, 400)
            text, err = APP.transcribe(self.rfile.read(n))
            return self._json({"text": text} if text or not err else {"error": "語音辨識失敗：" + err})
        if n <= 0 or n > MAX_BODY:
            return self._json({"error": "bad length"}, 400)
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return self._json({"error": "bad json"}, 400)
        if path == "/api/look":
            res = APP.look()
            if res.get("error"):
                print("[看螢幕失敗] %s" % res["error"])
                APP.push_event("note", text="📷 沒看成：" + res["error"])
            return self._json(res)
        if path == "/api/chat":
            if APP.desk is not None:
                r = APP.desk.command(str(data.get("text") or ""))
                if r:
                    return self._json(r)
            return self._json(APP.chat(str(data.get("text") or "")))
        if APP.desk is not None and APP.desk.handle_post(self, path, data):
            return
        if path == "/api/tts":
            if not APP.tts_on():
                return self._json({"error": "tts off"}, 404)
            audio, mime = APP.tts_synth(str(data.get("text") or ""))
            if not audio:
                return self._json({"error": "tts failed"}, 502)
            return self._send(200, audio, mime)
        if path == "/api/meme_save":
            if APP.media is None:
                return self._json({"error": "出圖功能沒載入"}, 404)
            try:
                return self._json(APP.media.save_as_meme(str(data.get("file") or ""), str(data.get("caption") or "")[:40]))
            except Exception as e:
                return self._json({"error": str(e)[:200]}, 400)
        if path == "/api/mute":                     # 系統匣小魚的「靜音」
            on = bool(data.get("on"))
            APP.push_event("mute", on=on)
            return self._json({"ok": True, "muted": on})
        if path == "/api/mouth":                    # 👄 念到哪一段就讓她嘴巴跟著動
            t = str(data.get("text") or "").strip()[:80]
            return self._json({"ok": APP.mouth_say(t) if t else False})
        if path == "/api/stage":
            raw = str(data.get("raw") or "")[:1200]
            return self._json({"ok": APP.to_stage(raw) if raw else False})
        if APP.extras is not None and APP.extras.handle_post(self, path, data):
            return
        self._send(404, "not found", "text/plain")


# ----------------------------------------------------------------------------
# 介面
# ----------------------------------------------------------------------------
PAGE = rf"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_PN}</title>
<style>
:root{{--bg1:#0d1b33;--bg2:#17375f;--glass:rgba(255,255,255,.08);--line:rgba(255,255,255,.12);
--txt:#eaf3ff;--sub:#9db7d6;--me1:#3d9bff;--me2:#6a7bff;--accent:#7fd6ff;--warn:#ffb86b}}
*{{box-sizing:border-box}}html,body{{height:100%;margin:0}}
body{{font-family:"Microsoft JhengHei","PingFang TC","Noto Sans TC",system-ui,sans-serif;color:var(--txt);
background:radial-gradient(900px 500px at 15% -10%,#2f6aa8 0,transparent 60%),radial-gradient(700px 500px at 110% 110%,#4a3b8f 0,transparent 55%),linear-gradient(160deg,var(--bg1),var(--bg2));
display:flex;flex-direction:column;overflow:hidden}}
header{{display:flex;align-items:center;gap:12px;padding:14px 16px;border-bottom:1px solid var(--line);background:var(--glass);backdrop-filter:blur(14px)}}
.ava{{width:42px;height:42px;border-radius:50%;display:grid;place-items:center;font-size:20px;color:#04223d;font-weight:700;
background:linear-gradient(135deg,#bfeaff,#7fb5ff);box-shadow:0 0 0 3px rgba(127,214,255,.25)}}
.who{{flex:1;min-width:0}}.who b{{font-size:16px;letter-spacing:.5px}}
.who small{{display:flex;align-items:center;gap:6px;color:var(--sub);font-size:12px;margin-top:2px}}
.dot{{width:8px;height:8px;border-radius:50%;background:#7a8aa3}}.dot.ok{{background:#5be3a0;box-shadow:0 0 8px #5be3a0}}.dot.bad{{background:#ff7a7a}}
.icons{{display:flex;gap:6px}}
.ib{{width:36px;height:36px;border-radius:12px;border:1px solid var(--line);background:var(--glass);color:var(--txt);font-size:16px;cursor:pointer;transition:.15s}}
.ib:hover{{background:rgba(255,255,255,.16)}}.ib.on{{background:linear-gradient(135deg,var(--me1),var(--me2));border-color:transparent}}
#panel{{display:none;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--line);background:rgba(0,0,0,.18);font-size:13px;color:var(--sub)}}
#panel.show{{display:flex;gap:8px;align-items:center}}
#panel input[type=range]{{flex:1;min-width:90px;accent-color:#7fd6ff}}
#panel .sb{{border:1px solid var(--line);background:var(--glass);color:var(--txt);border-radius:10px;padding:5px 10px;cursor:pointer}}
.hid{{visibility:hidden}}
#panel select{{flex:1;min-width:0;background:var(--glass);color:var(--txt);border:1px solid var(--line);border-radius:10px;padding:6px 8px}}
#panel option{{color:#000}}
/* ====== 跟網頁版一樣的版面（背景維持電腦版的） ====== */
header#top{{gap:8px;padding:10px 12px;border-bottom:none;background:transparent;backdrop-filter:none}}
#legacy{{display:none}}
.pill{{display:flex;align-items:center;gap:7px;min-width:0;max-width:66%;padding:7px 13px;border-radius:999px;background:rgba(8,18,38,.5);
border:1px solid var(--line);font-size:13px;backdrop-filter:blur(10px)}}
.pill #status{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.sp{{flex:1}}
.rb{{width:42px;height:42px;border-radius:50%;border:1px solid var(--line);background:rgba(8,18,38,.5);color:var(--txt);font-size:18px;
cursor:pointer;display:grid;place-items:center;flex:none;padding:0;backdrop-filter:blur(10px);transition:.15s}}
.rb:hover{{background:rgba(255,255,255,.16)}}
.burger{{display:grid;gap:4px}}.burger i{{display:block;width:17px;height:2px;border-radius:2px;background:currentColor}}
#panel{{margin:0 12px 6px;border:1px solid var(--line);border-radius:16px}}
#scrim{{position:fixed;inset:0;background:rgba(0,0,0,.38);opacity:0;pointer-events:none;transition:opacity .2s;z-index:20}}
#scrim.show{{opacity:1;pointer-events:auto}}
#drawer{{position:fixed;top:0;right:0;bottom:0;width:min(400px,94vw);background:#eef2f8;color:#1b2333;transform:translateX(104%);
transition:transform .26s ease;z-index:21;display:flex;flex-direction:column;box-shadow:-12px 0 30px rgba(0,0,0,.3)}}
#drawer.open{{transform:none}}
.dh{{display:flex;align-items:center;gap:8px;padding:12px 12px 6px}}
.seg{{flex:1;display:flex;background:#dde3ec;border-radius:14px;padding:3px}}
.seg button{{flex:1;border:none;background:transparent;padding:9px 6px;border-radius:11px;font:inherit;font-size:14px;font-weight:700;color:#3a4558;cursor:pointer}}
.seg button.on{{background:#fff;color:#1b2333;box-shadow:0 1px 4px rgba(0,0,0,.12)}}
.x{{width:38px;height:38px;border-radius:50%;border:none;background:#dde3ec;color:#334;font-size:15px;cursor:pointer;flex:none}}
#dBody{{flex:1;overflow-y:auto;padding:0 12px 18px}}
.lt{{font-size:13px;font-weight:700;color:#4d5870;margin:12px 6px 6px}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px 2px;background:#fff;border-radius:16px;padding:12px 4px}}
.tile{{display:flex;flex-direction:column;align-items:center;gap:6px;border:none;background:none;font:inherit;font-size:12px;color:#22293a;cursor:pointer;padding:0}}
.tile .ti{{width:48px;height:48px;border-radius:14px;display:grid;place-items:center;font-size:23px;box-shadow:0 3px 8px rgba(0,0,0,.14);transition:transform .12s}}
.tile:hover .ti{{transform:translateY(-2px)}}
.tile.dim{{opacity:.38}}
.g-0 .ti{{background:linear-gradient(160deg,#ffa3c6,#ef6a9c)}}.g-1 .ti{{background:linear-gradient(160deg,#94ccff,#4f8ff0)}}
.g-2 .ti{{background:linear-gradient(160deg,#86e3ae,#34b877)}}.g-3 .ti{{background:linear-gradient(160deg,#c7aaff,#8c64e8)}}
.g-4 .ti{{background:linear-gradient(160deg,#ccd4df,#97a3b5)}}
.list{{background:#fff;border-radius:16px;margin-top:10px;overflow:hidden}}
.row2{{display:flex;align-items:center;gap:10px;padding:12px 14px;border:none;background:none;width:100%;font:inherit;font-size:14px;color:#22293a;cursor:pointer;text-align:left}}
.row2 small{{display:block;color:#7a8499;font-size:12px}}
.sw{{width:44px;height:26px;border-radius:13px;background:#c8cfdb;position:relative;margin-left:auto;flex:none;transition:.2s}}
.sw::after{{content:'';position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:.2s;box-shadow:0 1px 3px rgba(0,0,0,.2)}}
.sw.on{{background:#34c759}}.sw.on::after{{left:21px}}
.foot{{font-size:12px;color:#7a8499;margin:12px 6px 0;line-height:1.6}}
footer{{background:transparent;border-top:none;backdrop-filter:none;padding:6px 12px 12px}}
#tray{{display:none;flex-wrap:wrap;gap:6px;margin:0 2px 8px}}
#tray.show{{display:flex}}
#tray button{{border:1px solid var(--line);background:rgba(8,18,38,.55);color:var(--txt);border-radius:999px;padding:6px 12px;font:inherit;font-size:13px;cursor:pointer;backdrop-filter:blur(10px)}}
#tray button:hover{{background:rgba(255,255,255,.16)}}
.bar{{align-items:center}}
.rb.plus{{font-size:22px}}.rb.plus.on{{background:linear-gradient(135deg,var(--me1),var(--me2));border-color:transparent}}
.inp{{flex:1;min-width:0;display:flex;align-items:flex-end;gap:6px;background:rgba(8,18,38,.55);border:1px solid var(--line);border-radius:24px;padding:4px;backdrop-filter:blur(10px)}}
.inp textarea{{border:none !important;background:transparent !important;box-shadow:none !important;min-height:36px;padding:8px 10px}}
.inp #send{{width:36px;height:36px;font-size:17px}}
#webov{{position:fixed;inset:0;z-index:30;display:none}}
#webov.show{{display:block}}
#webfr{{position:absolute;inset:0;width:100%;height:100%;border:0;background:transparent}}
#webload{{position:absolute;inset:0;display:none;place-items:center;text-align:center;background:rgba(5,12,28,.6);color:var(--txt);font-size:14px;padding:20px}}
#webload.show{{display:grid}}
.spin{{width:34px;height:34px;margin:0 auto 12px;border-radius:50%;border:3px solid rgba(255,255,255,.25);border-top-color:#7fd6ff;animation:sp 1s linear infinite}}
@keyframes sp{{to{{transform:rotate(360deg)}}}}
.wbtn{{margin:6px 4px 0;border:1px solid var(--line);background:var(--glass);color:var(--txt);border-radius:12px;padding:7px 14px;font:inherit;font-size:13px;cursor:pointer}}
#msgs{{flex:1;overflow-y:auto;padding:18px 14px;display:flex;flex-direction:column;gap:10px;scroll-behavior:smooth}}
#msgs::-webkit-scrollbar{{width:6px}}#msgs::-webkit-scrollbar-thumb{{background:rgba(255,255,255,.18);border-radius:6px}}
.row{{display:flex;gap:8px;align-items:flex-end;animation:pop .22s ease-out}}
.row.me{{justify-content:flex-end}}
.row .ava{{width:30px;height:30px;font-size:14px;flex:none}}
.bub{{max-width:78%;padding:9px 13px;border-radius:18px;line-height:1.55;font-size:15px;white-space:pre-wrap;word-break:break-word}}
.her .bub{{background:var(--glass);border:1px solid var(--line);border-bottom-left-radius:6px;backdrop-filter:blur(10px)}}
.me .bub{{background:linear-gradient(135deg,var(--me1),var(--me2));border-bottom-right-radius:6px;box-shadow:0 6px 18px rgba(61,155,255,.25)}}
.tag{{font-size:11px;color:var(--warn);margin-bottom:3px}}
.sys{{align-self:center;color:var(--sub);font-size:12px;background:rgba(0,0,0,.2);padding:4px 12px;border-radius:12px}}
.typing .bub{{display:flex;gap:4px;padding:13px 15px}}
.typing i{{width:7px;height:7px;border-radius:50%;background:var(--sub);animation:bl 1.2s infinite}}
.typing i:nth-child(2){{animation-delay:.18s}}.typing i:nth-child(3){{animation-delay:.36s}}
@keyframes bl{{0%,60%,100%{{opacity:.25;transform:translateY(0)}}30%{{opacity:1;transform:translateY(-4px)}}}}
@keyframes pop{{from{{opacity:0;transform:translateY(8px) scale(.98)}}to{{opacity:1;transform:none}}}}
.pic{{max-width:100%;width:280px;border-radius:12px;display:block;cursor:zoom-in;margin-top:2px}}
.body{{min-width:230px}}.hr{{display:flex;align-items:center;gap:6px;font-size:12px;margin:2px 0}}
.hr span{{width:54px;flex:none;color:var(--sub)}}.hr i{{flex:1;height:6px;border-radius:4px;background:rgba(255,255,255,.1);overflow:hidden}}
.hr i b{{display:block;height:100%;background:#7fd6ff}}.hr i b.hi{{background:#ff8f6b}}.hr i b.lo{{background:#8b9bff}}.hr em{{width:30px;font-style:normal;font-size:11px;color:var(--sub)}}
.cap{{font-size:12px;color:var(--sub);margin-top:4px}}
.chips{{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}}.chips button{{font:inherit;font-size:12px;padding:2px 8px;border-radius:10px;
border:1px solid rgba(255,255,255,.25);background:rgba(255,255,255,.08);color:inherit;cursor:pointer}}.chips.secret button{{border-style:dashed;opacity:.85}}
.bub .card{{white-space:pre-wrap;line-height:1.55}}
.bub .btns{{display:flex;flex-wrap:wrap;gap:6px}}
#drop{{position:fixed;inset:0;display:none;place-items:center;background:rgba(10,30,60,.55);border:3px dashed rgba(255,255,255,.6);border-radius:18px;z-index:8;font-size:18px;color:#fff;pointer-events:none}}
#drop.show{{display:grid}}
.mini{{margin-top:6px;border:1px solid var(--line);background:var(--glass);color:var(--txt);border-radius:10px;padding:4px 10px;cursor:pointer;font:inherit;font-size:12px}}
.gal{{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}}.gal img{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;cursor:zoom-in}}
.vid{{display:flex;gap:8px;text-decoration:none;color:var(--txt);padding:6px;border-radius:10px;margin-top:4px;background:rgba(0,0,0,.15)}}
.vid:hover{{background:rgba(255,255,255,.1)}}.vid img{{width:96px;height:54px;object-fit:cover;border-radius:6px;flex:none}}
.vid b{{font-size:13px;font-weight:600;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}.vid small{{color:var(--sub);font-size:11px}}
footer{{padding:12px 14px 14px;border-top:1px solid var(--line);background:var(--glass);backdrop-filter:blur(14px)}}
#hint{{height:16px;font-size:12px;color:var(--accent);margin:0 4px 6px;opacity:.9}}
.bar{{display:flex;gap:8px;align-items:flex-end}}
textarea{{flex:1;resize:none;max-height:110px;min-height:42px;border-radius:16px;border:1px solid var(--line);background:rgba(255,255,255,.07);
color:var(--txt);padding:10px 14px;font:inherit;font-size:15px;outline:none;transition:.15s}}
textarea:focus{{border-color:var(--accent);box-shadow:0 0 0 3px rgba(127,214,255,.15)}}
textarea::placeholder{{color:#7f98b8}}
.btn{{width:44px;height:44px;border-radius:50%;border:none;cursor:pointer;color:#fff;font-size:18px;flex:none;transition:.15s}}
#mic{{background:rgba(255,255,255,.12)}}#mic:hover{{background:rgba(255,255,255,.2)}}
#mic.on{{background:linear-gradient(135deg,#ff6b8b,#ff9a6b);animation:pulse 1.4s infinite}}
#send{{background:linear-gradient(135deg,var(--me1),var(--me2));box-shadow:0 6px 16px rgba(61,155,255,.35)}}
#send:disabled{{opacity:.4;cursor:default}}
@keyframes pulse{{0%{{box-shadow:0 0 0 0 rgba(255,107,139,.55)}}100%{{box-shadow:0 0 0 14px rgba(255,107,139,0)}}}}
#splash{{position:fixed;inset:0;display:grid;place-items:center;text-align:center;background:linear-gradient(160deg,var(--bg1),var(--bg2));z-index:9}}
#splash .ava{{width:84px;height:84px;font-size:38px;margin:0 auto 18px}}
#splash h2{{margin:0 0 6px}}#splash p{{color:var(--sub);margin:0 0 22px;font-size:14px;line-height:1.6}}
#go{{padding:12px 34px;border-radius:24px;border:none;font:inherit;font-size:16px;color:#fff;cursor:pointer;background:linear-gradient(135deg,var(--me1),var(--me2));box-shadow:0 8px 22px rgba(61,155,255,.4)}}
</style></head><body>
<div id="splash"><div><div class="ava">{_PN[:1]}</div><h2>{_PN}</h2>
<p>點一下進來，我才可以出聲。<br>想用麥克風的話，瀏覽器會問你要不要允許。</p><button id="go">進來</button></div></div>
<header id="top">
  <div class="pill" title="狀態"><span class="dot" id="dot"></span><span id="status">連線中…</span></div>
  <div class="sp"></div>
  <button class="rb" id="bCal" title="行事曆">📅</button>
  <button class="rb" id="bMenu" title="功能"><span class="burger"><i></i><i></i><i></i></span></button>
  <div id="legacy">
    <button class="ib on" id="bVoice" title="她說話時出聲">🔊</button>
    <button class="ib" id="bAuto" title="持續聆聽：說完自動送出">🎧</button>
    <button class="ib" id="bBody" title="她的身體狀態（內分泌）">🧪</button>
    <button class="ib" id="bMem" title="記憶星圖">⭐</button>
    <button class="ib" id="bMood" title="她的心情">💗</button>
    <button class="ib" id="bWatch" title="陪看：讀影片字幕">📺</button>
    <button class="ib" id="bSet" title="聲音設定">⚙</button>
  </div>
</header>
<div id="panel"><span>聲線</span><select id="voiceSel"></select>
  <span style="flex-basis:100%;height:0"></span><span>音量</span><input type="range" id="vol" min="0" max="100" value="100"><button class="sb" id="stopB">停止朗讀</button></div>
<div id="msgs"></div>
<div id="scrim"></div>
<aside id="drawer" aria-label="功能">
  <div class="dh"><div class="seg"><button type="button" id="tCal">📅 行事曆</button><button type="button" class="on" id="tMenu">☰ 功能</button></div>
  <button type="button" class="x" id="dClose" title="關閉">✕</button></div>
  <div id="dBody"></div>
</aside>
<div id="webov"><iframe id="webfr" title="功能" allow="microphone; autoplay; geolocation; clipboard-write"></iframe>
  <div id="webload"><div><div class="spin"></div><p id="webmsg">打開中…（雲端在睡覺的話要等半分鐘）</p>
  <button type="button" class="wbtn" id="webAlt">改用小視窗打開</button><button type="button" class="wbtn" id="webX">取消</button></div></div></div>
<div id="drop">📎 放開，給她看</div>
<footer>
  <div id="hint"></div>
  <div id="tray"></div>
  <div class="bar">
    <button class="rb plus" id="bPlus" title="互動與換裝（桌面上的她）">＋</button>
    <div class="inp"><textarea id="box" rows="1" placeholder="跟她說點什麼…（Enter 送出）"></textarea>
    <button class="btn" id="send" title="送出">↑</button></div>
    <button class="btn" id="mic" title="點一下說話，說完自動送出">🎤</button>
  </div>
</footer>
<script>
const TOKEN="__TOKEN__";
const $=s=>document.querySelector(s);
const msgs=$('#msgs'),box=$('#box'),micB=$('#mic'),sendB=$('#send'),hint=$('#hint');
function load(k,d){{try{{const v=localStorage.getItem(k);return v===null?d:JSON.parse(v)}}catch(e){{return d}}}}
function save(k,v){{try{{localStorage.setItem(k,JSON.stringify(v))}}catch(e){{}}}}
let volume=load('volume',1),voiceOn=load('voiceOn',true),autoListen=load('autoListen',false),voiceName=load('voiceName','');
let ttsOn=false,sttOn=false,lookOn=false,infoShown=false,curAudio=null;
let busy=false,speaking=false,listening=false,rec=null,lastEv=-1,started=false;
async function api(path,body){{
  const r=await fetch(path,{{method:body?'POST':'GET',headers:{{'X-UI-Token':TOKEN,'Content-Type':'application/json'}},body:body?JSON.stringify(body):undefined}});
  if(!r.ok)throw new Error('HTTP '+r.status);return r.json();
}}
function setHint(t){{hint.textContent=t||''}}
function add(who,text,tag){{
  const row=document.createElement('div');row.className='row '+who;
  if(who==='her'){{const a=document.createElement('div');a.className='ava';a.textContent='鯨';row.appendChild(a)}}
  const b=document.createElement('div');b.className='bub';
  if(tag){{const t=document.createElement('div');t.className='tag';t.textContent=tag;b.appendChild(t)}}
  b.appendChild(document.createTextNode(text));row.appendChild(b);msgs.appendChild(row);msgs.scrollTop=msgs.scrollHeight;return row;
}}
/* 台詞逐字浮現：沒顯示的字用 visibility:hidden 佔位，氣泡大小不會跳（借自 live-character 的做法）*/
function addReveal(lines,tag){{
  const parts=lines.map((ln,i)=>{{
    const row=document.createElement('div');row.className='row her';
    const a=document.createElement('div');a.className='ava';a.textContent='鯨';row.appendChild(a);
    const b=document.createElement('div');b.className='bub';
    if(tag&&i===0){{const t=document.createElement('div');t.className='tag';t.textContent=tag;b.appendChild(t)}}
    const v=document.createElement('span'),h=document.createElement('span');h.className='hid';h.setAttribute('aria-hidden','true');
    h.textContent=ln;b.appendChild(v);b.appendChild(h);row.appendChild(b);msgs.appendChild(row);
    return {{v,h,chars:Array.from(ln)}};
  }});
  msgs.scrollTop=msgs.scrollHeight;
  const total=parts.reduce((n,p)=>n+p.chars.length,0)||1;
  function set(ratio){{
    let left=Math.round(Math.max(0,Math.min(1,ratio))*total);
    for(const p of parts){{
      const n=Math.min(p.chars.length,left);left-=n;
      p.v.textContent=p.chars.slice(0,n).join('');p.h.textContent=p.chars.slice(n).join('');
    }}
    msgs.scrollTop=msgs.scrollHeight;
  }}
  set(0);return {{set}};
}}
function herRow(){{const row=document.createElement('div');row.className='row her';const a=document.createElement('div');a.className='ava';a.textContent='鯨';row.appendChild(a);
  const b=document.createElement('div');b.className='bub';row.appendChild(b);msgs.appendChild(row);return b}}
function mediaSrc(u){{return u+(u.indexOf('?')<0?'?':'&')+'t='+encodeURIComponent(TOKEN)}}
function addImg(img){{
  if(!img||!img.url)return;const b=herRow();
  const im=document.createElement('img');im.className='pic';im.src=mediaSrc(img.url);im.onclick=()=>window.open(im.src);
  im.onload=()=>{{msgs.scrollTop=msgs.scrollHeight}};b.appendChild(im);
  if(img.caption||img.id){{const c=document.createElement('div');c.className='cap';c.textContent=(img.id?img.id+'　':'')+(img.caption||'');b.appendChild(c)}}
  if(img.gen){{const k=document.createElement('button');k.className='mini';k.textContent='存成梗圖';
    k.onclick=async()=>{{const cap=window.prompt('梗圖上要壓什麼字？（留空＝不壓字）','');if(cap===null)return;
      try{{const r=await api('/api/meme_save',{{file:img.gen,caption:cap}});sys(r.error?'沒存成：'+r.error:'存進梗圖庫了：'+r.id);if(!r.error)k.remove()}}catch(e){{sys('沒存成：'+e.message)}}}};
    b.appendChild(k)}}
  msgs.scrollTop=msgs.scrollHeight;
}}
function addGallery(list){{
  if(!list||!list.length)return;const b=herRow();const g=document.createElement('div');g.className='gal';
  for(const it of list){{const im=document.createElement('img');im.src=mediaSrc(it.url);im.title=it.id+' '+(it.caption||'');im.onclick=()=>window.open(im.src);g.appendChild(im)}}
  b.appendChild(g);const c=document.createElement('div');c.className='cap';c.textContent='想要哪張就說「傳梗圖 關鍵字」';b.appendChild(c);msgs.scrollTop=msgs.scrollHeight;
}}
function addVideos(list){{
  if(!list||!list.length)return;const b=herRow();
  for(const v of list){{const a=document.createElement('a');a.className='vid';a.href=v.url;a.target='_blank';a.rel='noopener noreferrer';
    if(v.thumb&&/^https:/.test(v.thumb)){{const im=document.createElement('img');im.src=v.thumb;im.referrerPolicy='no-referrer';a.appendChild(im)}}
    const d=document.createElement('div');const t=document.createElement('b');t.textContent=v.title;d.appendChild(t);
    const s=document.createElement('small');s.textContent=[v.channel,v.duration].filter(Boolean).join(' · ');d.appendChild(document.createElement('br'));d.appendChild(s);
    a.appendChild(d);b.appendChild(a)}}
  msgs.scrollTop=msgs.scrollHeight;
}}
function addBody(s){{
  if(!s||!s.items)return;const b=herRow();const box=document.createElement('div');box.className='body';
  const c=s.cycle||{{}};const h=document.createElement('div');h.className='cap';h.textContent='週期：'+(c.label||'')+' 第 '+c.day+'/'+c.length+' 天';box.appendChild(h);
  for(const it of s.items){{const r=document.createElement('div');r.className='hr';
    const n=document.createElement('span');n.textContent=it.name;n.title=it.organ||'';
    const bar=document.createElement('i');const f=document.createElement('b');f.style.width=Math.round(it.value)+'%';
    f.className=it.level==='偏高'?'hi':it.level==='偏低'?'lo':'';bar.appendChild(f);
    const l=document.createElement('em');l.textContent=it.level;r.appendChild(n);r.appendChild(bar);r.appendChild(l);box.appendChild(r)}}
  if(s.sick&&s.sick.length){{for(const d of s.sick){{const x=document.createElement('div');x.className='cap';
    x.textContent='🤒 '+d.name+'（'+({{flare:'重',ache:'中度',stiff:'輕'}}[d.tier])+(d.curing?'，好轉中':'')+'）'+d.body;box.appendChild(x)}}}}
  if(s.menu&&s.menu.length){{
    const grp=(title,list,fn,cls)=>{{if(!list.length)return;const c=document.createElement('div');c.className='cap';c.textContent=title;box.appendChild(c);
      const w=document.createElement('div');w.className='chips'+(cls?' '+cls:'');
      for(const it of list){{const k=document.createElement('button');k.textContent=it.name;k.onclick=()=>fn(it.name);w.appendChild(k)}}box.appendChild(w)}};
    grp('🍚 餵她吃（她會回一句）',s.menu.filter(i=>i.kind==='food'),n=>send('/餵 '+n));
    grp('🤫 偷偷加進去（她不會知道、不會回話）',s.menu,secretGive,'secret');
  }}
  b.appendChild(box);msgs.scrollTop=msgs.scrollHeight;
}}
async function secretGive(n){{
  if(busy)return;busy=true;
  try{{const r=await api('/api/chat',{{text:'/偷偷 '+n}});sys(r.note||r.error||'🤫 好了')}}catch(e){{sys('🤫 沒成功：'+e.message)}}
  busy=false;
}}
function sys(t){{const d=document.createElement('div');d.className='sys';d.textContent=t;msgs.appendChild(d);msgs.scrollTop=msgs.scrollHeight}}
function typing(){{const r=document.createElement('div');r.className='row her typing';r.innerHTML='<div class="ava">{_PN[:1]}</div><div class="bub"><i></i><i></i><i></i></div>';msgs.appendChild(r);msgs.scrollTop=msgs.scrollHeight;return r}}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));

/* ---------- 語音輸出 ---------- */
let voices=[];
function loadVoices(){{
  if(!('speechSynthesis' in window))return;
  voices=speechSynthesis.getVoices().filter(v=>/^zh/i.test(v.lang));
  const sel=$('#voiceSel');sel.innerHTML='';
  voices.forEach(v=>{{const o=document.createElement('option');o.value=v.name;o.textContent=v.name+' ('+v.lang+')';sel.appendChild(o)}});
  const cur=pickVoice();if(cur)sel.value=cur.name;
}}
function pickVoice(){{
  if(voiceName){{const v=voices.find(v=>v.name===voiceName);if(v)return v}}
  return voices.find(v=>/HsiaoChen/i.test(v.name))||voices.find(v=>/zh[-_]TW/i.test(v.lang)&&/Natural|Online/i.test(v.name))
    ||voices.find(v=>/zh[-_]TW/i.test(v.lang))||voices[0];
}}
if('speechSynthesis' in window){{speechSynthesis.onvoiceschanged=loadVoices;loadVoices()}}
$('#voiceSel').onchange=e=>{{voiceName=e.target.value;save('voiceName',voiceName);speakOnly('這個聲音可以嗎？')}};
/* stageRaw：要同步丟給桌面上的她（讓她的嘴巴和動作跟聲音一起開始）；null 表示已經丟過了
   prog(0~1)：台詞浮現進度，優先跟著語音的 boundary 事件，沒有的話用估計的速度 */
let curDone=null;
function stopSpeak(){{try{{speechSynthesis.cancel()}}catch(e){{}}if(curAudio){{try{{curAudio.pause()}}catch(e){{}}curAudio=null}}if(curDone)curDone()}}
/* 👄 把要念的話切成一小段一小段（大約一口氣），念到哪段就丟給桌面上的她，讓她嘴巴跟著動 */
function mouthChunks(t){{let out=[],cur='';for(const ch of String(t||'')){{cur+=ch;if((/[。！？!?…，,、～~；;\n]/.test(ch)&&cur.trim().length>=4)||cur.length>=18){{out.push(cur.trim());cur=''}}}}if(cur.trim())out.push(cur.trim());return out.filter(Boolean)}}
function say(spoken,stageRaw,prog){{
  return new Promise(res=>{{
    if(curDone)curDone();                        // 舊的還沒念完就作廢，不疊聲
    let staged=false,finished=false,seen=false,tm=null,t0=0;
    const stage=()=>{{if(staged)return;staged=true;if(stageRaw)api('/api/stage',{{raw:stageRaw}}).catch(()=>{{}})}};
    const done=()=>{{if(finished)return;finished=true;clearInterval(tm);speaking=false;curDone=null;prog&&prog(1);res()}};
    curDone=done;
    const timer=ms=>{{t0=performance.now();tm=setInterval(()=>{{if(!seen&&prog)prog(Math.min(1,(performance.now()-t0)/ms))}},60)}};
    if(!voiceOn||!(ttsOn||'speechSynthesis' in window)||!spoken){{
      stage();const ms=Math.max(600,(spoken||'').length*90);
      if(prog){{timer(ms);setTimeout(done,ms)}}else done();return;
    }}
    /* 👄 跟著念的進度動嘴（瀏覽器語音照字的位置；本機語音照播放時間；都沒有就照估計速度） */
    {{const mc=mouthChunks(spoken);if(mc.length){{const tot=mc.reduce((a,c)=>a+c.length,0)||1,st=[];let acc=0;for(const c of mc){{st.push(acc/tot);acc+=c.length}}
      let mi=-1;const p0=prog;prog=f=>{{let k=Math.max(mi,0);while(k+1<mc.length&&f>=st[k+1])k++;if(k!==mi&&f<1){{mi=k;api('/api/mouth',{{text:mc[k]}}).catch(()=>{{}})}}p0&&p0(f)}}}}}}
    const browserSay=()=>{{
    if(finished)return;
    if(!('speechSynthesis' in window)){{stage();done();return}}
    try{{speechSynthesis.cancel()}}catch(e){{}}
    const u=new SpeechSynthesisUtterance(spoken);
    const v=pickVoice();if(v){{u.voice=v;u.lang=v.lang}}else u.lang='zh-TW';
    u.rate=1.05;u.pitch=1.0;u.volume=volume;
    speaking=true;
    u.onstart=()=>{{stage();timer(Math.max(800,spoken.length*190))}};
    u.onboundary=e=>{{if(prog&&spoken.length){{seen=true;prog(Math.min(1,(e.charIndex+(e.charLength||1))/spoken.length))}}}};
    u.onend=done;
    u.onerror=()=>{{stage();done()}};
    setTimeout(stage,1500);
    speechSynthesis.speak(u);
    }};
    /* 本機 GPT-SoVITS：先合成，再播放；任何一步失敗都退回瀏覽器語音 */
    if(ttsOn){{
      speaking=true;setHint('合成語音中…');
      fetch('/api/tts',{{method:'POST',headers:{{'X-UI-Token':TOKEN,'Content-Type':'application/json'}},body:JSON.stringify({{text:spoken}})}})
        .then(r=>{{if(!r.ok)throw new Error('tts '+r.status);return r.blob()}})
        .then(b=>{{
          if(finished)return;
          const a=new Audio(URL.createObjectURL(b));a.volume=volume;curAudio=a;
          let fell=false;const fall=()=>{{if(fell||finished)return;fell=true;curAudio=null;browserSay()}};
          a.onplay=()=>{{setHint('');stage()}};
          a.ontimeupdate=()=>{{if(prog&&a.duration){{seen=true;prog(Math.min(1,a.currentTime/a.duration))}}}};
          a.onended=()=>{{curAudio=null;done()}};
          a.onerror=fall;
          a.play().catch(fall);
        }})
        .catch(()=>{{setHint('');browserSay()}});
    }}else browserSay();
  }});
}}
function speakOnly(t){{return say(t,null)}}

/* ---------- 麥克風 ---------- */
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
function stopListen(){{if(recActive)recCancel();if(rec){{try{{rec.onend=null;rec.abort()}}catch(e){{}}rec=null}}listening=false;micB.classList.remove('on')}}
/* ---- 錄音辨識（Groq Whisper／Gemini）：自己錄 16kHz WAV，說完停 1.4 秒就送出 ---- */
let recCtx=null,recStream=null,recProc=null,recChunks=[],recRms=[],recRate=48000,recActive=false;
function wavFromFloat(chunks,rate){{
  let len=0;for(const c of chunks)len+=c.length;
  const all=new Float32Array(len);let o=0;for(const c of chunks){{all.set(c,o);o+=c.length}}
  const ratio=rate/16000,n=Math.floor(len/ratio),out=new Int16Array(n);
  for(let i=0;i<n;i++){{const s=Math.floor(i*ratio),e=Math.min(len,Math.floor((i+1)*ratio));let sum=0;for(let j=s;j<e;j++)sum+=all[j];
    const v=Math.max(-1,Math.min(1,sum/Math.max(1,e-s)));out[i]=v<0?v*32768:v*32767}}
  const buf=new ArrayBuffer(44+n*2),dv=new DataView(buf);
  const wr=(p,t)=>{{for(let i=0;i<t.length;i++)dv.setUint8(p+i,t.charCodeAt(i))}};
  wr(0,'RIFF');dv.setUint32(4,36+n*2,true);wr(8,'WAVE');wr(12,'fmt ');dv.setUint32(16,16,true);dv.setUint16(20,1,true);
  dv.setUint16(22,1,true);dv.setUint32(24,16000,true);dv.setUint32(28,32000,true);dv.setUint16(32,2,true);dv.setUint16(34,16,true);
  wr(36,'data');dv.setUint32(40,n*2,true);new Int16Array(buf,44,n).set(out);
  return new Blob([buf],{{type:'audio/wav'}});
}}
function recCleanup(){{
  recActive=false;micB.classList.remove('on');
  try{{recProc&&recProc.disconnect()}}catch(e){{}}
  try{{recStream&&recStream.getTracks().forEach(t=>t.stop())}}catch(e){{}}
  try{{recCtx&&recCtx.close()}}catch(e){{}}
  recStream=recCtx=recProc=null;
}}
function recCancel(){{if(recActive){{recChunks=[];recCleanup();setHint('')}}}}
async function recStart(){{
  if(recActive||busy||speaking)return;
  try{{recStream=await navigator.mediaDevices.getUserMedia({{audio:{{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}}}})}}
  catch(e){{autoListen=false;save('autoListen',false);$('#bAuto').classList.remove('on');setHint('麥克風被擋住了：請在網址列左邊允許麥克風');return}}
  const AC=window.AudioContext||window.webkitAudioContext;recCtx=new AC();recRate=recCtx.sampleRate;
  const src=recCtx.createMediaStreamSource(recStream);recProc=recCtx.createScriptProcessor(4096,1,1);
  recChunks=[];recRms=[];let heard=false,last=performance.now();const t0=last;
  recActive=true;micB.classList.add('on');setHint('聽著呢…說完會自動送出（再點一下麥克風可提前送出）');
  recProc.onaudioprocess=e=>{{
    if(!recActive)return;
    const d=e.inputBuffer.getChannelData(0);recChunks.push(new Float32Array(d));
    let sum=0;for(let i=0;i<d.length;i++)sum+=d[i]*d[i];
    const rms=Math.sqrt(sum/d.length),now=performance.now();recRms.push(rms);
    if(rms>0.015){{heard=true;last=now}}
    if(heard&&now-last>1400)recFinish(true);
    else if(!heard&&now-t0>9000)recFinish(false);
    else if(now-t0>30000)recFinish(heard);
  }};
  src.connect(recProc);recProc.connect(recCtx.destination);
}}
async function recFinish(doSend){{
  if(!recActive)return;
  let chunks=recChunks;const rate=recRate,rms=recRms;recChunks=[];recRms=[];recCleanup();
  /* 只留有聲音的那一段（前後各多留約 0.25 秒），太短就當沒聽到；再把音量拉到合適的大小 */
  let first=-1,last=-1,loud=0;
  for(let i=0;i<rms.length;i++)if(rms[i]>0.015){{if(first<0)first=i;last=i;loud++}}
  if(doSend&&loud>=3){{chunks=chunks.slice(Math.max(0,first-3),Math.min(chunks.length,last+4));
    let peak=0;for(const c of chunks)for(let i=0;i<c.length;i++){{const v=Math.abs(c[i]);if(v>peak)peak=v}}
    const g=peak>0?Math.min(8,0.9/peak):1;if(g>1.05)chunks=chunks.map(c=>c.map(v=>v*g))}}
  else doSend=false;
  if(!doSend){{setHint('沒聽到聲音（麥克風音量可能太小）');if(autoListen&&!busy&&!speaking)setTimeout(startListen,800);return}}
  setHint('辨識中…');
  try{{
    const r=await fetch('/api/stt',{{method:'POST',headers:{{'X-UI-Token':TOKEN,'Content-Type':'audio/wav'}},body:wavFromFloat(chunks,rate)}});
    const j=await r.json();
    if(j.text){{setHint('');send(j.text)}}
    else{{setHint(j.error||'沒聽清楚，再說一次');if(autoListen&&!busy&&!speaking)setTimeout(startListen,800)}}
  }}catch(e){{setHint('語音辨識連不上：'+e.message)}}
}}
function startListen(){{
  if(sttOn){{recStart();return}}
  if(!SR){{setHint('這個瀏覽器不支援語音辨識（請用 Edge 或 Chrome）');return}}
  if(listening||busy||speaking)return;
  rec=new SR();rec.lang='zh-TW';rec.interimResults=true;rec.continuous=false;
  rec.onstart=()=>{{listening=true;micB.classList.add('on');setHint('聽著呢…說完會自動送出')}};
  rec.onresult=e=>{{
    let fin='',interim='';
    for(let i=e.resultIndex;i<e.results.length;i++){{const t=e.results[i][0].transcript;if(e.results[i].isFinal)fin+=t;else interim+=t}}
    if(interim)box.value=interim;
    if(fin){{box.value='';send(fin)}}
  }};
  rec.onerror=e=>{{
    if(e.error==='not-allowed'||e.error==='service-not-allowed'){{autoListen=false;save('autoListen',false);$('#bAuto').classList.remove('on');setHint('麥克風被擋住了：請在網址列左邊允許麥克風')}}
    else if(e.error==='network'){{setHint('語音辨識連不到服務（需要網路）')}}
    else if(e.error!=='no-speech'&&e.error!=='aborted'){{setHint('語音辨識錯誤：'+e.error)}}
  }};
  rec.onend=()=>{{listening=false;micB.classList.remove('on');rec=null;if(!busy)setHint('');if(autoListen&&!busy&&!speaking)setTimeout(startListen,500)}};
  try{{rec.start()}}catch(e){{}}
}}
micB.onclick=()=>{{if(recActive){{recFinish(true)}}else if(listening){{stopListen()}}else startListen()}};
$('#bAuto').onclick=()=>{{
  autoListen=!autoListen;save('autoListen',autoListen);$('#bAuto').classList.toggle('on',autoListen);
  if(autoListen)startListen();else stopListen();
}};
$('#bVoice').onclick=()=>{{
  voiceOn=!voiceOn;save('voiceOn',voiceOn);$('#bVoice').classList.toggle('on',voiceOn);
  if(!voiceOn)stopSpeak();
}};
$('#vol').value=Math.round(volume*100);
$('#vol').oninput=e=>{{volume=e.target.value/100;save('volume',volume)}};
$('#stopB').onclick=stopSpeak;
$('#bBody').onclick=()=>send('/身體');
$('#bMem').onclick=()=>openMap();
$('#bMood').onclick=()=>send('/心情');
$('#bWatch').onclick=()=>send('/陪看');
function openMap(){{window.open('/memory?t='+encodeURIComponent(TOKEN),'memmap','width=900,height=680')}}
function addMood(m){{
  if(!m||!m.dims)return;const b=herRow();const box=document.createElement('div');box.className='body';
  const h=document.createElement('div');h.className='cap';h.textContent='心情 '+m.mood+'／100（'+m.label+'，平常是 '+m.base+'）';box.appendChild(h);
  for(const it of m.dims){{const r=document.createElement('div');r.className='hr';const n=document.createElement('span');n.textContent=it.name;
    const bar=document.createElement('i');const f=document.createElement('b');f.style.width=Math.min(100,it.value*4)+'%';bar.appendChild(f);
    const l=document.createElement('em');l.textContent=it.value;r.appendChild(n);r.appendChild(bar);r.appendChild(l);box.appendChild(r)}}
  for(const t of (m.timeline||[]).slice(0,3)){{if(!t.reason)continue;const x=document.createElement('div');x.className='cap';
    x.textContent=(t.ago<60?t.ago+' 分鐘前':Math.round(t.ago/60)+' 小時前')+'：'+t.reason;box.appendChild(x)}}
  b.appendChild(box);msgs.scrollTop=msgs.scrollHeight;
}}
$('#bSet').onclick=()=>$('#panel').classList.toggle('show');
/* ====== ☰ 側拉選單：跟手機版同一套功能。電腦版自己有的就用電腦版的，其他的直接在這個視窗裡打開手機版那一格 ====== */
let curMode='';
const MENU=[['跟她互動',[['✨','互動換裝','tray'],['🎨','畫圖影片','web:畫圖／梗圖／影片'],['🍚','餵她・身體','web:身體'],['🎮','小遊戲','web:小遊戲'],
  ['📚','陪我讀書','web:陪我讀書'],['🎁','禮物商店','web:禮物商店'],['🎵','一起聽歌','web:一起聽歌'],['🌙','晚安語音','web:晚安語音'],['🔮','每日運勢','web:每日運勢'],['📞','講電話','web:語音通話']]],
 ['她的近況',[['🗺️','她的一天','web:她的一天'],['📰','她的新聞','web:她分享的新聞'],['💗','她的心情','web:心情|btn:bMood'],['⭐','記憶星圖','btn:bMem'],
  ['📸','回憶相簿','web:回憶相簿'],['📔','日記本','web:日記本']]],
 ['生活',[['📅','行事曆','web:cal'],['✅','待辦清單','web:一起的待辦'],['🎂','紀念日','web:紀念日'],['📍','位置天氣','web:我的位置'],['📒','小本本','web:理財小本本'],
  ['🔥','習慣打卡','web:習慣打卡'],['😴','睡眠紀錄','web:睡眠紀錄'],['📈','每週報告','web:每週報告'],['💬','聊天紀錄','web:聊天紀錄']]],
 ['桌面上的她',[['🐋','游上去','cmd:/游'],['🦘','跳一跳','cmd:/跳'],['🚶','走走','cmd:/走走'],['🧍','站好別走','cmd:/別走'],['🗓️','今天總覽','cmd:/今天'],
  ['🧪','身體數值','btn:bBody'],['📺','陪看影片','btn:bWatch']]],
 ['設定',[['🎙️','她的聲線','web:聲線'],['🔈','電腦的聲音','panel'],['🎨','主題','web:主題'],['🔋','AI 用量','web:用量'],['💾','備份還原','web:備份還原']]]];
const drawer=$('#drawer'),scrim=$('#scrim');
function openDrawer(){{buildMenu();drawer.classList.add('open');scrim.classList.add('show')}}
function closeDrawer(){{drawer.classList.remove('open');scrim.classList.remove('show')}}
$('#bMenu').onclick=()=>drawer.classList.contains('open')?closeDrawer():openDrawer();
$('#dClose').onclick=closeDrawer;scrim.onclick=closeDrawer;
$('#tCal').onclick=()=>{{closeDrawer();openWeb('cal')}};
$('#bCal').onclick=()=>openWeb('cal');
function swRow(icon,label,sub,btn){{const b=document.createElement('button');b.type='button';b.className='row2';
  const i=document.createElement('span');i.textContent=icon;const t=document.createElement('span');t.textContent=label;
  if(sub){{const s=document.createElement('small');s.textContent=sub;t.appendChild(s)}}
  const sw=document.createElement('span');const sync=()=>sw.className='sw'+($('#'+btn).classList.contains('on')?' on':'');sync();
  b.append(i,t,sw);b.onclick=()=>{{$('#'+btn).click();sync()}};return b}}
function buildMenu(){{const body=$('#dBody');body.innerHTML='';const cloud=curMode==='cloud';
  MENU.forEach(([g,items],gi)=>{{const h=document.createElement('div');h.className='lt';h.textContent=g;body.appendChild(h);
    const grid=document.createElement('div');grid.className='tiles g-'+gi;
    for(const[ic,lb,act]of items){{const b=document.createElement('button');b.type='button';b.className='tile';
      const web=act.startsWith('web:'),alt=act.includes('|');if(web&&!cloud&&!alt)b.classList.add('dim');
      const i=document.createElement('span');i.className='ti';i.textContent=ic;b.appendChild(i);b.appendChild(document.createTextNode(lb));
      b.title=web&&!cloud&&!alt?'要先在 settings.txt 填 REMOTE_URL／REMOTE_TOKEN（雲端）':lb;
      b.onclick=()=>doAct(act);grid.appendChild(b)}}
    body.appendChild(grid);
    if(g==='設定'){{const l=document.createElement('div');l.className='list';
      l.appendChild(swRow('🔊','她說話有聲音','',  'bVoice'));l.appendChild(swRow('🎧','持續聆聽','說完自動送出，不用按','bAuto'));body.appendChild(l)}}}});
  const f=document.createElement('p');f.className='foot';
  f.textContent=cloud?'跟手機版、Discord 是同一份資料。也可以直接打 /玩遊戲、/記帳、/打卡、/游、/跳…':'灰色的要接上雲端（settings.txt 填 REMOTE_URL／REMOTE_TOKEN）才有。';
  body.appendChild(f)}}
function doAct(act){{let a=act;if(a.includes('|'))a=curMode==='cloud'?a.split('|')[0]:a.split('|')[1];
  if(a==='tray'){{closeDrawer();toggleTray(true);return}}
  if(a==='panel'){{closeDrawer();$('#panel').classList.add('show');return}}
  if(a.startsWith('btn:')){{closeDrawer();$('#'+a.slice(4)).click();return}}
  if(a.startsWith('cmd:')){{closeDrawer();send(a.slice(4));return}}
  if(a.startsWith('web:'))openWeb(a.slice(4))}}
/* ＋：互動與換裝（直接叫桌面上的她做） */
const CHIPS=[['傲嬌','【情绪|傲娇】'],['害羞','【情绪|害羞】'],['得意','【情绪|得意】'],['撒嬌','【情绪|撒娇】'],['打招呼','【动作|挥手打招呼】'],
  ['偷笑','【动作|捂嘴偷笑】'],['換長/短裙','【换裙|切换】'],['尾巴開關','【尾巴|切换】'],['戴眼鏡','【表情|黑框眼镜】'],['🐋 游上去','/游'],['🦘 跳一跳','/跳'],['恢復預設','【停|全部】']];
(function(){{const t=$('#tray');for(const[lb,cmd]of CHIPS){{const b=document.createElement('button');b.type='button';b.textContent=lb;
  b.onclick=()=>{{if(cmd.startsWith('/'))send(cmd);else api('/api/stage',{{raw:cmd}}).catch(()=>{{}})}};t.appendChild(b)}}}})();
function toggleTray(on){{const t=$('#tray');const v=on===undefined?!t.classList.contains('show'):on;t.classList.toggle('show',v);$('#bPlus').classList.toggle('on',v)}}
$('#bPlus').onclick=()=>toggleTray();
/* 手機版的功能直接在這個視窗裡打開（嵌進來的網頁，背景透明，面板從下面滑上來） */
const webov=$('#webov'),webfr=$('#webfr'),webload=$('#webload');
let webOrigin='',webReady=false,webWant='',webTimer=0;
function webShow(on){{webov.classList.toggle('show',on)}}
async function openWeb(name){{closeDrawer();toggleTray(false);
  if(curMode!=='cloud'){{sys('這個功能在雲端：要先在 settings.txt 填 REMOTE_URL／REMOTE_TOKEN');return}}
  webShow(true);
  if(webReady){{webfr.contentWindow.postMessage({{whale:'open',name}},webOrigin);return}}
  webWant=name;webload.classList.add('show');$('#webmsg').textContent='打開中…（雲端在睡覺的話要等半分鐘）';$('#webAlt').style.display='none';
  clearTimeout(webTimer);webTimer=setTimeout(()=>{{if(!webReady){{$('#webmsg').textContent='還沒打開…雲端可能還沒更新到新版，或網路比較慢。';$('#webAlt').style.display=''}}}},25000);
  if(!webfr.getAttribute('src')){{try{{const r=await api('/api/desk/embed',{{}});if(r.error)throw new Error(r.error);webOrigin=r.origin;webfr.src=r.url}}
    catch(e){{webload.classList.remove('show');webShow(false);sys('沒打開：'+e.message)}}}}}}
function webClose(){{webShow(false);webload.classList.remove('show');clearTimeout(webTimer)}}
$('#webX').onclick=()=>{{if(webReady)webfr.contentWindow.postMessage({{whale:'close'}},webOrigin);webClose()}};
$('#webAlt').onclick=async()=>{{const n=webWant||'menu';webClose();try{{const r=await api('/api/desk/open',{{open:n}});sys(r.note||'好了')}}catch(e){{sys('沒打開：'+e.message)}}}};
let webMouthSeq=0;
function webMouth(text){{const my=++webMouthSeq;let d=0;for(const c of mouthChunks(text)){{setTimeout(()=>{{if(my===webMouthSeq)api('/api/mouth',{{text:c}}).catch(()=>{{}})}},d);d+=Math.min(4200,300+c.length*190)}}}}
window.addEventListener('message',e=>{{if(!webOrigin||e.origin!==webOrigin||e.source!==webfr.contentWindow)return;const d=e.data||{{}};
  if(d.whale==='ready'){{webReady=true;clearTimeout(webTimer);webload.classList.remove('show');
    if(webWant&&webov.classList.contains('show'))webfr.contentWindow.postMessage({{whale:'open',name:webWant}},webOrigin);webWant=''}}
  else if(d.whale==='closed')webClose();
  else if(d.whale==='needauth'){{clearTimeout(webTimer);webload.classList.remove('show')}}
  else if(d.whale==='line'){{if(d.raw)api('/api/stage',{{raw:String(d.raw).slice(0,600)}}).catch(()=>{{}});if(d.text)webMouth(String(d.text).slice(0,300))}}}});
document.addEventListener('keydown',e=>{{if(e.key!=='Escape')return;if(webov.classList.contains('show')){{$('#webX').click()}}else if(drawer.classList.contains('open'))closeDrawer();else toggleTray(false)}});

/* ---------- 聊天 ---------- */
async function send(text){{
  text=(text||'').trim();if(!text||busy)return;
  stopSpeak();busy=true;sendB.disabled=true;stopListen();box.value='';box.style.height='';
  add('me',text);const t=typing();
  try{{
    const r=await api('/api/chat',{{text}});
    t.remove();
    if(r.error){{add('her','（'+r.error+'）','連線失敗')}}
    else if(r.lines&&r.lines.length){{
      const rv=addReveal(r.lines);
      if(r.who)setHint(r.who);
      addImg(r.image);addGallery(r.gallery);addVideos(r.videos);addBody(r.body);addMood(r.mood);if(r.open_map)openMap();if(r.note)sys(r.note);
      await say(r.spoken,r.raw,rv.set);
    }}
    else if(r.note){{addBody(r.body);sys(r.note)}}
  }}catch(e){{t.remove();add('her','（連不上聊天程式：'+e.message+'）','錯誤')}}
  busy=false;sendB.disabled=false;
  if(autoListen)setTimeout(startListen,400);else box.focus();
}}
sendB.onclick=()=>send(box.value);
box.addEventListener('keydown',e=>{{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){{e.preventDefault();send(box.value)}}}});
box.addEventListener('input',()=>{{box.style.height='auto';box.style.height=Math.min(box.scrollHeight,110)+'px'}});

/* ---------- 桌面功能：卡片（提醒、翻譯、看檔案）＋拖檔案進來 ---------- */
function addCard(ev){{
  const b=herRow();
  if(ev.tag){{const t=document.createElement('div');t.className='tag';t.textContent=ev.tag;b.appendChild(t)}}
  const c=document.createElement('div');c.className='card';c.textContent=ev.text||'';b.appendChild(c);
  if(ev.buttons&&ev.buttons.length){{const w=document.createElement('div');w.className='btns';
    for(const bt of ev.buttons){{const k=document.createElement('button');k.className='mini';k.textContent=bt.label;
      k.onclick=async()=>{{w.querySelectorAll('button').forEach(x=>x.disabled=true);
        try{{const r=await api(bt.path,bt.body||{{}});sys(r.error?'沒成功：'+r.error:(r.note||'好了'))}}catch(e){{sys('沒成功：'+e.message)}}}};
      w.appendChild(k)}}
    b.appendChild(w)}}
  msgs.scrollTop=msgs.scrollHeight;
}}
let dragN=0;
window.addEventListener('dragenter',e=>{{if(e.dataTransfer&&[...e.dataTransfer.types].includes('Files')){{dragN++;$('#drop').classList.add('show')}}}});
window.addEventListener('dragleave',()=>{{dragN=Math.max(0,dragN-1);if(!dragN)$('#drop').classList.remove('show')}});
window.addEventListener('dragover',e=>e.preventDefault());
window.addEventListener('drop',async e=>{{
  e.preventDefault();dragN=0;$('#drop').classList.remove('show');
  const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0];if(!f)return;
  if(f.size>15*1024*1024){{sys('📎 檔案太大了（最多 15 MB）');return}}
  add('me','📎 '+f.name);
  try{{const r=await fetch('/api/desk/drop',{{method:'POST',headers:{{'X-UI-Token':TOKEN,'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(f.name)}},body:f}});
    const j=await r.json();if(j.error)sys('📎 '+j.error)}}catch(err){{sys('📎 傳不過去：'+err.message)}}
}});

/* ---------- 背景事件（喝水提醒）---------- */
async function poll(){{
  try{{
    const r=await api('/api/events?after='+(lastEv<0?0:lastEv));
    const first=lastEv<0;lastEv=r.latest;
    ttsOn=!!r.tts;sttOn=!!r.stt;lookOn=!!r.look;curMode=r.mode||'';$('#bWatch').classList.toggle('on',!!r.watching);
    $('#dot').className='dot '+(r.stage?'ok':'bad');
    const m={{cloud:'雲端的她，記憶和 Discord 共用',local:'本機模式（不進共用記憶）',none:'還沒設定 LLM'}}[r.mode]||'';
    $('#status').textContent=(r.stage?'已連上桌面的她':'找不到桌面的她')+' · '+m;
    if(!infoShown){{infoShown=true;
      sys('聲音：'+(ttsOn?'伺服器合成（GPT-SoVITS 或 edge-tts）':'瀏覽器內建'+(voices.length?'（'+voices.length+' 個中文聲音）':'（找不到中文聲音！）'))
        +'　聽你說話：'+(sttOn?'雲端辨識':'瀏覽器內建'))}}
    if(!first){{
      for(const ev of r.events){{
        if(ev.kind==='note'){{sys(ev.text);continue}}
        if(ev.kind==='mute'){{voiceOn=!ev.on;save('voiceOn',voiceOn);$('#bVoice').classList.toggle('on',voiceOn);if(!voiceOn)stopSpeak();sys(ev.on?'🔇 已靜音（右下角小魚選單可取消）':'🔊 取消靜音');continue}}
        if(ev.kind==='card'){{addCard(ev);if(!busy&&ev.spoken)await say(ev.spoken,null,null);continue}}
        if(ev.kind==='ptt_text'){{if(busy){{box.value=ev.text;sys('🎙️ 她還在回上一句，聽到的話先放在輸入框')}}else send(ev.text);continue}}
        if(ev.kind==='say'&&ev.silent){{const rv=addReveal(ev.lines||[ev.text],ev.tag);rv.set(1);continue}}
        if(ev.kind==='say'){{
          if(busy){{if(ev.image){{add('her',ev.text,ev.tag);addImg(ev.image)}}continue}}
          const rv=addReveal(ev.lines||[ev.text],ev.tag);addImg(ev.image);
          await say(ev.spoken||ev.text,null,rv.set);
        }}
      }}
    }}
  }}catch(e){{$('#dot').className='dot bad';$('#status').textContent='和聊天程式斷線了'}}
  setTimeout(poll,document.hidden?6000:1200);   // 🔋 視窗縮小／被擋住時少問一點
}}

/* ---------- 開始 ---------- */
$('#go').onclick=()=>{{
  $('#splash').remove();started=true;
  $('#bVoice').classList.toggle('on',voiceOn);$('#bAuto').classList.toggle('on',autoListen);
  loadVoices();
  sys('可以直接打字，或按 🎤 對她說話。輸入 /water 可以測試喝水提醒。');
  sys('「畫…」叫她用 ComfyUI 畫圖　「做一張梗圖 主題」　「來張梗圖」　「撈影片 關鍵字」');
  sys('📎 檔案拖進這裡或拖到她身上給她看　/今天＝今天的總覽　/走走、/別走＝讓她走動或站好　/玩遊戲＝手機版遊戲間　按住 F8 講話　（桌面版 2026.12.08）');
  poll();
  if(autoListen)startListen();else box.focus();
}};
</script></body></html>
"""


# ----------------------------------------------------------------------------
def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.environ.get("LOCALAPPDATA")):
        if base:
            p = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if p.exists():
                return str(p)
    return None


def open_window(url, how):
    how = (how or "edge").strip().lower()
    if how == "none":
        return
    edge = find_edge() if how == "edge" else None
    if edge:
        try:
            subprocess.Popen([edge, "--app=" + url, "--window-size=460,780"])
            return
        except Exception as e:
            print("[提示] 開 Edge 視窗失敗（%s），改用預設瀏覽器。" % e)
    webbrowser.open(url)


DESK_VERSION = "2026.12.09b"


def main():
    global APP
    print("桌面版 " + DESK_VERSION)
    cfg = sc.load_settings()
    APP = App(cfg)
    if APP.mode() == "none":
        print("還沒有可用的 LLM：請在 settings.txt 填金鑰，或填 REMOTE_URL / REMOTE_TOKEN。")
        return 1
    if APP.remote.enabled() and APP.remote.problem():
        print("[雲端設定有誤] " + APP.remote.problem())

    if not APP.tts.url:
        if APP.edge.available():
            print("語音：edge-tts（%s）" % APP.edge.voice)
        else:
            print("語音：瀏覽器內建（沒聲音的話，雙擊 install_voice.bat 裝 edge-tts 會穩很多）")
    print("聽你說話：%s" % ("雲端 Whisper／Gemini 聽寫（說完會把錄音送去辨識）" if APP.stt_on() else "瀏覽器內建（可能不穩；填 GROQ_API_KEY 會穩很多）"))
    if APP.tts.url:
        if APP.tts.problem():
            print("[本機語音設定有誤] " + APP.tts.problem())
        else:
            print("本機語音：GPT-SoVITS %s（連不上會自動改用瀏覽器語音）" % APP.tts.url)
            if APP.tts.text_lang == "ja":
                print("  注意：TTS_TEXT_LANG=ja 會把每一句要念的台詞送到 Google 翻譯。")
    port = to_int(cfg.get("UI_PORT"), 8765)
    srv = None
    for p in range(port, port + 10):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    if srv is None:
        print("連接埠 %d～%d 都被佔用了，請關掉其他的 stage_ui 再試。" % (port, port + 9))
        return 1
    srv.daemon_threads = True
    url = "http://127.0.0.1:%d/" % srv.server_port
    APP.ui_port = srv.server_port                 # 🖥️ 「全部功能」視窗要知道把她的話轉回哪裡

    if os.name == "nt" and cfg.get("HANDLE", "1").strip().lower() not in ("0", "false", "off", "no"):
        try:
            env = dict(os.environ, DAFEIYU_UI_TOKEN=APP.token, DAFEIYU_UI_PORT=str(srv.server_port))
            subprocess.Popen([sys.executable, str(Path(__file__).with_name("pet_handle.py"))], env=env)
            print("小移動鍵：按住她腳下的「⠿ 移動」拖曳（settings.txt 設 HANDLE=0 可關閉）")
        except Exception as e:
            print("[提示] 小移動鍵沒能啟動：%s" % e)
    if os.name == "nt" and cfg.get("TRAY", "1").strip().lower() not in ("0", "false", "off", "no"):
        try:
            env = dict(os.environ, DAFEIYU_UI_TOKEN=APP.token, DAFEIYU_UI_PORT=str(srv.server_port))
            subprocess.Popen([sys.executable, str(Path(__file__).with_name("pet_tray.py"))], env=env)
        except Exception as e:
            print("[提示] 系統匣小魚沒能啟動：%s" % e)
    threading.Thread(target=APP.connect_stage, daemon=True).start()
    if dl is not None:
        try:
            APP.desk = dl.DesktopLife(APP, cfg)
            APP.desk.start()
            for line in APP.desk.banner():
                print(line)
        except Exception as e:
            APP.desk = None
            print("[桌面功能沒啟動] %s" % e)
    if APP.water_on:
        threading.Thread(target=APP.water_loop, daemon=True).start()
        print("喝水提醒：每天 %d～%d 點整點（輸入 /water 可立刻測試）" % (APP.water_start, APP.water_end))
    if APP.extras is not None:
        threading.Thread(target=APP.extras.speak_up_loop, daemon=True).start()
        for line in APP.extras.banner():
            print(line)
    elif APP.miss_on:
        threading.Thread(target=APP.miss_loop, daemon=True).start()
        print("主動找你：%d 分鐘沒理她就會出聲，連續最多 2 次（settings.txt 設 PROACTIVE=0 可關閉）" % APP.miss_min)
    print("聊天視窗：%s" % url)
    print("模式：%s　（這個黑視窗請縮小就好，關掉它聊天和喝水提醒就停了）" % {"cloud": f"雲端{_PT}（共用記憶）", "local": "本機 LLM"}[APP.mode()])
    threading.Timer(0.8, open_window, args=(url, cfg.get("UI_BROWSER"))).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
