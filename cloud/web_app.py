"""網頁版 App（iOS Safari / PWA）後端路由：共享記憶、語音輸入(STT)、語音輸出(TTS)、AI 動作指令。"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import base64
import mimetypes
import os
import re
import secrets
import time

from aiohttp import web

import config as C
import memory as memory_mod
import stt as stt_mod
import tts as tts_mod
import voices as voices_mod
import web_media
import persona as persona_mod
from chat_service import sticker_gate

# 確保精簡版 Linux 容器（如 Render）也能正確辨識網頁與 ES Module MIME 類型
mimetypes.add_type("text/html", ".html")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/png", ".png")

AUTH_COOKIE = "whale_auth"
COOKIE_MAX_AGE = 400 * 24 * 3600   # 「記住這台裝置」：解鎖一次後 400 天內不用再打密碼

# 搖手機會寫進「近期自身行為」，讓她（網頁和 Discord 兩邊）都知道剛剛被搖過
memory_mod.EVENT_LABELS.setdefault("phone_shake", f"被{C.OWNER_NAME}搖晃手機、晃得頭暈，當時說了")
SHAKE_MIN_GAP = 10 * 60            # 10 分鐘內只記一次，免得把其他近期行為擠掉

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEBAPP_DIR = os.path.join(BASE_DIR, "webapp")


# ---------- 版本號（☰ 選單最下面會顯示，用來確認手機拿到的是不是新版） ----------
APP_VERSION = "2026.12.09"


def version_text():
    commit = (os.getenv("RENDER_GIT_COMMIT") or "").strip()[:7]
    return APP_VERSION + (" · " + commit if commit else "")


# ---------- 讓手機一定拿新檔 ----------
# 網頁程式（.js .css .html .json）每次都問伺服器「有沒有新的」，沒改就回 304、很快；
# 模型和 Live2D 核心（models/ vendor/ vendor8/）很大又不常改，讓手機存 7 天，第二次打開快很多。
_NO_CACHE_EXT = (".js", ".mjs", ".css", ".html", ".json", ".webmanifest")
_LONG_CACHE_DIRS = ("/models/", "/vendor/", "/vendor8/")


async def _cache_policy(request, response):
    path = request.path
    if path.startswith(_LONG_CACHE_DIRS) or path.startswith("/api/") or path.startswith("/pet/"):
        return
    if path == "/" or path.endswith(_NO_CACHE_EXT):
        response.headers["Cache-Control"] = "no-cache"


# ---------- 桌面用 REMOTE_TOKEN（= PET_API_TOKEN）就能拿網頁版的資料 ----------
# 以前桌面要另外填網頁密碼（WEB_TOKEN），密碼多放一個地方就多一個外洩點。
# 現在桌面帶「Bearer 桌寵通行碼」打下面這幾條，伺服器認得就當作已登入；其他網址照舊只認網頁密碼。
DESK_PATHS = ("/api/reminders", "/api/schedule", "/api/nudge", "/api/together", "/api/ledger")


@web.middleware
async def desk_key_bridge(request, handler):
    pet = os.getenv("PET_API_TOKEN", "").strip()
    webt = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    if len(pet) >= 16 and len(webt) >= 16 and request.path.startswith(DESK_PATHS):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer ") and secrets.compare_digest(a[7:].strip().encode(), pet.encode()):
            h = request.headers.copy()
            h["Authorization"] = "Bearer " + webt
            request = request.clone(headers=h)
    return await handler(request)


# ---------- 🖥️ 桌面版打開「全部功能」視窗：不用再輸入網頁密碼 ----------
# 電腦帶「Bearer 桌寵通行碼」來拿一個 90 秒內有效、只能用一次的通行碼，
# 再用 Edge 小視窗打開 /desk?code=…，伺服器認得就發登入 cookie、轉到 /?desk=1（桌面模式）。
# 網頁密碼不用放在電腦上，通行碼過期或用過就沒用了。
_DESK_CODES = {}
DESK_CODE_TTL = 90


def _pet_token_ok(request):
    pet = os.getenv("PET_API_TOKEN", "").strip()
    a = request.headers.get("Authorization", "")
    return bool(pet) and a.lower().startswith("bearer ") and secrets.compare_digest(a[7:].strip().encode(), pet.encode())


def _extract_token(request):
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.headers.get("X-Token") or request.query.get("token")
            or request.cookies.get(AUTH_COOKIE) or "").strip()




_TEXT_TYPES = {".js": "application/javascript", ".mjs": "application/javascript", ".html": "text/html",
               ".json": "application/json", ".css": "text/css", ".webmanifest": "application/manifest+json"}
_text_cache = {}


def personalize(text):
    """把網頁檔裡的角色名／使用者名／App 名／模型位置換成 persona/character.json 的設定。"""
    for a, b in persona_mod.web_replacements():
        text = text.replace(a, b)
    return text


def personalized_file(path):
    """讀網頁文字檔並換掉人設字（依檔案修改時間快取）。"""
    mt = os.path.getmtime(path)
    hit = _text_cache.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    with open(path, "r", encoding="utf-8") as f:
        text = personalize(f.read())
    _text_cache[path] = (mt, text)
    return text


def setup_web_routes(app, service, memory, tts_settings=None, ready=None, get_channel=None):
    ready = ready or (lambda: True)   # 記憶還沒從備份還原好之前不接受聊天，避免寫進空資料庫
    tts_settings = tts_settings or tts_mod.load_tts_settings()

    async def _synthesize_mp3_b64(text, request):
        """🎙️ 照手機選的聲線念（英文聲線：只有聲音翻成英文，字幕照樣中文）。"""
        settings, lang = voices_mod.from_request(request, tts_settings)
        return await voices_mod.synthesize(text, settings, lang, service, tts_settings)
    access_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()

    def authorized(request):
        if not access_token:
            return True
        return secrets.compare_digest(_extract_token(request), access_token)

    async def handle_health(request):
        return web.Response(text="alive")

    async def handle_index(request):
        index_path = os.path.join(WEBAPP_DIR, "index.html")
        if not os.path.isfile(index_path):
            return web.Response(
                text="<h1>找不到 webapp/index.html</h1><p>請確認 GitHub 倉庫內有包含 webapp 資料夾。</p>",
                content_type="text/html",
                charset="utf-8",
                status=500,
            )
        html = personalized_file(index_path)
        return web.Response(
            text=html,
            content_type="text/html",
            charset="utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    async def handle_manifest(request):
        manifest_path = os.path.join(WEBAPP_DIR, "manifest.webmanifest")
        if not os.path.isfile(manifest_path):
            return web.json_response({"error": "manifest not found"}, status=404)
        raw = personalized_file(manifest_path)
        return web.Response(
            text=raw,
            content_type="application/manifest+json",
            charset="utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    async def handle_status(request):
        ok = authorized(request)
        resp = web.json_response({
            "ok": True,
            "owner_name": C.OWNER_NAME,
            "stt_available": stt_mod.has_stt(),
            "tts_available": True,
            "auth_required": bool(access_token),
            "authorized": ok,
            "version": version_text(),
            "channel_id": str(C.TARGET_CHANNEL_ID),
        })
        if ok and access_token:
            # 密碼對了就發一個長效 cookie（HttpOnly，網頁 JS 讀不到），之後打開就直接進去
            resp.set_cookie(AUTH_COOKIE, access_token, max_age=COOKIE_MAX_AGE,
                            httponly=True, secure=request.secure or request.headers.get("X-Forwarded-Proto") == "https",
                            samesite="Lax", path="/")
        return resp

    async def handle_desk_pass(request):
        """POST /api/desk/pass（桌面版用桌寵通行碼來拿）→ {"path": "/desk?code=…"}"""
        if not _pet_token_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        now = time.time()
        for c, exp in list(_DESK_CODES.items()):
            if exp < now:
                _DESK_CODES.pop(c, None)
        while len(_DESK_CODES) >= 20:
            _DESK_CODES.pop(next(iter(_DESK_CODES)))
        code = secrets.token_urlsafe(24)
        _DESK_CODES[code] = now + DESK_CODE_TTL
        return web.json_response({"ok": True, "path": "/desk?code=" + code, "ttl": DESK_CODE_TTL,
                                  "version": version_text()})

    async def handle_desk(request):
        """GET /desk?code=…：通行碼對就發登入 cookie；不管對不對都轉到桌面模式（不對就照常輸入密碼）。
        &embed=1：嵌在電腦聊天視窗裡（iframe）。一般的 cookie 在別人的頁面裡送不出去，
        所以發一個「分區 cookie」（Partitioned）：只在「電腦聊天視窗裡的這個網頁」有效，別的網站拿不到。"""
        exp = _DESK_CODES.pop(request.query.get("code", ""), 0)
        embed = request.query.get("embed") == "1"
        resp = web.HTTPFound("/?desk=1&embed=1" if embed else "/?desk=1")
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if exp > time.time() and access_token:
            if embed:
                # 自己寫 Set-Cookie：很多 Python 版本的 http.cookies 還不認得 Partitioned
                resp.headers.add("Set-Cookie", "%s=%s; Max-Age=%d; Path=/; Secure; HttpOnly; SameSite=None; Partitioned"
                                 % (AUTH_COOKIE, access_token, COOKIE_MAX_AGE))
            else:
                resp.set_cookie(AUTH_COOKIE, access_token, max_age=COOKIE_MAX_AGE,
                                httponly=True, secure=request.secure or request.headers.get("X-Forwarded-Proto") == "https",
                                samesite="Lax", path="/")
        raise resp

    async def handle_logout(request):
        resp = web.json_response({"ok": True})
        resp.del_cookie(AUTH_COOKIE, path="/")
        return resp

    async def handle_event(request):
        """網頁版的身體事件（目前只有 shake）：寫進共享記憶，不叫 AI，不會被當成你說的話。"""
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "還在醒來"}, status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)
        if body.get("type") != "shake":
            return web.json_response({"error": "unknown event"}, status=400)
        line = str(body.get("line") or "").strip()[:60] or "哇啊——別晃了啦！"
        now = time.time()
        last = float(memory.kv_get("last_phone_shake", "0") or 0)
        if now - last < SHAKE_MIN_GAP:
            return web.json_response({"ok": True, "recorded": False})
        memory.kv_set("last_phone_shake", str(now))
        # 事件：進系統提示的【近期自身行為】；聊天紀錄：在歷史裡看得到發生過
        memory.record_event("phone_shake", C.TARGET_CHANNEL_ID, None, line, log_message=False)
        memory.add_message(C.TARGET_CHANNEL_ID, "assistant", f"（被{C.OWNER_NAME}搖手機搖得頭暈）{line}")
        return web.json_response({"ok": True, "recorded": True})

    async def handle_history(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "還在醒來，請稍等 10～30 秒"}, status=503)
        try:
            limit = min(max(int(request.query.get("limit", 30)), 1), 100)
        except ValueError:
            limit = 30
        from chat_service import shared_recent      # 連 Discord 那邊剛聊的也一起顯示
        msgs = shared_recent(memory, C.TARGET_CHANNEL_ID, limit=limit)
        return web.json_response({"messages": msgs})

    async def handle_stt(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            reader = await request.multipart()
            field = await reader.next()
            while field is not None and field.name != "audio":
                field = await reader.next()
            if field is None:
                return web.json_response({"error": "缺少 audio 欄位"}, status=400)
            audio_bytes = await field.read(decode=False)
            mime = field.headers.get("Content-Type", "audio/mp4")
            filename = field.filename or ""
        except Exception as e:
            return web.json_response({"error": f"讀取音訊失敗：{e}"}, status=400)

        if not audio_bytes:
            return web.json_response({"text": ""})
        try:
            text = await stt_mod.transcribe(audio_bytes, mime=mime, filename=filename)
            return web.json_response({"text": text})
        except Exception as e:
            print(f"⚠️ /api/stt 失敗：{str(e)[:150]}")
            return web.json_response({"error": f"語音辨識失敗：{str(e)[:120]}"}, status=502)

    async def handle_chat(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "我還在醒來，等 10～30 秒再說話。"}, status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)

        user_text = (body.get("text") or "").strip()
        want_tts = body.get("want_tts", True)
        _nudge = getattr(service, "nudge", None)
        if _nudge is not None:
            _nudge.on_user()          # 你回她了（已讀不回的計時結束）

        # 📷 照片：手機先縮好再傳（data URL），她用看圖的 AI 看
        image = None
        if body.get("image"):
            got = web_media.decode_data_url(body.get("image"))
            if not got:
                return web.json_response({"error": "照片讀不到，換一張或重拍試試"}, status=400)
            image = web_media.shrink(*got, side=1280)
        # 😀 你傳貼圖給她：記成一句話，圖也給她看
        sent_sticker = None
        if body.get("sticker_id"):
            sent_sticker = web_media.find_sticker(memory, body.get("sticker_id"))
            if not sent_sticker:
                return web.json_response({"error": "找不到這張貼圖"}, status=404)
            if image is None:
                image = await web_media.sticker_bytes(memory, sent_sticker, get_channel)
                if image is not None:
                    image = web_media.shrink(*image, side=512, keep_alpha=True)
                    if image[1] == "image/gif":
                        image = None
            note = f"（傳了一張貼圖給妳：{sent_sticker['caption']}）"
            user_text = (user_text + "\n" + note) if user_text else note
        if image is not None and body.get("image"):
            user_text = (user_text or "你看這張照片！") + "\n[附上一張照片]"
        if not user_text:
            return web.json_response({"error": "訊息不能為空"}, status=400)
        plain = image is None and sent_sticker is None

        # 🍚「/餵 大白飯」「給妳吃蛋糕」：餵她，她回一句；🤫「/偷偷 開心藥丸」：只改身體，她不回話、不寫進任何紀錄
        bc = getattr(service, "body", None)
        bk, barg = None, None
        if plain:
            try:
                eb = bc.body() if bc is not None else None
                if eb is not None:
                    bk, barg = eb.parse(user_text)
                elif re.match(r"^[/!！](?:偷偷|偷餵|偷藥|偷加)", user_text):
                    bk = "secret"           # 身體沒開也絕對不能把這句送給她
            except Exception as e:
                print(f"⚠️ /api/chat 身體指令失敗：{str(e)[:120]}")
        if bk in ("drug", "secret"):
            if bc is None or bc.body() is None:
                return web.json_response({"reply": "（身體系統還沒醒來，或 ENDOCRINE=0）", "secret": True, "actions": [],
                                          "audio_base64": None, "audio_mime": None})
            ok, msg, feed = bc.body_op({"op": bk, "name": barg})
            if bk == "secret" or not ok:
                return web.json_response({"reply": msg, "secret": True, "actions": [],
                                          "audio_base64": None, "audio_mime": None})
            user_text = feed or f"（我拿了{barg}給妳，妳吃下去了）"   # 正常餵：讓她知道，照一般聊天回、會記住

        # 📅「提醒我明天下午3點交報告」：直接記進行事曆，她回一句（跟 Discord、手機 📅 面板同一份）
        rem = getattr(service, "reminders", None)
        if plain and rem is not None:
            try:
                item, reply = rem.parse_chat(user_text)
            except Exception as e:
                print(f"⚠️ /api/chat 提醒解析失敗：{str(e)[:120]}")
                item, reply = None, None
            if item:
                memory.add_message(C.TARGET_CHANNEL_ID, "user", user_text, user_id=C.OWNER_ID or None)
                memory.add_message(C.TARGET_CHANNEL_ID, "assistant", reply)
                audio_b64 = None
                if want_tts:
                    try:
                        audio_b64 = await _synthesize_mp3_b64(reply, request)
                    except Exception:
                        audio_b64 = None
                return web.json_response({"reply": reply, "actions": [], "reminder": item,
                                          "audio_base64": audio_b64, "audio_mime": "audio/mpeg" if audio_b64 else None})

        # 「找…影片」「/影片 關鍵字」：撈 YouTube 影片（跟 Discord 同一套）
        try:
            import image_gen as img_mod
            kind, arg = img_mod.parse_command(user_text) if plain else (None, None)
        except Exception:
            kind, arg = None, None

        # 「傳一張貼圖」：直接從貼圖庫挑一張（倉庫 memes/ ＋ 手機加的 ＋ 她做的梗圖）
        if kind == "meme_send":
            st = web_media.random_sticker(memory, arg)
            if st:
                sticker_gate.sent()
                reply = "喏，給你。"
                memory.add_message(C.TARGET_CHANNEL_ID, "user", user_text, user_id=C.OWNER_ID or None)
                memory.add_message(C.TARGET_CHANNEL_ID, "assistant", f"{reply}\n[你剛傳了一張貼圖：{st['caption']}]")
                return web.json_response({"reply": reply, "actions": [], "sticker": st,
                                          "audio_base64": None, "audio_mime": None})
        if kind == "video" and arg:
            try:
                items = await asyncio.to_thread(img_mod._search_videos, arg, 5)
            except Exception as e:
                print(f"⚠️ /api/chat 影片搜尋失敗：{str(e)[:120]}")
                items = []
            reply = ("撈到了，點一下就能看。" if items else f"撈不到「{arg}」，換個說法？")
            memory.add_message(C.TARGET_CHANNEL_ID, "user", user_text, user_id=C.OWNER_ID or None)
            memory.add_message(C.TARGET_CHANNEL_ID, "assistant", f"{reply}\n[你在網頁版幫他撈了「{arg[:40]}」的影片]")
            return web.json_response({
                "reply": reply, "actions": [], "videos": [{"title": t, "url": u} for t, u in items],
                "audio_base64": None, "audio_mime": None, "provider": "youtube", "model": "search",
            })

        # 「畫…」「做一張梗圖…」：雲端畫圖（image_gen.py，需要 CF_ACCOUNT_ID／CF_API_TOKEN）
        drawn = None
        try:
            import image_gen as img_mod
            drawn = await img_mod.handle_web(user_text, memory, service) if plain else None
        except Exception as e:
            print(f"⚠️ /api/chat 畫圖失敗：{str(e)[:120]}")
        if drawn is not None:
            memory.add_message(C.TARGET_CHANNEL_ID, "user", user_text, user_id=C.OWNER_ID or None)
            memory.add_message(C.TARGET_CHANNEL_ID, "assistant", drawn["reply"] + "\n[你在網頁版畫了一張圖：%s]" % user_text[:60])
            audio_b64 = None
            if want_tts:
                try:
                    audio_b64 = await _synthesize_mp3_b64(drawn["reply"], request)
                except Exception:
                    audio_b64 = None
            return web.json_response({
                "reply": drawn["reply"], "actions": [], "image": drawn["image"],
                "audio_base64": audio_b64, "audio_mime": "audio/mpeg" if audio_b64 else None,
                "provider": "modelscope", "model": "qwen-image",
            })

        pid = service.enqueue(C.TARGET_CHANNEL_ID, C.OWNER_ID or None, None, user_text)
        if pid is None:
            return web.json_response({"error": "佇列寫入失敗"}, status=500)

        # 她也可以回貼圖，但像真人一樣偶爾才傳（跟 Discord 共用冷卻；STICKER_FREQ 調頻率）
        section = sticker_gate.wrap(web_media.meme_section(memory, user_text)) if sticker_gate.tick() else ""

        ans = await service.answer(pid, image=image, meme_section=section, stage_mode=True)
        if ans is None:
            return web.json_response({"error": "我腦袋打結了，等一下再試啦。"}, status=503)

        service.commit(ans)
        reply_sticker = web_media.pick_for_reply(memory, ans.meme_key) if section and ans.meme_key else None
        if reply_sticker:
            sticker_gate.sent()
            memory.add_message(C.TARGET_CHANNEL_ID, "assistant", f"[你剛傳了一張貼圖：{reply_sticker['caption']}]")

        audio_b64 = None
        if want_tts and ans.text:
            try:
                audio_b64 = await _synthesize_mp3_b64(ans.text, request)
            except Exception as e:
                print(f"⚠️ /api/chat TTS 生成失敗：{str(e)[:120]}")

        return web.json_response({
            "reply": ans.text,
            "actions": ans.actions,
            "sticker": reply_sticker,
            "audio_base64": audio_b64,
            "audio_mime": "audio/mpeg" if audio_b64 else None,
            "provider": ans.provider,
            "model": ans.model,
        })

    async def handle_tts(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)
        text = (body.get("text") or "").strip()
        if not text:
            return web.json_response({"audio_base64": None})
        try:
            audio_b64 = await _synthesize_mp3_b64(text, request)
            return web.json_response({
                "audio_base64": audio_b64,
                "audio_mime": "audio/mpeg" if audio_b64 else None,
            })
        except Exception as e:
            print(f"⚠️ /api/tts 生成失敗：{str(e)[:120]}")
            return web.json_response({"error": f"語音生成失敗：{str(e)[:120]}"}, status=502)

    # ---------- ⭐ 記憶星圖（跟桌面、Discord 共用同一份，資料在 fish_cloud） ----------
    def _fish():
        f = getattr(service, "fish", None)
        return f.get() if f is not None and ready() else None

    async def handle_memory_get(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        f = _fish()
        if f is None:
            return web.json_response({"error": "記憶還在醒來，等 10～30 秒再開"}, status=503)
        return web.json_response(f.star_map())

    async def handle_memory_post(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        f = _fish()
        if f is None:
            return web.json_response({"error": "記憶還在醒來，等 10～30 秒再試"}, status=503)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        op = str(data.get("op") or "")
        ident = str(data.get("id") or "")
        if op == "add":
            r = f.remember(str(data.get("text") or "")[:200], importance=data.get("importance", 0.5),
                           source=f"{_PU}在手機星圖上加的", manual=True)
            if r.get("ok"):
                try:
                    f.mark_synced([r["id"]])
                except Exception:
                    pass
            return web.json_response(r if r.get("ok") else {"error": r.get("message", "沒記成")})
        if op == "forget":
            return web.json_response({"ok": bool(f.forget(ident))})
        if op == "restore":
            return web.json_response({"ok": bool(f.restore(ident))})
        if op == "importance":
            return web.json_response({"ok": bool(f.set_importance(ident, data.get("value", 0.5)))})
        return web.json_response({"error": "bad op"}, status=400)

    async def handle_memory_page(request):
        page = os.path.join(WEBAPP_DIR, "memory_map.html")
        if not os.path.isfile(page):
            return web.Response(text="找不到 webapp/memory_map.html", status=404)
        html = personalized_file(page).replace("__TOKEN__", "")   # 手機版靠「記住這台裝置」的 cookie 驗證
        return web.Response(text=html, content_type="text/html", charset="utf-8",
                            headers={"Cache-Control": "no-cache"})

    # ---------- 💗 心情、🧪 身體（body_cloud.py，三邊共用） ----------
    def _body():
        return getattr(service, "body", None)

    async def handle_mood(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        bc = _body()
        snap = bc.mood_snapshot() if bc is not None and ready() else None
        if snap is None:
            return web.json_response({"error": "心情還沒醒來（或 MOOD=0）"}, status=503)
        return web.json_response(snap)

    async def handle_body_get(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        bc = _body()
        snap = bc.body_snapshot() if bc is not None and ready() else None
        if snap is None:
            return web.json_response({"error": "身體系統還沒醒來（或 ENDOCRINE=0）"}, status=503)
        return web.json_response(snap)

    async def handle_body_post(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        bc = _body()
        if bc is None or not ready():
            return web.json_response({"error": "還沒醒來"}, status=503)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        ok, msg, feed = bc.body_op(data)
        return web.json_response({"ok": ok, "message": msg, "feed": feed})

    # ---------- 👆 摸她：用人設講一句具體的話，並記進聊天紀錄 ----------
    TOUCH_PART = {
        "头": "頭", "额头": "額頭", "左脸": "臉頰", "右脸": "臉頰", "胸": "胸口", "腰": "腰",
        "裙摆": "裙擺", "腿": "腿", "脚": "腳", "左手": "左手", "右手": "右手", "尾巴": "尾巴",
        "胯": "大腿根附近（很敏感、不該亂碰的地方）", "长裙": "長裙",
    }
    touch_last = {"t": 0.0}

    async def handle_touch(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "還在醒來"}, status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)
        part = TOUCH_PART.get(str(body.get("part") or ""), "")
        if not part:
            return web.json_response({"error": "unknown part"}, status=400)
        pet = body.get("kind") == "pet"
        said = f"（在手機上{'摸了摸' if pet else '碰了一下'}妳的{part.split('（')[0]}）"
        # 連續摸：手機已經用內建台詞秒回了，這裡只把這一下記進共享紀錄（不叫 AI、不花額度）
        now = time.time()
        quick = bool(body.get("quick")) or now - touch_last["t"] < 6
        if quick:
            line = str(body.get("line") or body.get("hint") or "").strip()[:60]
            memory.add_message(C.TARGET_CHANNEL_ID, "user", said, user_id=C.OWNER_ID or None)
            if line:
                memory.add_message(C.TARGET_CHANNEL_ID, "assistant", line)
            return web.json_response({"line": line or None, "said": said, "quick": True})
        touch_last["t"] = now
        hint = str(body.get("hint") or "")[:40]
        prompt = (
            f"（這不是{C.OWNER_NAME}打的字）{C.OWNER_NAME}剛剛在手機畫面上{'來回摸了摸' if pet else '輕輕點了一下'}妳的{part}。"
            f"用妳自己的個性回一句話：要具體、跟被碰的地方和當下的感覺有關"
            f"（例如手會說到他的手溫、手指；頭會說到頭髮、被摸頭的心情），可以接著你們最近聊的事，"
            f"不要空泛的『好癢』『別碰』就結束。25 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
            + (f"參考妳平常被碰這裡時會說的：「{hint}」，但換成新的說法。" if hint else "")
        )
        line = None
        try:
            line = await asyncio.wait_for(service.quick(prompt, max_tokens=60), 6)   # 太慢就不等了
        except Exception as e:
            print(f"⚠️ /api/touch 生成失敗或太慢：{str(e)[:120]}")
        line = (line or "").strip().strip("「」\"").split("\n")[0][:60]
        if not line:
            return web.json_response({"line": None, "said": said})   # 手機會改用內建台詞並另外記錄
        # 記進共享聊天紀錄（Discord／桌面都看得到），讓她之後知道你碰過她哪裡
        memory.add_message(C.TARGET_CHANNEL_ID, "user", said,
                           user_id=C.OWNER_ID or None)
        memory.add_message(C.TARGET_CHANNEL_ID, "assistant", line)
        audio_b64 = None
        if body.get("want_tts", True):
            try:
                audio_b64 = await _synthesize_mp3_b64(line, request)
            except Exception:
                audio_b64 = None
        return web.json_response({"line": line, "said": said, "audio_base64": audio_b64,
                                  "audio_mime": "audio/mpeg" if audio_b64 else None})

    # ---------- 🍚 餵她：跟摸她一樣，她用自己的個性回一句，並記進共享聊天紀錄 ----------
    async def handle_feed(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "還在醒來"}, status=503)
        if getattr(service, "nudge", None) is not None:
            service.nudge.on_user()   # 餵她也算有理她
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)
        bc = getattr(service, "body", None)
        if bc is None or bc.body() is None:
            return web.json_response({"error": "身體系統還沒醒來（或 ENDOCRINE=0）"}, status=503)
        name = str(body.get("name") or "").strip()[:20]
        ok, msg, feed = bc.body_op({"op": "drug", "name": name})
        if not ok:
            return web.json_response({"error": msg}, status=400)
        what = (feed.strip("（）") if feed else f"我拿了{name}給妳").replace("我拿了", "拿了", 1)
        prompt = (
            f"（這不是{C.OWNER_NAME}打的字）{C.OWNER_NAME}剛剛在手機上{what}。"
            f"用妳自己的個性回一句話：要具體、跟這個東西的味道、口感、份量或當下的感覺有關，可以接著你們最近聊的事。"
            f"30 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
        )
        # 這東西自己的那句＋表情（endocrine_data.json 的 say，例如「【情绪|撒娇】熱可可……暖暖的。」）
        own_say, own_acts = "", []
        try:
            eb = bc.body()
            did = eb.drug_of(name) if eb is not None else None
            d = next((x for x in (eb.drugs if eb is not None else []) if x["id"] == did), None)
            if d and d.get("say"):
                own_acts = ["【%s】" % a for a in re.findall(r"【([^】]+)】", d["say"])][:2]
                own_say = re.sub(r"【[^】]*】", "", d["say"]).strip()
        except Exception:
            pass
        line = None
        try:
            # AI 太慢（服務商一家家重試）就不等了，用這東西自己的那句，不會「餵了沒反應」
            line = await asyncio.wait_for(service.quick(prompt, max_tokens=90), 12)
        except Exception as e:
            print(f"⚠️ /api/feed 生成失敗或太慢：{str(e)[:120]}")
        line = (line or "").strip().strip("「」\"").split("\n")[0][:70] or own_say or "嗯……吃了，還不錯。"
        # 記進共享聊天紀錄（Discord／桌面也看得到），她之後會記得你餵過她什麼
        said = feed or f"（我拿了{name}給妳，妳吃下去了）"
        memory.add_message(C.TARGET_CHANNEL_ID, "user", said, user_id=C.OWNER_ID or None)
        memory.add_message(C.TARGET_CHANNEL_ID, "assistant", line)
        audio_b64 = None
        if body.get("want_tts", True):
            try:
                audio_b64 = await _synthesize_mp3_b64(line, request)
            except Exception:
                audio_b64 = None
        return web.json_response({"line": line, "said": said, "actions": own_acts, "audio_base64": audio_b64,
                                  "audio_mime": "audio/mpeg" if audio_b64 else None})

    web_media.setup(app, service, memory, authorized, ready, get_channel)
    voices_mod.setup(app, service, authorized, tts_settings)      # 🎙️ /api/voices：聲線清單、試聽
    app.router.add_post("/api/touch", handle_touch)
    app.router.add_post("/api/feed", handle_feed)
    app.router.add_get("/api/mood", handle_mood)
    app.router.add_get("/api/body", handle_body_get)
    app.router.add_post("/api/body", handle_body_post)
    app.router.add_get("/api/memory", handle_memory_get)
    app.router.add_post("/api/memory", handle_memory_post)
    app.router.add_get("/memory-map", handle_memory_page)

    app.router.add_get("/health", handle_health)
    app.router.add_get("/", handle_index)
    app.router.add_get("/manifest.webmanifest", handle_manifest)
    app.router.add_get("/api/status", handle_status)
    app.router.add_post("/api/logout", handle_logout)
    app.router.add_post("/api/desk/pass", handle_desk_pass)    # 🖥️ 桌面版開「全部功能」
    app.router.add_get("/desk", handle_desk)
    app.router.add_post("/api/event", handle_event)
    app.router.add_get("/api/history", handle_history)
    app.router.add_post("/api/stt", handle_stt)
    app.router.add_post("/api/chat", handle_chat)
    app.router.add_post("/api/tts", handle_tts)

    for folder in ("stage", "vendor8"):
        p = os.path.join(WEBAPP_DIR, folder)
        if os.path.isdir(p):
            app.router.add_static(f"/{folder}/", p, show_index=False)

    # 🔒 Live2D 模型（models/）和 Cubism Core（vendor/）不能讓任何人隨便下載：
    #    模型作者通常禁止再散布，Cubism Core 是 Live2D 專有授權。所以這兩個資料夾要先輸入密碼（WEB_ACCESS_TOKEN）。
    if not access_token:
        print("⚠️ 沒設定 WEB_ACCESS_TOKEN：任何知道網址的人都能打開網頁、下載你的模型檔。請一定要設定！")

    def make_protected(folder):
        root = os.path.realpath(os.path.join(WEBAPP_DIR, folder))

        async def handler(request):
            if not authorized(request):
                return web.Response(text="unauthorized", status=401)
            path = os.path.realpath(os.path.join(root, request.match_info["path"]))
            if not path.startswith(root + os.sep) or not os.path.isfile(path):
                return web.Response(text="not found", status=404)
            return web.FileResponse(path, headers={"Cache-Control": "private, max-age=604800"})
        return handler

    for folder in ("models", "vendor"):
        app.router.add_get(f"/{folder}/{{path:.+}}", make_protected(folder))

    app.on_response_prepare.append(_cache_policy)
    if desk_key_bridge not in app.middlewares:
        app.middlewares.append(desk_key_bridge)

    # webapp/ 根目錄的檔案（style.css、app.js、sw.js、圖示…）。
    # 之前沒有這條路由，index.html 讀不到 /style.css 和 /app.js，頁面就變成沒樣式、卡在「載入模型中…」。
    async def handle_root_file(request):
        name = request.match_info["name"]
        path = os.path.join(WEBAPP_DIR, name)
        if not os.path.isfile(path):
            print(f"⚠️ 網頁版缺檔案：webapp/{name}（請確認有推到 GitHub）")
            return web.Response(text=f"找不到 webapp/{name}", status=404)
        ext = os.path.splitext(name)[1].lower()
        if ext in _TEXT_TYPES:
            return web.Response(text=personalized_file(path), content_type=_TEXT_TYPES[ext], charset="utf-8",
                                headers={"Cache-Control": "no-cache"})
        return web.FileResponse(path, headers={"Cache-Control": "no-cache"})

    app.router.add_get(
        r"/{name:[A-Za-z0-9_\-]+\.(?:css|js|mjs|json|png|jpg|jpeg|svg|ico|webp|txt)}",
        handle_root_file,
    )

    # stage/mouth/visemes.js 會 import '../../../node_modules/pinyin-pro/dist/esm/index.mjs'（Demo.exe 的寫法），
    # 網頁上就變成 /node_modules/pinyin-pro/...。這個檔案 404 會讓整個 app.js 載不起來，卡在「載入模型中…」。
    # 依序找：webapp/node_modules/ 原檔 → webapp/vendor8/pinyin-pro.mjs 單檔 → 都沒有就給一個空殼（模型照樣會動，只是中文嘴型比較粗略）。
    PINYIN_SHIM = (
        "// pinyin-pro 空殼：請把 pinyin-pro.mjs 放到 webapp/vendor8/ 讓中文嘴型更準\n"
        "export function pinyin() { return [] }\n"
        "export default { pinyin }\n"
    )
    node_modules_dir = os.path.realpath(os.path.join(WEBAPP_DIR, "node_modules"))

    async def handle_node_modules(request):
        rel = request.match_info["path"]
        path = os.path.realpath(os.path.join(node_modules_dir, rel))
        if path.startswith(node_modules_dir + os.sep) and os.path.isfile(path):
            return web.FileResponse(path, headers={"Cache-Control": "no-cache"})
        if rel == "pinyin-pro/dist/esm/index.mjs":
            single = os.path.join(WEBAPP_DIR, "vendor8", "pinyin-pro.mjs")
            if os.path.isfile(single):
                return web.FileResponse(single, headers={
                    "Cache-Control": "no-cache", "Content-Type": "application/javascript"})
            print("⚠️ 網頁版缺 webapp/vendor8/pinyin-pro.mjs，先用空殼代替（中文嘴型較粗略）")
            return web.Response(text=PINYIN_SHIM, content_type="application/javascript",
                                headers={"Cache-Control": "no-cache"})
        return web.Response(text=f"找不到 node_modules/{rel}", status=404)

    app.router.add_get("/node_modules/{path:.+}", handle_node_modules)

    # 啟動時在 Render Logs 印出網頁版檔案狀態，方便除錯
    try:
        listing = sorted(os.listdir(WEBAPP_DIR))
    except OSError:
        listing = []
    print(f"網頁版檔案（webapp/）：{', '.join(listing) or '（資料夾不存在）'}")
    for must in ("index.html", "style.css", "app.js"):
        if must not in listing:
            print(f"⚠️ 網頁版缺少 webapp/{must}，頁面會載入失敗")
