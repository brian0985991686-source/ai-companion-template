"""
雲端畫圖（Render 用），電腦不用開：
  * Cloudflare Workers AI（FLUX，免費每天 10,000 neurons ≈ 150 張，只要 Email 註冊）← 優先
  * 魔搭 ModelScope 千問 Qwen-Image（要綁阿里雲／中國手機，有的話才用）

  環境變數（Render → Environment）：
    CF_ACCOUNT_ID、CF_API_TOKEN   Cloudflare 帳號 ID 和有 Workers AI 權限的 API Token
    CF_IMAGE_MODEL                預設 @cf/black-forest-labs/flux-1-schnell
    MODELSCOPE_TOKEN              魔搭 Access Token（可不填）
    IMAGE_DAILY_LIMIT             一天最多畫幾張（預設 40，免得把額度用光）
  兩個都沒設就整個關閉，不影響其他功能。
  FLUX 不會寫中文字，所以梗圖的標語是用 Pillow 壓上去的（第一次會下載思源黑體到暫存資料夾）。

  她自己做的梗圖：圖傳在 Discord 頻道裡，編號／標語／訊息位置記在資料庫的 kv 表（跟著備份走），
  要再傳時重新抓那則訊息的附件，所以 Render 重開也不會不見。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import json
import os
import random
import re
import time

import aiohttp

BASE = "https://api-inference.modelscope.cn/v1/"
KV_MEMES = "gen_memes"
KV_COUNT = "image_count"

SELF_ZH = ""   # 中文外觀補充（留空＝只用 persona/look.txt 的英文描述）
SAFE_ZH = "全年齡、健康向，不要裸露、不要色情、不要血腥。"


class ImageError(Exception):
    pass


def token():
    return os.getenv("MODELSCOPE_TOKEN", "").strip()


def cf_ready():
    return bool(os.getenv("CF_ACCOUNT_ID", "").strip() and os.getenv("CF_API_TOKEN", "").strip())


def backend():
    if cf_ready():
        return "cloudflare"
    if token():
        return "modelscope"
    return None


def enabled():
    return backend() is not None


# ---------------- 看懂指令 ----------------
_LEAD = rf"^(?:{_PN}|小{_PN})?[，,、 ]*(?:那|欸|誒)?[，,、 ]*(?:妳|你)?(?:可以|能不能|能)?(?:幫我|給我|替我|請|再|來|去)?"
RX_MAKE_MEME = re.compile(_LEAD + r"(?:做|生成|產生|生|畫|弄|製作)(?:一|幾)?[張個幅]?(?:新的)?(?:的)?(?:梗圖|貼圖|表情包)[：:，, ]*(.*)$")
RX_SEND_MEME = re.compile(_LEAD + r"(?:傳|發|丟|來|給|貼)(?:一|幾)?[張個]?(?:妳的|你的)?(?:梗圖|貼圖|表情包)[：:，, ]*(.*)$")
RX_DRAW = re.compile(_LEAD + r"(?:畫|繪|生成|產生|生)(?:一|幾)?[張幅個隻]?(?:圖片|照片|插畫|圖)?[：:，, ]*(.+)$")
RX_VIDEO = re.compile(_LEAD + r"(?:撈|找|搜|搜尋|查)(?:一下|一些|幾支|點)?[：:，, ]*(.*?)(?:的|相關的?)?(?:影片|視頻|video)[：:，, ]*(.*)$", re.I)
SELF_RE = re.compile(rf"妳自己|你自己|自拍|{_PN}|本人|^(?:妳|你)(?!喜歡|想要|覺得|說|知道|看過)")

def load_look():
    """角色外觀：讀 persona/look.txt（# 開頭是說明），沒有就用內建的。"""
    import persona as _persona
    return _persona.look_text() or WEI_LOOK


def with_look(prompt):
    """自畫像：外觀一定放最前面，不靠 LLM 記得。"""
    look = load_look()
    return prompt if prompt.startswith(look[:40]) else look + ". " + prompt



def parse_command(text):
    """回傳 (動作, 內容)：draw / meme_make / meme_send / video，或 (None, None)。"""
    t = (text or "").strip()
    low = t.lower()
    for cmd, kind in (("/畫", "draw"), ("/draw", "draw"), ("/做梗圖", "meme_make"), ("/梗圖", "meme_send"),
                      ("/影片", "video")):
        if low.startswith(cmd):
            return kind, t[len(cmd):].strip()
    t2 = re.sub(r"(?:好不好|好嗎|可以嗎|嗎|吧|啦|喔|哦|呢)?[。！!？?~～ ]*$", "", t)
    for rx, kind in ((RX_MAKE_MEME, "meme_make"), (RX_SEND_MEME, "meme_send")):
        m = rx.match(t2)
        if m:
            return kind, m.group(1).strip()
    m = RX_VIDEO.match(t2)
    if m:
        return "video", (m.group(1) + " " + m.group(2)).strip()
    m = RX_DRAW.match(t2)
    if m and len(m.group(1).strip()) >= 1 and not re.match(r"^(?:面|畫|圖|好|完|筆|家|出|錯|太|得|的|了|過)", m.group(1)):
        return "draw", m.group(1).strip()
    return None, None


def shape_of(desc):
    if re.search(r"直的|直式|手機桌布|立繪|全身|9:16|2:3|3:4", desc or ""):
        return "928x1664"
    if re.search(r"橫的|橫式|桌布|風景|16:9|3:2|4:3", desc or ""):
        return "1664x928"
    return "1328x1328"


def build_prompt(desc, caption=None):
    p = desc or "一隻可愛的藍色鯨魚"
    if SELF_RE.search(desc or ""):
        p = (SELF_ZH + "。" + p) if SELF_ZH else p
    if caption:
        p = ("網路梗圖風格，畫面簡潔有張力。主題：%s。圖片下方有一行白色粗體黑邊的大字，寫著「%s」，文字清楚正確。"
             % (p, caption))
    return p.rstrip("。") + "。" + SAFE_ZH


WEI_LOOK = "solo, one anime girl, anime illustration style"   # 備用：persona/look.txt 讀不到時


async def to_english(desc, service, meme=False):
    """FLUX 看不懂中文：請 LLM 翻成英文畫面描述。失敗就用簡單的英文模板。"""
    is_self = bool(SELF_RE.search(desc or ""))
    sys_p = ("You write prompts for an image model. Reply with ONE English paragraph only, under 80 words: "
             "subject, action, expression, background, lighting, art style (anime illustration). "
             "Family-friendly, no nudity, no gore. Do NOT ask for any text or letters in the image.")
    if is_self:
        sys_p += " The main character is Wei (her exact look is added separately); describe only pose, expression, scene and lighting."
    if meme:
        sys_p += " It is a funny meme picture with an exaggerated reaction, simple composition, empty space at the bottom."
    try:
        from ai_router import ChatRequest
        res = await service.router.generate(ChatRequest(sys_p, [{"role": "user", "content": desc or "a cute blue whale"}],
                                                        max_tokens=200, temperature=0.7))
        text = re.sub(r"\s+", " ", (res.text or "")).strip().strip('"')
        if text and re.search(r"[a-zA-Z]{3}", text):
            return with_look(text[:900]) if is_self else text[:900]
    except Exception as e:
        print(f"翻譯畫圖提示詞失敗：{str(e)[:120]}")
    base = "anime illustration, " + (desc or "a cute blue whale")
    return with_look(base) if is_self else base


FONT_URLS = [
    "https://cdn.jsdelivr.net/fontsource/fonts/noto-sans-tc@latest/chinese-traditional-900-normal.woff",
    "https://cdn.jsdelivr.net/fontsource/fonts/noto-sans-tc@latest/chinese-traditional-700-normal.woff",
]
_font_path = None


async def _font():
    """梗圖壓字用的中文字型：倉庫裡有 fonts/*.ttf|otf 就用，否則下載思源黑體到暫存資料夾。"""
    global _font_path
    if _font_path and os.path.exists(_font_path):
        return _font_path
    here = os.path.dirname(os.path.abspath(__file__))
    fdir = os.path.join(here, "fonts")
    if os.path.isdir(fdir):
        for n in sorted(os.listdir(fdir)):
            if n.lower().endswith((".ttf", ".otf", ".ttc", ".woff")):
                _font_path = os.path.join(fdir, n)
                return _font_path
    import tempfile
    dest = os.path.join(tempfile.gettempdir(), "wei-meme-font.woff")
    if not os.path.exists(dest):
        for u in FONT_URLS:
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as s:
                    async with s.get(u) as r:
                        if r.status == 200:
                            data = await r.read()
                            if len(data) > 100_000:
                                with open(dest, "wb") as f:
                                    f.write(data)
                                break
            except Exception as e:
                print(f"下載梗圖字型失敗：{str(e)[:100]}")
    if os.path.exists(dest):
        _font_path = dest
        return dest
    return None


async def add_caption(img_bytes, caption):
    """把標語壓在圖片下方（白字黑邊）。沒有 Pillow 或字型就原圖回傳、第二個值 False。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return img_bytes, False
    fp = await _font()
    if not fp:
        return img_bytes, False
    import io

    def work():
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        W, H = im.size
        size = max(18, W // 12)
        font = ImageFont.truetype(fp, size)
        d = ImageDraw.Draw(im)
        lines, cur = [], ""
        for ch in caption:
            if d.textlength(cur + ch, font=font) > W * 0.92 and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        lines = lines[:3]
        sw = max(2, size // 12)
        y = H - int(size * 1.25) * len(lines) - H // 30
        for ln in lines:
            tw = d.textlength(ln, font=font)
            d.text(((W - tw) / 2, y), ln, font=font, fill="white", stroke_width=sw, stroke_fill="black")
            y += int(size * 1.25)
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()
    try:
        return await asyncio.to_thread(work), True
    except Exception as e:
        print(f"梗圖壓字失敗：{str(e)[:120]}")
        return img_bytes, False


async def make_image(desc, service, caption=None):
    """依目前的後端組提示詞、畫圖、（梗圖）壓字。回傳 (bytes, 標語有沒有在圖上)。"""
    if backend() == "modelscope":
        return None, build_prompt(desc, caption)          # 千問自己會寫字
    return await to_english(desc, service, meme=bool(caption)), None


# ---------------- 每日上限（保護免費額度）----------------
def _today():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 8 * 3600))


def quota_ok(memory):
    limit = int(os.getenv("IMAGE_DAILY_LIMIT", "40") or 40)
    try:
        d = json.loads(memory.kv_get(KV_COUNT, "{}") or "{}")
    except Exception:
        d = {}
    return d.get("day") != _today() or int(d.get("n", 0)) < limit


def _count(memory):
    try:
        d = json.loads(memory.kv_get(KV_COUNT, "{}") or "{}")
    except Exception:
        d = {}
    n = int(d.get("n", 0)) + 1 if d.get("day") == _today() else 1
    memory.kv_set(KV_COUNT, json.dumps({"day": _today(), "n": n}))


# ---------------- 呼叫魔搭 ----------------
CF_API = "https://api.cloudflare.com/client/v4/"


async def draw(prompt, size="1328x1328", memory=None, timeout=300):
    """回傳 PNG/JPEG bytes。"""
    b = backend()
    if b is None:
        raise ImageError("還沒設定雲端畫圖（CF_ACCOUNT_ID／CF_API_TOKEN）")
    if memory is not None and not quota_ok(memory):
        raise ImageError("今天畫太多張了，明天再說")
    if b == "cloudflare":
        data = await _draw_cloudflare(prompt, size)
    else:
        data = await _draw_modelscope(prompt, size, timeout)
    if memory is not None:
        _count(memory)
    return data


async def _draw_cloudflare(prompt, size):
    import base64
    model = os.getenv("CF_IMAGE_MODEL", "").strip() or "@cf/black-forest-labs/flux-1-schnell"
    url = CF_API + "accounts/%s/ai/run/%s" % (os.getenv("CF_ACCOUNT_ID", "").strip(), model)
    body = {"prompt": prompt[:2000], "steps": 4}
    if "flux-1-schnell" not in model and size != "1328x1328":
        w, h = (768, 1024) if size.startswith("928") else (1024, 768)
        body.update(width=w, height=h)
    h = {"Authorization": "Bearer " + os.getenv("CF_API_TOKEN", "").strip()}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s:
        async with s.post(url, json=body, headers=h) as r:
            raw = await r.read()
            if r.status in (401, 403):
                raise ImageError("Cloudflare 拒絕了金鑰（%d），檢查 CF_ACCOUNT_ID／CF_API_TOKEN 的 Workers AI 權限" % r.status)
            if r.status == 429 or (r.status >= 400 and b"neuron" in raw.lower()):
                raise ImageError("Cloudflare 今天的免費額度用完了，台灣早上 8 點重置")
            if r.status >= 400:
                raise ImageError("Cloudflare 回 %d：%s" % (r.status, raw[:200].decode("utf-8", "replace")))
            if (r.headers.get("Content-Type") or "").startswith("image/"):
                return raw
    try:
        return base64.b64decode(json.loads(raw.decode("utf-8"))["result"]["image"])
    except Exception:
        raise ImageError("Cloudflare 回了看不懂的東西")


async def _draw_modelscope(prompt, size, timeout=300):
    model = os.getenv("MODELSCOPE_IMAGE_MODEL", "Qwen/Qwen-Image").strip() or "Qwen/Qwen-Image"
    h = {"Authorization": "Bearer " + token(), "Content-Type": "application/json"}
    to = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=to) as s:
        async with s.post(BASE + "images/generations", headers={**h, "X-ModelScope-Async-Mode": "true"},
                          json={"model": model, "prompt": prompt[:2000], "size": size}) as r:
            body = await r.text()
            if r.status in (401, 403):
                raise ImageError("魔搭拒絕了金鑰（%d），檢查 MODELSCOPE_TOKEN 或帳號是否綁了阿里雲" % r.status)
            if r.status == 429:
                raise ImageError("魔搭今天的免費額度用完了")
            if r.status >= 400:
                raise ImageError("魔搭回 %d：%s" % (r.status, body[:200]))
            tid = json.loads(body).get("task_id")
        if not tid:
            raise ImageError("魔搭沒回任務編號")
        t0 = time.time()
        while time.time() - t0 < timeout:
            await asyncio.sleep(4)
            try:
                async with s.get(BASE + "tasks/" + str(tid),
                                 headers={**h, "X-ModelScope-Task-Type": "image_generation"}) as r:
                    if r.status >= 400:
                        continue
                    st = await r.json(content_type=None)
            except Exception:
                continue
            status = str(st.get("task_status") or "").upper()
            if status in ("SUCCEED", "SUCCESS", "SUCCEEDED"):
                urls = st.get("output_images") or []
                if not urls or not str(urls[0]).startswith("https://"):
                    raise ImageError("魔搭說畫好了但沒有圖片")
                async with s.get(urls[0], timeout=aiohttp.ClientTimeout(total=90)) as r:
                    return await r.read()
            if status in ("FAILED", "FAIL", "CANCELED"):
                raise ImageError("魔搭畫圖失敗：%s" % str(st.get("errors") or st)[:160])
    raise ImageError("等太久了，魔搭可能在排隊")


# ---------------- 她自己的梗圖庫（存在資料庫 kv）----------------
def memes_all(memory):
    try:
        v = json.loads(memory.kv_get(KV_MEMES, "[]") or "[]")
        return v if isinstance(v, list) else []
    except Exception:
        return []


def meme_add(memory, caption, tags, channel_id, message_id, src=None):
    items = memes_all(memory)
    n = max([int(m["id"][1:]) for m in items if re.fullmatch(r"g\d+", str(m.get("id")))] or [0]) + 1
    it = {"id": "g%d" % n, "caption": caption, "tags": [t for t in tags if t][:6],
          "channel_id": channel_id, "message_id": message_id, "created": _today()}
    if src:
        it["src"] = src                                # "phone"＝使用者從手機給她的貼圖
    items.append(it)
    memory.kv_set(KV_MEMES, json.dumps(items[-200:], ensure_ascii=False))
    return it


def meme_drop(memory, mid):
    memory.kv_set(KV_MEMES, json.dumps([m for m in memes_all(memory) if m.get("id") != mid], ensure_ascii=False))


def meme_pick(memory, query="", random_ok=True):
    items = memes_all(memory)
    if not items:
        return None
    q = (query or "").strip().lower()
    if q:
        for m in items:
            if m["id"].lower() == q:
                return m
        def score(m):
            hay = m.get("caption", "") + " ".join(m.get("tags") or [])
            return sum(1 for ch in set(q) if ch in hay and not ch.isspace())
        best = max(items, key=score)
        if score(best) >= min(2, len(set(q))):
            return best
        if not random_ok:
            return None
    return random.choice(items)


def memes_prompt(memory, limit=20):
    items = memes_all(memory)[-limit:]
    if not items:
        return ""
    return "\n".join("- %s｜%s｜%s：%s" % (m["id"], "、".join(m.get("tags") or []),
                                         f"{_PU}給妳的貼圖" if m.get("src") == "phone" else "你自己做的梗圖",
                                         m.get("caption", ""))
                     for m in items)


# ---------------- Discord：bot.py 只要呼叫 handle_discord() ----------------
VIDEO_FALLBACK = ["程式碼 搞笑", "AutoCAD 教學", "鯨魚 紀錄片", "貓咪 搞笑"]


def _search_videos(query, n=3):
    """用 YouTube Data API（官方）多撈幾部，把遊戲廣告／業配擋掉，留前 n 部乾淨的。"""
    if os.getenv("VIDEO_SEARCH", "0") != "1":
        raise RuntimeError("撈影片功能沒開（Render 環境變數 VIDEO_SEARCH=1，並設 YOUTUBE_API_KEY）")
    import yt_api
    from ad_filter import is_game_ad
    out = []
    for e in yt_api.search(query, n + 8):
        if len(out) >= n:
            break
        if is_game_ad(e.get("title"), e.get("description"), e.get("channel")):
            print("[擋廣告] 跳過：%s" % (e.get("title") or "")[:40])
            continue
        out.append((e["title"], e["url"]))
    return out


async def send_gen_meme(bot_get_channel, channel, m, memory, reply_to=None):
    """重新抓存放那張梗圖的訊息，把附件再傳一次。訊息被刪了就從庫裡拿掉。"""
    import io
    import discord
    try:
        src = await bot_get_channel(int(m["channel_id"]))
        msg = await src.fetch_message(int(m["message_id"]))
        att = msg.attachments[0]
        data = await att.read()
    except (discord.NotFound, IndexError):
        meme_drop(memory, m["id"])
        return False
    except Exception as e:
        print(f"自製梗圖讀取失敗：{str(e)[:120]}")
        return False
    f = discord.File(io.BytesIO(data), filename=att.filename or "meme.png")
    if reply_to is not None:
        await reply_to.reply(file=f, mention_author=False)
    else:
        await channel.send(file=f)
    return True


def _clean_caption(text, fallback):
    t = re.sub(r"[「」『』\"“”']", "", (text or "").strip().splitlines()[0] if text else "")
    t = re.sub(r"^\s*(標語|梗圖)[:：]\s*", "", t).strip()
    return (t or fallback)[:20]


async def handle_discord(message, content, memory, service, bot_get_channel):
    """畫圖／做梗圖／傳自製梗圖／依關鍵字撈影片。處理了回 True，bot.py 就直接 return。"""
    import io
    import discord
    kind, arg = parse_command(content)
    if not kind:
        return False
    cid, uid = message.channel.id, message.author.id

    if kind == "video":
        if not arg:
            return False                              # 交給原本的隨機撈影片
        try:
            items = await asyncio.to_thread(_search_videos, arg, 3)
        except Exception as e:
            print(f"影片搜尋失敗：{e}")
            items = []
        if items:
            text = "撈到了：\n" + "\n".join("`%s`\n%s" % (t, u) for t, u in items)
        else:
            text = "撈不到「%s」，換個說法？" % arg
        sent = await message.reply(text, mention_author=False)
        memory.commit_exchange(cid, uid, content, "[你幫他撈了「%s」的影片]" % arg, message.id, sent.id)
        return True

    if kind == "meme_send":
        import memes as memes_mod
        stickers = list(getattr(memes_mod, "MEMES", []) or [])
        m = meme_pick(memory, arg, random_ok=False) if arg else None
        st = memes_mod.pick(arg) if (arg and not m and stickers) else None
        if not m and not st:
            # 沒指定或沒對到：自製梗圖和你給的貼圖混在一起隨機挑
            pool = [("gen", x) for x in memes_all(memory)] + [("st", x) for x in stickers]
            if not pool:
                return False                          # 都沒有 → 交給原本的網路梗圖
            kind2, pick = random.choice(pool)
            m, st = (pick, None) if kind2 == "gen" else (None, pick)
        if m and await send_gen_meme(bot_get_channel, message.channel, m, memory, reply_to=message):
            memory.add_message(cid, "assistant", f"[你剛傳了一張自己做的梗圖：{m.get('caption', '')}]")
            return True
        if st and await memes_mod.send_meme(message.channel, st):
            memory.add_message(cid, "assistant", f"[你剛傳了一張貼圖：{st.get('description', st['id'])}]")
            return True
        return False

    # draw / meme_make
    if not enabled():
        return False
    if not quota_ok(memory):
        sent = await message.reply("今天畫太多了，手好痠，明天再說。", mention_author=False)
        memory.commit_exchange(cid, uid, content, "今天畫太多了，手好痠，明天再說。", message.id, sent.id)
        return True
    ack = random.choice(["好，我來想個梗。", "交給我，保證好笑。"]) if kind == "meme_make" else \
        random.choice(["好啦，等我畫一下。", "哼，畫就畫，等著。"])
    await message.reply(ack, mention_author=False)
    caption = None
    if kind == "meme_make":
        topic = arg or "今天的日常"
        q = await service.quick(f"幫一張梗圖想一句 16 個字以內、好笑的繁體中文標語，主題是「{topic}」。"
                                "只回標語本身，不要引號、不要其他字。", max_tokens=60, include_events=False, chat=False)
        caption = _clean_caption(q, topic)
    on_image = False
    try:
        async with message.channel.typing():
            en, zh = await make_image(arg, service, caption)
            data = await draw(en or zh, shape_of(arg), memory)
            if caption:
                if zh:
                    on_image = True
                else:
                    data, on_image = await add_caption(data, caption)
    except ImageError as e:
        text = f"畫不出來……（{e}）"
        sent = await message.reply(text, mention_author=False)
        memory.commit_exchange(cid, uid, content, text, message.id, sent.id)
        return True
    text = "做好了，存進我的梗圖庫了。" if kind == "meme_make" else "畫好了，看吧。"
    if caption and not on_image:
        text += "\n「%s」" % caption
    sent = await message.reply(text, file=discord.File(io.BytesIO(data), filename="wei.png"), mention_author=False)
    if kind == "meme_make":
        it = meme_add(memory, caption, [arg] if arg else [], cid, sent.id)
        record = text + f"\n[你剛做了一張梗圖 {it['id']}：{caption}]"
    else:
        record = text + f"\n[你剛畫了一張圖：{arg}]"
    memory.commit_exchange(cid, uid, content, record, message.id, sent.id)
    return True


async def handle_web(text, memory, service=None):
    """iPhone 網頁版：回傳 None（不是畫圖指令）或 dict(reply=..., image=data URL 或 None)。"""
    import base64
    kind, arg = parse_command(text)
    if kind not in ("draw", "meme_make", "meme_send"):
        return None
    if kind == "meme_send":
        return None                                   # 網頁版的貼圖由 web_app.py 處理
    if not enabled():
        return {"reply": "雲端畫筆還沒設定好（CF_ACCOUNT_ID／CF_API_TOKEN）。", "image": None}
    caption = (arg or "今天的日常")[:16] if kind == "meme_make" else None
    try:
        en, zh = await make_image(arg, service, caption) if service is not None else (None, build_prompt(arg, caption))
        data = await draw(en or zh, shape_of(arg), memory)
        if caption and not zh:
            data, _ = await add_caption(data, caption)
    except ImageError as e:
        return {"reply": f"畫不出來……（{e}）", "image": None}
    mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    return {"reply": "畫好了，看吧。" if kind == "draw" else "梗圖做好了。",
            "image": "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))}
