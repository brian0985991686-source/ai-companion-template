"""手機網頁版：📷 傳照片給她看、😀 貼圖（看、傳、她回貼圖、從手機加新貼圖）。

貼圖有兩種來源，Discord 和手機共用：
  * 倉庫裡的 memes/ 資料夾＋memes_config.json（電腦跑「整理貼圖.bat」做出來的，上傳到 GitHub）
  * 從手機 😀 ➕ 加的：圖會傳到 Discord 頻道存著（STICKER_CHANNEL_ID，沒設就用聊天頻道），
    位置記在資料庫（跟著備份走），所以 Render 重開也不會不見；Discord 那邊她也能拿來用。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import base64
import io
import json
import os
import re

from aiohttp import web

import config as C

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMES_DIR = os.path.join(BASE_DIR, "memes")
MEMES_CFG = os.path.join(BASE_DIR, "memes_config.json")
MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
RX_DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|jpg|webp|gif|heic|heif));base64,(.+)$", re.S)


# ---------------- 圖片小工具 ----------------
def decode_data_url(s, max_bytes=8 * 2 ** 20):
    """data:image/...;base64,... → (bytes, mime)；不對回 None。"""
    m = RX_DATA_URL.match(str(s or "").strip())
    if not m:
        return None
    try:
        data = base64.b64decode(m.group(2), validate=False)
    except Exception:
        return None
    if not data or len(data) > max_bytes:
        return None
    mime = m.group(1).replace("image/jpg", "image/jpeg")
    return data, mime


def shrink(data, mime, side=1024, keep_alpha=False):
    """縮到最長邊 side。貼圖保留透明（PNG），照片轉 JPEG。失敗就原樣回傳。"""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        if getattr(im, "is_animated", False):
            return data, mime                       # 動圖不動它
        im.thumbnail((side, side))
        out = io.BytesIO()
        if keep_alpha:
            im = im.convert("RGBA")
            im.save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png"
        im = im.convert("RGB")
        im.save(out, "JPEG", quality=85)
        return out.getvalue(), "image/jpeg"
    except Exception:
        return data, mime


# ---------------- 貼圖庫 ----------------
def repo_stickers():
    """倉庫 memes_config.json 裡的貼圖（有檔案的才算）。"""
    try:
        with open(MEMES_CFG, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return []
    items = raw.get("memes", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        fn = os.path.basename(str(it.get("filename") or it.get("file") or ""))
        if fn and os.path.isfile(os.path.join(MEMES_DIR, fn)):
            out.append({"id": str(it.get("id") or fn), "file": fn,
                        "caption": str(it.get("description") or it.get("caption") or it.get("id") or ""),
                        "tags": it.get("tags") or []})
    return out


def _img():
    import image_gen as img_mod
    return img_mod


def all_stickers(memory):
    out = [{"id": s["id"], "kind": "r", "url": "/sticker/r/" + s["file"], "caption": s["caption"]}
           for s in repo_stickers()]
    for m in _img().memes_all(memory):
        out.append({"id": m["id"], "kind": "g", "url": "/sticker/g/" + m["id"], "caption": m.get("caption", ""),
                    "mine": m.get("src") == "phone"})
    return out


def find_sticker(memory, sid):
    sid = str(sid or "")
    for s in all_stickers(memory):
        if s["id"] == sid:
            return s
    return None


def _bigrams(t):
    t = re.sub(r"\s+", "", str(t or ""))
    return {t[i:i + 2] for i in range(len(t) - 1)} | set(t)


def repo_prompt_section(text="", limit=40):
    """倉庫貼圖的清單（每張都有「是什麼、什麼時候用」＋情緒標籤），跟這句話有關的排前面。"""
    import random
    items = repo_stickers()
    if not items:
        return ""
    q = _bigrams(text)

    def score(s):
        hay = _bigrams(" ".join(s["tags"]) + s["caption"])
        return len(q & hay) + random.random() * 2            # 加一點隨機，免得每次都同一批
    if len(items) > limit:
        items = sorted(items, key=score, reverse=True)[:limit]
    else:
        random.shuffle(items)
    return "\n".join("- %s：%s（%s）" % (s["id"], s["caption"][:70], "、".join(str(t) for t in s["tags"][:6]))
                     for s in items)


def pick_repo(key):
    """[MEME:代號] → 倉庫貼圖（代號、檔名，或對不到時用標籤／說明比對）。"""
    key = str(key or "").strip().strip("：:").strip()
    if not key:
        return None
    items = repo_stickers()
    low = key.lower()
    for s in items:
        if s["id"].lower() == low or s["file"].lower() == low or os.path.splitext(s["file"])[0].lower() == low:
            return s
    q = _bigrams(key)
    best, top = None, 0
    for s in items:
        sc = len(q & _bigrams(" ".join(s["tags"]) + s["caption"]))
        if sc > top:
            best, top = s, sc
    return best if top >= 3 else None


def repo_by_tags(tags):
    """照情緒標籤挑一張（已讀不回碎念時用）。回網頁格式 dict 或 None。"""
    import random
    want = set(tags or [])
    hits = [s for s in repo_stickers() if want & set(s["tags"])]
    if not hits:
        return None
    s = random.choice(hits)
    return {"id": s["id"], "kind": "r", "url": "/sticker/r/" + s["file"], "caption": s["caption"], "file": s["file"]}


def pick_for_reply(memory, key):
    """她回覆裡的貼圖代號 → 貼圖 dict；對不到回 None。"""
    key = str(key or "").strip()
    if not key:
        return None
    r = pick_repo(key)
    if r:
        s = find_sticker(memory, r["id"])
        if s:
            return s
    try:
        import memes as memes_mod
        m = memes_mod.pick(key)
        if m:
            s = find_sticker(memory, m.get("id"))
            if s:
                return s
    except Exception:
        pass
    g = _img().meme_pick(memory, key, random_ok=False)
    return find_sticker(memory, g["id"]) if g else None


def random_sticker(memory, query=""):
    import random
    items = all_stickers(memory)
    if not items:
        return None
    q = (query or "").strip()
    if q:
        def score(s):
            return sum(1 for ch in set(q) if not ch.isspace() and ch in s["caption"])
        best = max(items, key=score)
        if score(best) >= min(2, len(set(q))):
            return best
    return random.choice(items)


def meme_section(memory, text=""):
    """給系統提示的貼圖清單（Discord 和手機同一份）：倉庫貼圖＋手機加的＋她自己做的。"""
    parts = []
    rp = repo_prompt_section(text)
    if rp:
        parts.append(rp)
    gen = _img().memes_prompt(memory)
    if gen:
        parts.append(gen)
    return "\n".join(p for p in parts if p)


class _Cache:
    def __init__(self, n=60):
        self.n, self.d = n, {}

    def get(self, k):
        return self.d.get(k)

    def put(self, k, v):
        self.d[k] = v
        if len(self.d) > self.n:
            self.d.pop(next(iter(self.d)))


_cache = _Cache()


async def sticker_bytes(memory, s, get_channel=None):
    """拿到貼圖的 (bytes, mime)；拿不到回 None。"""
    if s["kind"] == "r":
        fn = os.path.basename(s["url"].rsplit("/", 1)[-1])
        p = os.path.join(MEMES_DIR, fn)
        try:
            with open(p, "rb") as f:
                return f.read(), MIMES.get(os.path.splitext(fn)[1].lower(), "image/png")
        except OSError:
            return None
    hit = _cache.get(s["id"])
    if hit:
        return hit
    if get_channel is None:
        return None
    m = next((x for x in _img().memes_all(memory) if x.get("id") == s["id"]), None)
    if not m:
        return None
    try:
        ch = await get_channel(int(m["channel_id"]))
        msg = await ch.fetch_message(int(m["message_id"]))
        att = msg.attachments[0]
        data = await att.read()
        mime = att.content_type or MIMES.get(os.path.splitext(att.filename or "")[1].lower(), "image/png")
    except Exception as e:
        print(f"⚠️ 貼圖 {s['id']} 讀取失敗：{str(e)[:120]}")
        return None
    _cache.put(s["id"], (data, mime))
    return data, mime


async def describe_sticker(service, data, mime):
    """請 AI 看貼圖，回 (說明, 關鍵字)；失敗回 (None, [])。"""
    try:
        from ai_router import ChatRequest
        prompt = ("這是一張聊天用的貼圖／表情包。只回一個 JSON："
                  "{\"description\": 一句繁體中文（20 字內），說明圖上的表情或內容、適合什麼情境傳, "
                  "\"tags\": 3～5 個繁體中文關鍵字陣列}")
        res = await service.router.generate(ChatRequest(
            "你是幫貼圖寫說明的小幫手。", [{"role": "user", "content": prompt}],
            image=(data, mime), max_tokens=200, temperature=0.3))
        m = re.search(r"\{.*\}", res.text or "", re.S)
        d = json.loads(m.group(0)) if m else {}
        desc = str(d.get("description") or "").strip()[:40]
        tags = [str(t)[:10] for t in (d.get("tags") or []) if t][:5] if isinstance(d.get("tags"), list) else []
        return (desc or None), tags
    except Exception as e:
        print(f"⚠️ 貼圖說明失敗：{str(e)[:120]}")
        return None, []


# ---------------- 路由 ----------------
def setup(app, service, memory, authorized, ready, get_channel=None):
    async def handle_list(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready():
            return web.json_response({"error": "還在醒來"}, status=503)
        return web.json_response({"stickers": all_stickers(memory), "can_upload": get_channel is not None})

    async def handle_repo_file(request):
        if not authorized(request):
            return web.Response(status=401)
        fn = os.path.basename(request.match_info["name"])
        p = os.path.join(MEMES_DIR, fn)
        if not os.path.isfile(p):
            return web.Response(status=404)
        return web.FileResponse(p, headers={"Cache-Control": "private, max-age=86400"})

    async def handle_gen_file(request):
        if not authorized(request):
            return web.Response(status=401)
        s = find_sticker(memory, request.match_info["sid"])
        got = await sticker_bytes(memory, s, get_channel) if s else None
        if not got:
            return web.Response(status=404)
        return web.Response(body=got[0], content_type=got[1], headers={"Cache-Control": "private, max-age=86400"})

    async def handle_upload(request):
        """手機 😀 ➕：加一張新貼圖。圖傳到 Discord 存，位置記資料庫。"""
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ready() or get_channel is None:
            return web.json_response({"error": "還在醒來，等一下再試"}, status=503)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid json"}, status=400)
        got = decode_data_url(body.get("image"))
        if not got:
            return web.json_response({"error": "圖片讀不到（png／jpg／gif／webp，8MB 以內）"}, status=400)
        data, mime = shrink(got[0], got[1], side=512, keep_alpha=True)
        name = str(body.get("name") or "").strip()[:30]
        desc, tags = await describe_sticker(service, data, mime)
        caption = name or desc or f"{_PU}給的貼圖"
        if name and desc:
            tags = [name] + tags
        ch_id = int(os.getenv("STICKER_CHANNEL_ID", "0") or 0) or C.TARGET_CHANNEL_ID
        try:
            import discord
            ch = await get_channel(ch_id)
            ext = {"image/png": "png", "image/gif": "gif", "image/webp": "webp"}.get(mime, "jpg")
            sent = await ch.send(f"📥 {_PU}從手機給了我一張新貼圖：{caption}",
                                 file=discord.File(io.BytesIO(data), filename=f"sticker.{ext}"))
        except Exception as e:
            print(f"⚠️ 貼圖存到 Discord 失敗：{str(e)[:150]}")
            return web.json_response({"error": "存不起來（Discord 頻道傳不了檔案）"}, status=502)
        it = _img().meme_add(memory, caption, tags, ch_id, sent.id, src="phone")
        _cache.put(it["id"], (data, mime))
        memory.add_message(C.TARGET_CHANNEL_ID, "assistant", f"[{C.OWNER_NAME}從手機給了你一張新貼圖 {it['id']}：{caption}]")
        return web.json_response({"ok": True, "sticker": find_sticker(memory, it["id"])})

    async def handle_delete(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        sid = request.match_info["sid"]
        m = next((x for x in _img().memes_all(memory) if x.get("id") == sid), None)
        if not m or m.get("src") != "phone":
            return web.json_response({"error": "只能刪手機加的貼圖"}, status=400)
        _img().meme_drop(memory, sid)
        return web.json_response({"ok": True})

    app.router.add_get("/api/stickers", handle_list)
    app.router.add_post("/api/stickers", handle_upload)
    app.router.add_delete("/api/stickers/{sid}", handle_delete)
    app.router.add_get("/sticker/r/{name}", handle_repo_file)
    app.router.add_get("/sticker/g/{sid}", handle_gen_file)
