"""語音轉文字（STT）：優先用 Groq Whisper，沒有時退回 Gemini 音訊理解。"""
import asyncio
import json

import aiohttp

import config as C

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_STT_MODEL = "whisper-large-v3-turbo"


def has_stt():
    return bool(C.GROQ_API_KEY or C.GEMINI_API_KEY)


def _guess_ext(mime, filename=""):
    fn = (filename or "").lower()
    for ext in (".m4a", ".mp4", ".webm", ".ogg", ".wav", ".mp3"):
        if fn.endswith(ext):
            return ext.lstrip(".")
    m = (mime or "").lower()
    if "mp4" in m or "m4a" in m or "aac" in m:
        return "mp4"
    if "ogg" in m:
        return "ogg"
    if "wav" in m:
        return "wav"
    if "mpeg" in m or "mp3" in m:
        return "mp3"
    return "webm"


async def _transcribe_groq(audio_bytes, mime, filename=""):
    ext = _guess_ext(mime, filename)
    form = aiohttp.FormData()
    form.add_field("file", audio_bytes, filename=f"voice.{ext}", content_type=mime or f"audio/{ext}")
    form.add_field("model", GROQ_STT_MODEL)
    form.add_field("language", "zh")
    form.add_field("prompt", "繁體中文，台灣日常口語。")
    headers = {"Authorization": f"Bearer {C.GROQ_API_KEY}"}

    async with aiohttp.ClientSession() as session:
        async with session.post(
            GROQ_STT_URL, data=form, headers=headers,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as r:
            body = await r.text()
            if r.status != 200:
                raise RuntimeError(f"groq stt {r.status}: {body[:150]}")
            data = json.loads(body)
            return (data.get("text") or "").strip()


async def _transcribe_gemini(audio_bytes, mime):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=C.GEMINI_API_KEY)
    model = (C.GEMINI_CHAT_MODELS[0] if C.GEMINI_CHAT_MODELS else "gemini-3.5-flash-lite")
    clean_mime = (mime or "audio/mp4").split(";")[0].strip()
    resp = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=model,
            contents=[
                types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime),
                "請將這段語音逐字轉寫成繁體中文（台灣口語），不要加任何解釋、標點以外的符號或額外文字；如果完全聽不到人聲請回覆空字串。",
            ],
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=300),
        ),
        timeout=30,
    )
    return (resp.text or "").strip()


async def transcribe(audio_bytes, mime="audio/mp4", filename=""):
    """將音訊 bytes 轉成繁體中文文字。失敗時丟出例外。"""
    if not audio_bytes:
        return ""
    last_err = None
    if C.GROQ_API_KEY:
        try:
            text = await _transcribe_groq(audio_bytes, mime, filename)
            if text:
                return text
        except Exception as e:
            last_err = e
            print(f"⚠️ Groq STT 失敗：{str(e)[:120]}")
    if C.GEMINI_API_KEY:
        try:
            return await _transcribe_gemini(audio_bytes, mime)
        except Exception as e:
            last_err = e
            print(f"⚠️ Gemini STT 失敗：{str(e)[:120]}")
    if last_err:
        raise last_err
    raise RuntimeError("未設定 GROQ_API_KEY 或 GEMINI_API_KEY，無法辨識語音")
