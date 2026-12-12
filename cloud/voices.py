"""
🎙️ 聲線系統（網頁版）：在手機 ☰ → 設定 → 「她的聲線」換聲音、試聽。

- 選擇存在手機裡（localStorage），每次呼叫 API 會帶 X-Voice / X-Voice-Style 標頭。
  沒選就用環境變數 TTS_VOICE（預設 zh-TW-HsiaoChenNeural），跟以前完全一樣。
- 英文聲線（lang="en"）：畫面上的字幕、聊天紀錄都還是中文，只有「念出來的聲音」翻成英文。
  翻譯只送「要念的那一句」給 AI，系統提示只有兩行（不帶人設、記憶、聊天紀錄），所以很省 token；
  同一句翻過就記住，不會重翻。翻譯失敗或太慢（8 秒）就退回預設中文聲線，不會沒聲音。
- 「外國腔講中文」（Multilingual 聲線）不用翻譯，直接念中文，0 額外 token。
- 試聽用固定的範例句（英文已經翻好寫死），試聽不花 AI。
- Discord 那邊不受影響，照舊用 TTS_VOICE。
"""
import asyncio
import base64
import os
import re
import time
from collections import OrderedDict

from aiohttp import web

import tts as tts_mod

try:
    from ai_router import ChatRequest
except Exception:          # 測試環境沒有 ai_router 也能 import
    ChatRequest = None

# id 就是 Edge-TTS 的聲線名稱。lang：zh＝念中文；en＝翻成英文再念
# rate/pitch：這個聲線自己的基準（英文聲線本來就比較自然，不另外壓低）
VOICES = [
    {"id": "zh-TW-HsiaoChenNeural", "label": "曉臻・台灣（預設）", "lang": "zh", "group": "中文",
     "desc": "原本的聲音，溫柔", "rate": "+5%", "pitch": "-2Hz"},
    {"id": "zh-TW-HsiaoYuNeural", "label": "曉雨・台灣", "lang": "zh", "group": "中文",
     "desc": "比較年輕、清脆", "rate": "+5%", "pitch": "+0Hz"},
    {"id": "zh-CN-XiaoxiaoNeural", "label": "曉曉・大陸", "lang": "zh", "group": "中文",
     "desc": "表情多、很會撒嬌", "rate": "+5%", "pitch": "+0Hz"},
    {"id": "zh-CN-XiaoyiNeural", "label": "曉伊・大陸", "lang": "zh", "group": "中文",
     "desc": "活潑、有點傲嬌", "rate": "+5%", "pitch": "+0Hz"},
    {"id": "en-US-AvaMultilingualNeural", "label": "Ava・外國腔講中文", "lang": "zh", "group": "外國腔講中文",
     "desc": "美國女生念中文，不用翻譯", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-US-EmmaMultilingualNeural", "label": "Emma・外國腔講中文", "lang": "zh", "group": "外國腔講中文",
     "desc": "美國女生念中文，比較開朗", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-US-AriaNeural", "label": "Aria・美式英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "自然、有情緒", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-US-JennyNeural", "label": "Jenny・美式英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "親切、像朋友聊天", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-US-AnaNeural", "label": "Ana・美式英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "小女生的聲音", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-GB-SoniaNeural", "label": "Sonia・英式英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "英國腔，有點高冷", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-GB-MaisieNeural", "label": "Maisie・英式英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "英國小女生", "rate": "+0%", "pitch": "+0Hz"},
    {"id": "en-AU-NatashaNeural", "label": "Natasha・澳洲英文", "lang": "en", "group": "英文（字幕還是中文）",
     "desc": "澳洲腔", "rate": "+0%", "pitch": "+0Hz"},
]
_BY_ID = {v["id"]: v for v in VOICES}

# 語氣：在聲線自己的基準上再加減（跟 Discord 的 !tts preset 同名）
STYLES = [
    {"id": "normal", "label": "平常", "rate": 0, "pitch": 0},
    {"id": "calm", "label": "溫柔慢慢講", "rate": -10, "pitch": -1},
    {"id": "lively", "label": "活潑", "rate": 8, "pitch": 3},
    {"id": "sleepy", "label": "想睡", "rate": -18, "pitch": -3},
]
_STYLE = {s["id"]: s for s in STYLES}

SAMPLE_ZH = "今天也要記得喝水喔，不然我會生氣的。"
SAMPLE_EN = "Don't forget to drink some water today, or I'll get mad at you."

_NUM_RE = re.compile(r"^([+-]?\d+)")


def _shift(base, delta, unit):
    m = _NUM_RE.match(base or "")
    n = int(m.group(1)) if m else 0
    n += delta
    return f"{'+' if n >= 0 else ''}{n}{unit}"


def settings_for(voice_id, style_id, base_settings):
    """回傳 (edge-tts 設定 dict, lang)。不認識的聲線就用 base_settings（環境變數那組）。"""
    s = dict(base_settings)
    v = _BY_ID.get((voice_id or "").strip())
    lang = "zh"
    if v and v["id"] != base_settings.get("voice"):
        s.update(voice=v["id"], rate=v["rate"], pitch=v["pitch"])
        lang = v["lang"]
    elif v:
        lang = v["lang"]
    st = _STYLE.get((style_id or "").strip())
    if st and (st["rate"] or st["pitch"]):
        s["rate"] = _shift(s["rate"], st["rate"], "%")
        s["pitch"] = _shift(s["pitch"], st["pitch"], "Hz")
    return s, lang


def from_request(request, base_settings):
    h = request.headers
    return settings_for(h.get("X-Voice", ""), h.get("X-Voice-Style", ""), base_settings)


# ---------------- 中文 → 英文（只翻要念的那句，很短的系統提示）----------------
_TR_SYSTEM = (
    "Translate the Chinese line into natural spoken English, as a playful, slightly tsundere young woman "
    "talking casually to her boyfriend. Keep it short and conversational. Romanize names. "
    "Output ONLY the English line, no quotes, no notes."
)
_tr_cache = OrderedDict()
_CJK = re.compile(r"[㐀-鿿]")


def _clean_en(s):
    s = (s or "").strip().strip('"“”「」').split("\n")[0].strip()
    s = re.sub(r"\*[^*]*\*|\([^)]*\)", "", s).strip()
    if len(s) > 400:
        cut = s[:400]
        idx = max(cut.rfind(c) for c in ".!?")
        s = cut[: idx + 1] if idx > 150 else cut
    return s


async def to_english(service, speech_zh, timeout=8):
    """把已經整理好的中文語音稿翻成英文。失敗回 None。"""
    if not speech_zh or not _CJK.search(speech_zh):
        return speech_zh or None
    if speech_zh in _tr_cache:
        _tr_cache.move_to_end(speech_zh)
        return _tr_cache[speech_zh]
    router = getattr(service, "router", None)
    if router is None or ChatRequest is None:
        return None
    try:
        res = await asyncio.wait_for(router.generate(ChatRequest(
            _TR_SYSTEM, [{"role": "user", "content": speech_zh}],
            max_tokens=min(260, 80 + len(speech_zh) * 2), temperature=0.3)), timeout)
        en = _clean_en(getattr(res, "text", "") or "")
    except Exception as e:
        print(f"⚠️ 聲線翻譯失敗或太慢：{str(e)[:120]}")
        return None
    if not en or _CJK.search(en):
        return None
    _tr_cache[speech_zh] = en
    while len(_tr_cache) > 300:
        _tr_cache.popitem(last=False)
    return en


async def _mp3_b64(speech, settings):
    path = tts_mod.temp_mp3_path("webtts_")
    try:
        await tts_mod.generate_voice(speech, settings, path)
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    finally:
        if os.path.exists(path):
            os.remove(path)


async def synthesize(text, settings, lang, service, base_settings):
    """回傳 mp3 base64（或 None）。英文聲線先翻譯；翻不出來或英文聲線壞掉就用預設中文聲線念。"""
    speech = tts_mod.prepare_speech_text(text)
    if not speech:
        return None
    if lang == "en":
        en = await to_english(service, speech)
        if en:
            try:
                return await _mp3_b64(en, settings)
            except Exception as e:
                print(f"⚠️ 英文聲線 {settings.get('voice')} 生成失敗，改用預設：{str(e)[:100]}")
        settings = base_settings
    try:
        return await _mp3_b64(speech, settings)
    except Exception:
        if settings is base_settings or settings.get("voice") == base_settings.get("voice"):
            raise
        print(f"⚠️ 聲線 {settings.get('voice')} 生成失敗，改用預設")
        return await _mp3_b64(speech, base_settings)


# ---------------- 哪些聲線 Edge-TTS 真的有（查不到就全部列出）----------------
_avail = {"at": 0.0, "names": None}


async def available_names():
    if _avail["names"] is not None and time.time() - _avail["at"] < 6 * 3600:
        return _avail["names"]
    try:
        import edge_tts
        raw = await asyncio.wait_for(edge_tts.list_voices(), 6)
        names = {v.get("ShortName") for v in raw}
        _avail.update(at=time.time(), names=names)
        return names
    except Exception as e:
        print(f"⚠️ 查 Edge-TTS 聲線清單失敗（先全部列出）：{str(e)[:100]}")
        _avail["at"] = time.time() - 6 * 3600 + 600     # 10 分鐘後再試
        return None


_preview_cache = OrderedDict()


def setup(app, service, authorized, base_settings):
    async def handle_voices(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        names = await available_names()
        default = base_settings.get("voice")
        items = [dict(v) for v in VOICES if names is None or v["id"] in names]
        if default and default not in {v["id"] for v in items}:
            items.insert(0, {"id": default, "label": f"{default}（目前預設）", "lang": "zh", "group": "中文",
                             "desc": "Render 環境變數 TTS_VOICE 設的", "rate": base_settings.get("rate"),
                             "pitch": base_settings.get("pitch")})
        return web.json_response({"default": default, "voices": items,
                                  "styles": [{"id": s["id"], "label": s["label"]} for s in STYLES],
                                  "sample_zh": SAMPLE_ZH, "sample_en": SAMPLE_EN})

    async def handle_preview(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            body = await request.json()
        except Exception:
            body = {}
        vid = str(body.get("voice") or "")[:60]
        sid = str(body.get("style") or "")[:20]
        if vid and vid not in _BY_ID and vid != base_settings.get("voice"):
            return web.json_response({"error": "沒有這個聲線"}, status=400)
        settings, lang = settings_for(vid, sid, base_settings)
        key = (settings["voice"], settings["rate"], settings["pitch"])
        b64 = _preview_cache.get(key)
        if b64 is None:
            try:
                b64 = await _mp3_b64(SAMPLE_EN if lang == "en" else SAMPLE_ZH, settings)
            except Exception as e:
                print(f"⚠️ 試聽 {settings['voice']} 失敗：{str(e)[:120]}")
                return web.json_response({"error": "這個聲線現在念不出來，換一個試試"}, status=502)
            _preview_cache[key] = b64
            while len(_preview_cache) > 40:
                _preview_cache.popitem(last=False)
        return web.json_response({"audio_base64": b64, "audio_mime": "audio/mpeg",
                                  "subtitle": SAMPLE_ZH, "spoken": SAMPLE_EN if lang == "en" else SAMPLE_ZH})

    app.router.add_get("/api/voices", handle_voices)
    app.router.add_post("/api/voices/preview", handle_preview)
