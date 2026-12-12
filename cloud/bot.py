"""
Whale Girl 主程式：只負責把 Discord 事件接到各模組。

  memory.py        持久化記憶（SQLite）＋自身行為記憶＋待處理佇列
  ai_router.py     Gemini → Groq → OpenRouter 備援
  chat_service.py  對話核心（不依賴 Discord）
  diary.py         日記
  backup.py        資料庫備份到 Discord / 啟動時還原
  tts.py           語音
  memes.py         表情包
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import contextlib
import os
import random
import re
import signal
from datetime import datetime, time, timedelta

import aiohttp
import discord
from aiohttp import web
from discord.ext import tasks

import backup as backup_mod
import config as C
import diary as diary_mod
import image_gen as img_mod   # 雲端千問畫圖、自製梗圖、依關鍵字撈影片
import memes as memes_mod
import fish_cloud            # 記憶星圖：桌面、Discord、iPhone 共用的「會淡忘的記憶」
import life                  # 一天生活：24 格行程、跑去世界各地、換行程傳自拍
import news                  # 每日新聞：她讀完全文、挑喜歡的分享給你（免費 RSS）
import bili                  # B 站觀影日記（合規版）：你分享的影片她寫成日記，程式不連 B 站
import reminders             # 📅 行事曆提醒：時間到提醒你，沒按完成就一直催
import body_cloud            # 心情 💗＋身體 🧪：三邊共用（狀態存在資料庫）
import schedule              # 📋 我的日程：上傳 Excel 課表／作息／計畫，她知道你現在大概在幹嘛
import nudge                 # 💬 已讀不回／不讀：她主動傳的你很久沒回，她會發現、會碎念
import games                 # 🎮 小遊戲：手機網頁跟她玩五子棋、猜謎、21點、文字冒險…，她會記得
import rituals               # 🌅 早安晚安睡前陪聊（照日程）＋記得你提過的事＋💧 健康提醒（照作息）
import bond                  # 💞 好感度、吃醋、鬧脾氣、和好
import ledger                # 📒 理財小本本：「今天花了 120 吃飯」她就記帳，月初傳上個月統計
import album                 # 📔 共同回憶相簿：每週一整理上週的戰績、名句、自拍
import widget                # 📱 iPhone 桌面／鎖定畫面小工具（Scriptable）
import push as push_mod      # 🔔 手機推播（Bark／ntfy／Pushover）：鎖定畫面跳通知、鬧鐘穿過靜音真的響
import hunger                # 🍙 飢餓值：會餓、會飽、吃撐就跳過正餐；☾ 生理期提示
import location as location_mod   # 📍 我的位置＋☂️ 天氣穿搭（早安那句會提醒帶傘、穿外套）
import care                  # 💌 主動關心：考前一晚、考前、很晚還沒睡、壓力大
import lifelog               # 📈 習慣打卡、睡眠紀錄、每週報告（2026-12-08）
import journal               # 📔 日記本：每天整理聊過的事，手機可以往回翻
import datakit               # 📊 用量面板＋💾 一鍵備份還原
import together               # 💝 晚安語音、紀念日倒數、共同待辦、禮物商店（遊戲金幣）、一起聽歌
import react as react_mod    # 💗 她會在你的訊息上按表情（不花 AI）
import web_media             # 貼圖庫（倉庫 memes/＋memes_config.json）
import pet_api
import persona as persona_mod   # 角色設定：persona/character.json
import tts as tts_mod
import web_app
from ai_router import build_routers, has_any_provider
from chat_service import ChatService, sticker_gate, remember_discord_channel
from memory import MemoryManager
from messaging import send_like_human, send_scheduled
from text_utils import cut_at_sentence

intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)

MENTION = f"<@{C.OWNER_ID}> " if C.OWNER_ID else ""

memory = None
service = None
chat_router = None
diary_router = None
started_once = False
pet_ready = False   # 啟動與還原備份都完成後才開放桌寵入口
msgs_since_meme = C.MEME_COOLDOWN_MESSAGES
tts_settings = tts_mod.load_tts_settings()
tts_cooldown = tts_mod.Cooldown(15)
reactor = react_mod.Reactor()
_bg_tasks = set()            # 背景小任務（推播、按表情）留個參考，免得被回收

WATER_HOURS = [time(hour=h, tzinfo=C.TW) for h in range(9, 23)]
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
MORNING_LINES = [
    f"{_PU}，八點了。起床，不要又賴到最後一秒。",
    "早啊。你醒了沒？今天不是有課嗎。",
    "八點囉，快起來，我可不想又看你遲到。",
]
NIGHT_LINES = [
    "十一點了欸，該睡了吧。明天還要早起。",
    f"晚安，{_PU}。不要再滑手機了，去睡。",
    "差不多該睡了啦，大學生也是需要睡覺的。",
]
BUSY_LINES = [
    "我卡了一下，等等再回你。",
    "欸我剛剛恍神了，等一下補回你。",
    "等我一下，我腦袋打結了，馬上回你。",
]
RICE_IMG = "https://images.unsplash.com/photo-1516684732162-798a0062be99?q=80&w=600&auto=format&fit=crop"
FISH_IMG = "https://images.unsplash.com/photo-1607153333879-c174d265f1d2?q=80&w=600&auto=format&fit=crop"


# ---------------- 工具 ----------------
async def get_channel_safe(cid):
    ch = bot.get_channel(cid)
    if ch:
        return ch
    try:
        return await bot.fetch_channel(cid)
    except discord.Forbidden:
        print(f"⚠️ {cid}：機器人沒有權限看這個頻道")
    except discord.NotFound:
        print(f"⚠️ {cid}：找不到，ID 錯了或機器人不在那個伺服器")
    except Exception as e:
        print(f"⚠️ {cid}：取得頻道失敗：{e}")
    return None


async def download_image(url, mime):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    return (await resp.read(), mime or "image/png")
    except Exception as e:
        print(f"圖片處理失敗: {e}")
    return None


async def send_repo_sticker(channel, st):
    """把倉庫 memes/ 裡的一張貼圖傳到 Discord。"""
    if channel is None or not st:
        return False
    fn = os.path.basename(str(st.get("file") or st.get("url", "").rsplit("/", 1)[-1]))
    path = os.path.join(web_media.MEMES_DIR, fn)
    if not fn or not os.path.isfile(path):
        return False
    try:
        await channel.send(file=discord.File(path, filename=fn))
        return True
    except Exception as e:
        print(f"貼圖傳送失敗：{str(e)[:100]}")
        return False


async def fetch_meme():
    """Reddit 官方 Data API 拿一張梗圖（要 REDDIT_CLIENT_ID／SECRET，見 reddit_api.py）。"""
    try:
        import reddit_api
        url, title, post = await asyncio.to_thread(reddit_api.random_meme)
        if url:
            return url, "%s（來源：%s）" % (title, post)
    except Exception as e:
        print(f"抓取梗圖失敗：{e}")
    return None, None


def search_video(query):
    """用 YouTube Data API（官方）撈 10 部，把遊戲廣告／業配擋掉，只留第一部乾淨的。需要 YOUTUBE_API_KEY。"""
    from ad_filter import is_game_ad
    import yt_api
    clean = []
    for e in yt_api.search(query, 10):
        if is_game_ad(e.get("title"), e.get("description"), e.get("channel")):
            print("[擋廣告] 跳過：%s" % (e.get("title") or "")[:40])
            continue
        clean.append(e)
    return {"entries": clean[:1]}


async def send_voice_file(channel, reply_text):
    """語音：用語音稿產生 mp3（Discord 顯示的原文不變），傳完立刻清掉暫存檔。"""
    speech = tts_mod.prepare_speech_text(reply_text)
    if not speech:
        return
    path = tts_mod.temp_mp3_path()
    try:
        await tts_mod.generate_voice(speech, tts_settings, path)
        await channel.send(file=discord.File(path))
    except Exception as e:
        print(f"語音生成失敗：{e}")
        await channel.send("喉嚨有點啞，發不出聲音。")
    finally:
        if os.path.exists(path):
            os.remove(path)


async def seed_chat_history_from_discord():
    """第一次升級（資料庫還是空的）時，從對話頻道讀回最近的對話，不會從零開始。"""
    if memory.recent_chat(C.TARGET_CHANNEL_ID, 1):
        return
    ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
    if not ch:
        return
    try:
        msgs = [m async for m in ch.history(limit=20) if m.content.strip()]
    except Exception as e:
        print(f"匯入對話歷史失敗：{e}")
        return
    for m in reversed(msgs):
        if SECRET_RE.match(m.content.strip()) or m.content.startswith("🤫"):
            continue                                # 偷偷餵的指令不給她看
        if m.author == bot.user:
            memory.add_message(ch.id, "assistant", m.content.strip(),
                               discord_message_id=m.id, ts=m.created_at.timestamp())
        elif not m.author.bot:
            t = m.content.replace(f"<@{bot.user.id}>", "").strip()
            if t:
                memory.add_message(ch.id, "user", t, user_id=m.author.id,
                                   discord_message_id=m.id, ts=m.created_at.timestamp())
    print(f"已從 Discord 匯入 {len(msgs)} 則對話歷史")


def public_url():
    return (os.getenv("PUBLIC_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip()).rstrip("/")


def wake_url():
    base = public_url()
    if not base:
        return None
    return "%s/api/push/wake?k=%s" % (base, push_mod.wake_token(service.widget._secret()))


def push_dedup():
    """🔕 PUSH_DEDUP=1（預設）：Discord 已經傳到的那一句，就不再推 Bark（不然手機會響兩次）。
    鬧鐘例外：Discord 叫不醒靜音模式，鬧鐘一定推。Discord 傳不出去時，Bark 才補推。PUSH_DEDUP=0 改回兩邊都推。"""
    return os.getenv("PUSH_DEDUP", "1").strip() != "0"


async def push_phone(text, kind="chat", title=None, discord_ok=False):
    """🔔 同一句話也推到手機推播 App（沒設 BARK_KEY／NTFY_TOPIC 就什麼都不做）。
    discord_ok=True：這句 Discord 已經傳到了 → 開著 PUSH_DEDUP 時就不推（鬧鐘還是推）。"""
    p = getattr(service, "push", None) if service is not None else None
    if p is None or not p.wants(kind):
        return
    if discord_ok and kind != "alarm" and push_dedup():
        return
    name = getattr(C, "BOT_NAME", None) or os.getenv("BOT_NAME") or f"{_PN}"
    body = re.sub(r"<@!?\d+>|^-# .*$", "", text, flags=re.M).strip()
    title = title or {"alarm": "⏰ %s叫你起床" % name, "remind": "📅 %s提醒你" % name,
                      "health": "💧 %s" % name}.get(kind, "🐋 %s" % name)
    try:
        await p.send(title, body, kind, url=wake_url() if kind == "alarm" else None)
    except Exception as e:
        print(f"[推播] 失敗：{str(e)[:100]}")


# ---------------- 網頁（Render 健康檢查 / Better Stack）----------------
async def start_web_server():
    async def handle(request):
        return web.Response(text="Whale Girl is alive!")

    app = web.Application(client_max_size=16 * 1024 * 1024)
    async def healthz(request):
        return web.Response(text="ok")
    app.router.add_get("/healthz", healthz)   # 保持清醒／UptimeRobot 用（很輕）
    pet_api.register(app, lambda: {"service": service, "memory": memory, "ready": pet_ready})
    fish_cloud.register(app, service.fish, history=fish_cloud.discord_history(   # 「匯入舊對話」用
        bot, get_channel_safe, C.TARGET_CHANNEL_ID, memory, C.OWNER_ID))
    service.life.install()                    # 系統提示多「今天在哪、在幹嘛」一段
    life.register(app, service.life)          # 手機 🗺️：/api/life；桌面：/pet/life
    service.news.install()                    # 系統提示多「最近分享過的新聞重點」
    news.register(app, service.news)          # 手機 📰：/api/news；桌面：/pet/news
    service.reminders.install()               # 系統提示多「使用者還沒做完的待辦」
    reminders.register(app, service.reminders)  # 手機 📅：/api/reminders；桌面：/pet/reminders
    service.schedule.install()                # 系統提示多「使用者現在照日程在幹嘛／今天接下來／最近計畫」
    service.bili.install()                    # 系統提示多「最近的觀影日記／你分享的影片」
    bili.register(app, service.bili)          # /api/bili、/pet/bili
    schedule.register(app, service.schedule)  # 手機 📅 最下面 📋：/api/schedule；桌面：/pet/schedule
    service.body.install()                    # 系統提示多「心情／身體」兩段，每輪背景判心情
    service.hunger.install()                  # 🍙 系統提示多「肚子」一段；被餵會飽、還飽就跳過她自己的正餐
    service.nudge.install()                   # 很久才回她時，她回話會順口唸一句
    nudge.register(app, service.nudge)        # 手機：/api/nudge（她主動傳的話跳出來＋已讀）
    service.games.install()                   # 系統提示多「最近一起玩的小遊戲」
    games.register(app, service.games)        # 手機 ☰ 小遊戲：/api/games
    service.rituals.install()                 # 系統提示多「他提過的事／睡前／該睡了」；每輪記他說的考試、約會、生病
    service.bond.install()                    # 系統提示多「好感度／今天的底色／鬧脾氣吃醋」
    service.ledger.install()                  # 聊天講到花錢就記帳（不多花 AI）＋月初統計
    ledger.register(app, service.ledger)      # 手機 ☰ 理財小本本：/api/ledger
    service.album.install()                   # 每局遊戲、她的自拍收進這週相簿；週一整理
    album.register(app, service.album)        # 手機 ☰ 回憶相簿：/api/album
    service.location.install()                # 📍 系統提示多一行「他現在大概在哪、天氣」
    location_mod.register(app, service.location)  # 手機 ☰ 我的位置：/api/location
    service.care.install()                    # 💌 系統提示多一行「最近壓力」；考前／很晚沒睡／壓力大主動傳
    care.register(app, service.care)          # /api/care/seen（網頁開著＝還醒著）
    service.lifelog.install()                 # 📈 聊天／網頁／電腦＝醒著 → 推算睡眠；系統提示多「睡眠、習慣」；週一傳週報
    lifelog.register(app, service.lifelog)    # 手機 ☰ 習慣打卡／睡眠紀錄／每週報告：/api/lifelog；桌面：/pet/presence、/pet/focus
    service.journal.install()                 # 📔 每天 23:40 整理今天聊了什麼
    journal.register(app, service.journal)    # 手機 ☰ 日記本：/api/journal
    service.together.install()                # 💝 系統提示多「快到的紀念日／一起的待辦／送過的禮物」；遊戲給金幣；睡覺時間錄晚安語音
    together.register(app, service.together)  # 手機 ☰ 紀念日、待辦、禮物、聽歌、晚安語音：/api/together
    datakit.register(app, service, memory, service.usage)   # 📊 /api/usage、💾 /api/backup
    widget.register(app, service.widget)      # iPhone 小工具：/api/widget（只能看的鑰匙）
    push_mod.register(app, service.push, service.reminders,   # 點鬧鐘通知＝關掉鬧鐘：/api/push/wake
                      service.widget._secret, public_url)
    body_cloud.register(app, service.body)
    # iPhone / 瀏覽器網頁版：一定要設 WEB_ACCESS_TOKEN（至少 16 字）才會開，沒設就只有健康檢查頁
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    if len(web_token) >= 16:
        web_app.setup_web_routes(app, service, memory, tts_settings, ready=lambda: pet_ready,
                                 get_channel=get_channel_safe)
        print("網頁版已開啟（需要 WEB_ACCESS_TOKEN）")
    else:
        app.router.add_get("/", handle)
        print("⚠️ 沒設定 WEB_ACCESS_TOKEN（至少 16 字），網頁版未開啟；只提供健康檢查頁")
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    await web.TCPSite(runner, "0.0.0.0", port).start()
    print(f"假網頁已啟動！Port: {port}")


# ---------------- 「我醒了」一天最多一次、舊備份清理 ----------------
async def should_say_awake(ch):
    """WAKE_MSG=day（預設）：今天已經說過「我醒了」就不再說（Render 睡著又醒、重新部署都不會洗版）。
    WAKE_MSG=0：完全不說；WAKE_MSG=1：每次開機都說（舊的樣子）。"""
    mode = os.getenv("WAKE_MSG", "day").strip().lower()
    if mode in ("0", "off", "false", "no"):
        return False
    if mode in ("1", "on", "always"):
        return True
    today = datetime.now(C.TW).date()
    try:
        async for m in ch.history(limit=50):
            if m.author.id == bot.user.id and m.content.strip() == "我醒了。" and \
                    m.created_at.astimezone(C.TW).date() == today:
                return False
    except Exception as e:
        print(f"[我醒了] 讀不到頻道紀錄，照常說：{str(e)[:80]}")
    return True


BACKUP_NAME_RE = re.compile(r"^whale-backup-(\d{4}-\d{2}-\d{2})_\d{6}\.db\.gz$")


async def prune_backups(ch):
    """💾 BACKUP_KEEP=10：Discord 備份頻道只留最新 10 份＋最近 14 天每天最後一份，更舊的她自己刪掉。
    預設 0＝不刪（刪掉就救不回來，要你自己決定）。只刪她自己傳的 whale-backup 檔，別人的訊息不碰。
    最新一份比留著的最大那份小很多（可能是空的資料庫）就先不刪，免得把好的備份擠掉。"""
    try:
        keep = int(os.getenv("BACKUP_KEEP", "0") or 0)
    except ValueError:
        keep = 0
    if keep <= 0 or ch is None:
        return
    keep = max(keep, 3)
    try:
        items = []
        async for m in ch.history(limit=300):
            if m.author.id != bot.user.id or len(m.attachments) != 1:
                continue
            a = m.attachments[0]
            mt = BACKUP_NAME_RE.match(a.filename or "")
            if mt:
                items.append((m, mt.group(1), a.size or 0))   # 新的在前面
        if len(items) <= keep:
            return
        kept = items[:keep]
        days_seen = set()
        cutoff = (datetime.now(C.TW) - timedelta(days=14)).strftime("%Y-%m-%d")
        for it in items:
            if it[1] >= cutoff and it[1] not in days_seen:
                days_seen.add(it[1])
                if it not in kept:
                    kept.append(it)
        biggest = max(sz for _m, _d, sz in kept)
        if items[0][2] < biggest * 0.6:
            print("[備份] 最新一份比之前小很多，先不清舊備份")
            return
        drop = [it for it in items if it not in kept]
        for m, _d, _sz in drop:
            with contextlib.suppress(Exception):
                await m.delete()
                await asyncio.sleep(1.2)                     # 慢慢刪，不要被 Discord 限速
        if drop:
            print(f"[備份] 清掉 {len(drop)} 份舊備份，留 {len(kept)} 份")
    except Exception as e:
        print(f"[備份] 清理舊備份失敗：{str(e)[:100]}")


# ---------------- 啟動 ----------------
@bot.event
async def on_ready():
    global started_once, pet_ready
    print(f"登入成功：{bot.user}")
    if started_once:
        return
    started_once = True

    # 1) 資料庫是空的 → 從 Discord 備份還原
    backup_ch = await get_channel_safe(C.BACKUP_CHANNEL_ID)
    if memory.is_empty() and backup_ch:
        ok = await backup_mod.restore_latest_backup(backup_ch, memory, bot.user.id)
        print("已從 Discord 備份還原記憶" if ok else "找不到備份，從空白開始")
    memory.reset_processing()

    # 2) 日記：補進資料庫沒有的（也防止重複寫日記）
    diary_ch = await get_channel_safe(C.DIARY_CHANNEL_ID)
    if diary_ch:
        n = await diary_mod.import_diaries_from_discord(memory, diary_ch, bot.user.id)
        if n:
            print(f"從日記頻道補回 {n} 篇日記")
    service.memory_context = await diary_mod.load_memory_context(memory, diary_router)
    await seed_chat_history_from_discord()

    if diary_ch and await should_say_awake(diary_ch):
        try:
            await diary_ch.send("我醒了。")
        except Exception as e:
            print(f"⚠️ 無法在日記頻道發送訊息：{e}")
    if backup_ch:
        await prune_backups(backup_ch)

    async def life_deliver(text, data):
        ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
        if not ch:
            return
        head = MENTION if os.getenv("LIFE_MENTION", "0").strip() == "1" else ""
        if data:
            import io
            await ch.send(head + text, file=discord.File(io.BytesIO(data), filename="wei_selfie.png"))
        else:
            await ch.send(head + text)
        service.nudge.mark_sent("life_selfie", text)
        await push_phone(text + ("（傳了一張自拍）" if data else ""), discord_ok=True)
    service.life.deliver = life_deliver

    news_thread = {"date": None, "ch": None}

    async def news_deliver(text, item):
        cid = int(os.getenv("NEWS_CHANNEL_ID", "0") or 0) or C.TARGET_CHANNEL_ID
        ch = await get_channel_safe(cid)
        if not ch:
            return
        head = MENTION if os.getenv("NEWS_MENTION", "0").strip() == "1" else ""
        if os.getenv("NEWS_THREAD", "0").strip() == "1" and hasattr(ch, "create_thread"):
            day = item.get("date")
            if news_thread["date"] != day:
                try:
                    starter = await ch.send(f"{_PN}的今日新聞 {day[5:].replace('-', '/')}")
                    news_thread["ch"] = await starter.create_thread(name=f"{_PN}的今日新聞 {day[5:]}",
                                                                    auto_archive_duration=1440)
                    news_thread["date"] = day
                except Exception as e:
                    print(f"[新聞] 開討論串失敗，今天改傳在頻道：{str(e)[:100]}")
                    news_thread["ch"] = None
                    news_thread["date"] = day
            if news_thread["ch"] is not None:
                ch = news_thread["ch"]
        await ch.send(head + text)
        service.nudge.mark_sent("news_share", text)
    service.news.deliver = news_deliver

    async def nudge_deliver(text):
        ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
        ok = False
        if ch:
            head = "" if os.getenv("NUDGE_MENTION", "1").strip() == "0" else MENTION
            try:
                await ch.send((head + text)[:1990])
                ok = True
            except Exception as e:
                print(f"[碎念] Discord 傳送失敗，改用推播：{str(e)[:100]}")
        await push_phone(text, discord_ok=ok)
    service.nudge.deliver = nudge_deliver
    service.nudge.pick_sticker = web_media.repo_by_tags

    async def nudge_sticker(st):
        return await send_repo_sticker(await get_channel_safe(C.TARGET_CHANNEL_ID), st)
    service.nudge.send_sticker = nudge_sticker

    async def bili_deliver(text, item):
        cid = int(os.getenv("BILI_CHANNEL_ID", "0") or 0) or C.TARGET_CHANNEL_ID
        ch = await get_channel_safe(cid)
        if ch:
            await ch.send(text[:1990])
    service.bili.deliver = bili_deliver

    async def reminder_deliver(text, ids, alarm=False):
        sent = await alert_owner(text, with_buttons=bool(ids), loud=alarm, kind="alarm" if alarm else "remind")
        return sent
    service.reminders.deliver = reminder_deliver

    async def schedule_deliver(text):           # 📋 上課前通知：只講一次，不加 ✅💤
        sent = await alert_owner("🔔 " + text, with_buttons=False, kind="remind")
        return sent[0] if sent else None
    service.schedule.deliver = schedule_deliver

    async def ritual_deliver(text, push="chat"):   # 🌅 早安晚安、💧 喝水、🏃 運動：私訊（手機會跳）＋頻道留一則
        await alert_owner(text, with_buttons=False, kind=push)
    service.rituals.deliver = ritual_deliver

    async def goodnight_voice(text):            # 🌙 晚安語音：私訊一句字＋一個 mp3（手機推播也會跳）
        await alert_owner("🌙 " + text, with_buttons=False, kind="chat")
        if C.OWNER_ID:
            user = bot.get_user(C.OWNER_ID) or await bot.fetch_user(C.OWNER_ID)
            await send_voice_file(user, text)
    service.together.voice_deliver = goodnight_voice

    async def backup_now():                      # 💾 手機還原備份後：馬上傳一份到 Discord
        ch = await get_channel_safe(C.BACKUP_CHANNEL_ID)
        if not ch:
            memory.dirty = True
            return
        await backup_mod.upload_backup(ch, memory, bot.user.id)
        memory.take_dirty()
    service.backup_now = backup_now

    service.push.open_url = lambda: (public_url() + "/") if public_url() else None

    async def push_woke(title):                 # 點了鬧鐘通知：頻道說一聲
        ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
        if ch:
            await ch.send(random.choice(["醒了就好。", "點了通知就算醒了喔，不准再睡回去。", "早，鬧鐘幫你關了。"]))
    service.push.on_wake = push_woke

    # RITUALS=0 才用回原本固定 8:00／23:00 早安晚安、每小時喝水
    old_loops = () if service.rituals.on else (daily_greeting, water_reminder)
    for loop_task in (life_loop, news_loop, bili_loop, reminder_loop, ritual_loop, proactive_chat, write_diary,
                      backup_loop, retry_pending, nudge_loop, keep_awake) + old_loops:
        if not loop_task.is_running():
            loop_task.start()
    pet_ready = True


# ---------------- 提醒／鬧鐘：一定要讓手機跳通知 ----------------
async def dm_owner(text):
    """私訊使用者。私訊在手機上一定會推播（不受伺服器靜音、「只有 @提及」設定影響）。"""
    if not C.OWNER_ID:
        return None
    try:
        user = bot.get_user(C.OWNER_ID) or await bot.fetch_user(C.OWNER_ID)
        return await user.send(text[:1990])
    except Exception as e:
        print(f"[提醒] 私訊失敗（Discord 隱私設定要開「允許伺服器成員私訊」）：{str(e)[:120]}")
        return None


async def alert_owner(text, with_buttons=True, loud=False, kind="remind"):
    """提醒／鬧鐘：預設私訊你＋聊天頻道留一則＋手機推播（有設的話）。回傳傳成功的訊息清單（按 ✅💤 用）。
    REMIND_DM=0 → 不私訊，只在頻道 @你。鬧鐘（loud）頻道那則也會 @你，等於響兩次。
    kind：alarm／remind／chat／health ── 決定推播多大聲（鬧鐘會穿過靜音）。"""
    out = []
    early = kind == "alarm" or not push_dedup()
    if early:
        t = asyncio.create_task(push_phone(text, kind))   # 鬧鐘：推播最先出去，不等 Discord
        _bg_tasks.add(t)
        t.add_done_callback(_bg_tasks.discard)
    use_dm = os.getenv("REMIND_DM", "1").strip() != "0"
    mention_on = os.getenv("REMIND_MENTION", "1").strip() != "0"
    dm = await dm_owner(text) if use_dm else None
    if dm is not None:
        out.append(dm)
    cid = int(os.getenv("REMIND_CHANNEL_ID", "0") or 0) or C.TARGET_CHANNEL_ID
    ch = await get_channel_safe(cid)
    if ch is not None:
        ping = mention_on and (dm is None or loud)   # 私訊成功就不在頻道重複 @（鬧鐘例外）
        try:
            out.append(await ch.send(((MENTION if ping else "") + text)[:1990],
                                     allowed_mentions=discord.AllowedMentions(users=ping)))
        except Exception as e:
            print(f"[提醒] 頻道傳送失敗：{str(e)[:120]}")
    if not early:
        await push_phone(text, kind, discord_ok=bool(out))   # 🔕 Discord 到了就不再響 Bark；傳不出去才補推
    if not out:
        raise RuntimeError("私訊和聊天頻道都傳不出去（檢查 OWNER_ID、TARGET_CHANNEL_ID、機器人權限）")
    if with_buttons:
        for m in out:
            for emo in ("✅", "💤"):                  # 按一下就完成／延後
                with contextlib.suppress(Exception):
                    await m.add_reaction(emo)
    return out


# ---------------- 定時任務（每一則都會寫進自身行為記憶）----------------
@tasks.loop(time=[time(8, 0, tzinfo=C.TW), time(23, 0, tzinfo=C.TW)])
async def daily_greeting():
    ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
    if not ch:
        return
    if datetime.now(C.TW).hour == 8:
        text = random.choice(MORNING_LINES)
        sent = await send_scheduled(memory, ch, "greeting_morning", text, MENTION)
        service.nudge.mark_sent("greeting", text)             # 早安沒回也算已讀不回
        await push_phone(text, discord_ok=sent is not None)
    else:
        await send_scheduled(memory, ch, "greeting_night", random.choice(NIGHT_LINES), MENTION)


@tasks.loop(time=WATER_HOURS)
async def water_reminder():
    ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
    if ch:
        await send_scheduled(memory, ch, "water_reminder", random.choice(WATER_LINES), MENTION)


@tasks.loop(hours=3)
async def proactive_chat():
    now = datetime.now(C.TW)
    if not (9 <= now.hour <= 22):
        return
    # 重新部署／重啟時 loop 會馬上跑一次：距離上次主動找你不到 2.5 小時就先不講（省 AI、也不會一重啟就傳訊息）
    try:
        last = float(memory.kv_get("proactive_last", "0") or 0)
    except Exception:
        last = 0
    if datetime.now().timestamp() - last < 2.5 * 3600:
        return
    with contextlib.suppress(Exception):
        memory.kv_set("proactive_last", str(datetime.now().timestamp()))
    ch = await get_channel_safe(C.TARGET_CHANNEL_ID)
    if not ch:
        return
    prompt = (f"現在台灣時間 {now.strftime('%H:%M')}。你想主動找{_PU}聊天，像朋友隨手傳訊息那樣說一句話，"
              "20 字左右。不要動作描寫，不要問候模板，可以是吐槽、隨口問一句、或突然想到的事。"
              "不要重複你最近已經說過的話；系統提示裡【剛剛的聊天】和【最近問過的生活小事】他已經回答過的，"
              "不要再問一次（例如他說吃過了就別再問吃飯了沒），可以接著那件事聊或換個話題。")
    text = await service.quick(prompt, max_tokens=100)
    if text:
        sent = await send_scheduled(memory, ch, "proactive_chat", text, MENTION)
        service.nudge.mark_sent("proactive_chat", text)       # 開始算「已讀不回」
        await push_phone(text, discord_ok=sent is not None)


@tasks.loop(minutes=5)
async def keep_awake():
    """Render 免費方案：15 分鐘沒有人連網頁就會睡著（Discord 也跟著斷線、鬧鐘不會響）。
    每 5 分鐘自己連一次自己的網址，讓她不要睡著。KEEP_AWAKE=0 關掉（例如你已經用 UptimeRobot／Better Stack）。"""
    base = public_url()
    if not base or os.getenv("KEEP_AWAKE", "1").strip() == "0":
        return
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
            async with s.get(base + "/healthz") as r:
                await r.read()
    except Exception as e:
        print(f"[保持清醒] 連不到自己：{str(e)[:80]}")


@tasks.loop(minutes=1)
async def ritual_loop():
    try:
        await service.rituals.tick()
    except Exception as e:
        print(f"[儀式] tick 失敗：{str(e)[:120]}")


@tasks.loop(minutes=5)
async def nudge_loop():
    try:
        await service.nudge.tick()
    except Exception as e:
        print(f"[已讀不回] tick 失敗：{str(e)[:120]}")


@tasks.loop(minutes=1)
async def write_diary():
    now = datetime.now(C.TW)
    if not (now.hour == 23 and now.minute >= 30):
        return
    ch = await get_channel_safe(C.DIARY_CHANNEL_ID)
    if not ch:
        return
    status, diary_text = await diary_mod.write_daily_diary(memory, diary_router, service, ch)
    if status == "written":
        service.memory_context += f"\n---\n{diary_text}"


@tasks.loop(minutes=C.BACKUP_INTERVAL_MIN)
async def backup_loop():
    if not memory.take_dirty():
        return
    ch = await get_channel_safe(C.BACKUP_CHANNEL_ID)
    if not ch:
        memory.dirty = True
        return
    try:
        size = await backup_mod.upload_backup(ch, memory, bot.user.id)
        print(f"已備份到 Discord（{size} bytes）")
        await prune_backups(ch)
    except Exception as e:
        print(f"⚠️ 備份失敗：{str(e)[:120]}")
        memory.dirty = True


async def process_pending_item(item):
    """補回覆之前因為 AI 全部故障而留在佇列的訊息。"""
    ch = await get_channel_safe(item["channel_id"])
    if not ch:
        return
    image = None
    if item.get("attachment_url"):
        image = await download_image(item["attachment_url"], item.get("attachment_mime"))
    ans = await service.answer(item["id"], image=image)
    if ans is None:
        return
    original = None
    if item.get("discord_message_id"):
        try:
            original = await ch.fetch_message(item["discord_message_id"])
        except Exception:
            original = None
    text = ans.text if original else MENTION + ans.text
    try:
        sent = await send_like_human(ch, text, reply_to=original)
    except Exception as e:
        print(f"補回覆發送失敗：{str(e)[:100]}")
        service.abort(ans)
        return
    service.commit(ans, bot_message_id=sent[0].id if sent else None)


@tasks.loop(minutes=5)
async def life_loop():
    try:
        await service.life.tick()
    except Exception as e:
        print(f"[一天] tick 失敗：{str(e)[:120]}")


@tasks.loop(minutes=5)
async def news_loop():
    try:
        await service.news.tick()
    except Exception as e:
        print(f"[新聞] tick 失敗：{str(e)[:120]}")


@tasks.loop(minutes=5)
async def bili_loop():
    try:
        await service.bili.tick()
    except Exception as e:
        print(f"[B站] tick 失敗：{str(e)[:120]}")


@tasks.loop(minutes=1)
async def reminder_loop():
    try:
        await service.reminders.tick()
    except Exception as e:
        print(f"[提醒] tick 失敗：{str(e)[:120]}")
    try:
        await service.schedule.tick()             # 📋 上課前 N 分鐘叫你去上課（每堂一次）
    except Exception as e:
        print(f"[日程] tick 失敗：{str(e)[:120]}")


@bot.event
async def on_raw_reaction_add(payload):
    """提醒訊息按 ✅＝完成、💤＝延後 30 分鐘（只有你按才算）。"""
    if service is None or bot.user is None or payload.user_id == bot.user.id:
        return
    if C.OWNER_ID and payload.user_id != C.OWNER_ID:
        return
    with contextlib.suppress(Exception):
        service.nudge.on_seen(how="react")        # 你按了表情＝你有看到她的訊息（已讀）
    try:
        msg = service.reminders.on_reaction(payload.message_id, str(payload.emoji))
    except Exception as e:
        print(f"[提醒] 反應處理失敗：{str(e)[:120]}")
        return
    if msg:
        ch = bot.get_channel(payload.channel_id)
        if ch is None and payload.guild_id is None:      # 私訊那則按的 → 回在私訊
            await dm_owner(msg)
            return
        ch = ch or await get_channel_safe(payload.channel_id)
        if ch:
            with contextlib.suppress(Exception):
                await ch.send(msg)


@bot.event
async def on_typing(channel, user, when):
    """你在打字＝你有在看她的訊息（Discord 沒有已讀，這是最接近的訊號）。"""
    if service is None or user.bot:
        return
    if C.OWNER_ID and user.id != C.OWNER_ID:
        return
    with contextlib.suppress(Exception):
        service.nudge.on_seen(how="typing")


@tasks.loop(minutes=2)
async def retry_pending():
    for item in memory.list_pending(min_age_sec=60, limit=3):
        try:
            await process_pending_item(item)
        except Exception as e:
            print(f"處理佇列失敗：{str(e)[:120]}")


# ---------------- 管理員語音測試指令 ----------------
async def handle_tts_admin(message, content):
    parts = content.split(None, 2)
    sub = parts[1].lower() if len(parts) > 1 else "help"
    rest = parts[2] if len(parts) > 2 else ""

    if sub == "voices":
        try:
            voices = await tts_mod.list_chinese_voices(force=True)
        except Exception as e:
            await message.reply(f"查詢聲線失敗：{str(e)[:150]}", mention_author=False)
            return
        lines = [f"{v['name']}（{v['gender']}・{v['locale']}）" for v in voices[:30]]
        await message.reply(cut_at_sentence("Edge-TTS 目前的中文聲線：\n" + "\n".join(lines), 1900),
                            mention_author=False)
    elif sub == "presets":
        lines = [f"{k}：語速 {v['rate']}、音調 {v['pitch']}、音量 {v['volume']}" for k, v in
                 tts_mod.PRESETS.items()]
        cur = tts_settings
        await message.reply(
            f"目前設定：{cur['voice']}、語速 {cur['rate']}、音調 {cur['pitch']}、音量 {cur['volume']}\n"
            + "\n".join(lines), mention_author=False)
    elif sub == "test":
        if not tts_cooldown.ready():
            await message.reply("測試太頻繁了，等 15 秒再試。", mention_author=False)
            return
        settings, text, err = tts_mod.parse_tts_args(rest, tts_settings)
        if err:
            await message.reply(err, mention_author=False)
            return
        try:  # 只接受 Edge-TTS 真的有的聲線
            names = {v["name"] for v in await tts_mod.list_chinese_voices()}
            if names and settings["voice"] not in names:
                await message.reply(f"Edge-TTS 沒有這個聲線：{settings['voice']}，用 !tts voices 查詢。",
                                    mention_author=False)
                return
        except Exception as e:
            print(f"聲線清單查詢失敗，略過檢查：{e}")
        path = tts_mod.temp_mp3_path("ttstest_")
        try:
            await tts_mod.generate_voice(tts_mod.prepare_speech_text(text), settings, path)
            info = (f"{settings['voice']}｜語速 {settings['rate']}｜音調 {settings['pitch']}"
                    f"｜音量 {settings['volume']}")
            await message.reply(content=info, file=discord.File(path), mention_author=False)
        except Exception as e:
            await message.reply(f"語音產生失敗：{str(e)[:120]}", mention_author=False)
        finally:
            if os.path.exists(path):
                os.remove(path)
    else:
        await message.reply(
            "!tts voices：列出可用聲線\n!tts presets：目前設定與預設組合\n"
            "!tts test [voice=…] [rate=+5%] [pitch=-2Hz] [volume=+0%] [preset=calm] 文字",
            mention_author=False)


# ---------------- 🍚 餵她／🤫 偷偷餵 ----------------
FEED_RE = re.compile(r"^[!！](?:餵|喂|吃|喝)\s*(.+)$")
SECRET_RE = re.compile(r"^[!！/](?:偷偷餵?|偷餵|偷藥|偷加)\s*(.*)$")


def _body_op(op, name):
    bc = getattr(service, "body", None)
    if bc is None or bc.body() is None:
        return False, "身體系統還沒醒來（或 ENDOCRINE=0）", ""
    return bc.body_op({"op": op, "name": name})


async def handle_feed(message, content):
    """回傳 True＝處理完了；回傳字串＝正常餵食，把這句當成你說的話繼續讓她回（她知道、會記得）。
    !餵 大白飯：她會用自己的話回。!偷偷 開心藥丸：只改身體，不回話、不記進對話，
    會試著刪掉你那則訊息（機器人要有「管理訊息」權限），結果私訊給你。"""
    m = SECRET_RE.match(content)
    if m:
        if C.OWNER_ID and message.author.id != C.OWNER_ID:
            return True                                 # 別人打的也不要讓她看到
        ok, msg, _ = _body_op("secret", m.group(1).strip())
        try:
            if message.guild is not None:
                await message.delete()
        except Exception:
            msg += "（訊息刪不掉：給機器人「管理訊息」權限，或改私訊打）"
        try:
            await message.author.send(msg)
        except Exception:
            try:
                await message.channel.send(msg, delete_after=6)
            except Exception:
                pass
        return True
    m = FEED_RE.match(content)
    if not m:
        return False
    ok, msg, feed = _body_op("drug", m.group(1).strip())
    if not ok:
        await message.reply(f"哼，{m.group(1).strip()[:20]}是什麼？我不吃。", mention_author=False)
        return True
    return feed or f"（我拿了{m.group(1).strip()[:20]}給妳，妳吃下去了）"


# ---------------- 🔔 推播指令 ----------------
async def handle_push_cmd(message, content):
    p = service.push
    if content == "!推播" or not p.on:
        await message.reply(p.status_text() + "\n-# !推播測試＝傳一則一般通知；!鬧鐘測試＝像鬧鐘一樣大聲響一次",
                            mention_author=False)
        return
    alarm = content == "!鬧鐘測試"
    ok = await p.send("⏰ 鬧鐘測試" if alarm else "🐋 推播測試",
                      "這是鬧鐘聲音，靜音模式也應該會響。" if alarm else "鎖定畫面看得到我嗎？",
                      "alarm" if alarm else "remind", url=wake_url() if alarm else None)
    await message.reply(("送出去了（%s），看看手機。" % "、".join(ok)) if ok else
                        "沒送出去……" + p.status_text(), mention_author=False)


# ---------------- 💗 按表情 ----------------
async def _react_later(message, emo):
    await asyncio.sleep(random.uniform(0.8, 4.0))     # 不要秒按，像看完才按
    try:
        await message.add_reaction(emo)
    except Exception as e:
        print(f"[表情] 按不上去（機器人要有「新增反應」權限）：{str(e)[:80]}")


# ---------------- 訊息處理 ----------------
@bot.event
async def on_message(message):
    global msgs_since_meme
    if message.author.bot:
        return
    # 🔒 預設只理 OWNER_ID 本人：別人的訊息不會被送去 AI（隱私＋Discord 開發者政策）。ALLOW_OTHERS=1 可以關掉這個限制
    if C.OWNER_ID and message.author.id != C.OWNER_ID and os.getenv("ALLOW_OTHERS", "0") != "1":
        return
    if service is not None and (not C.OWNER_ID or message.author.id == C.OWNER_ID):
        service.nudge.on_user()               # 你回她了（已讀不回的計時結束）
        woke = service.reminders.on_user_active()   # 鬧鐘正在響、你開口了＝醒了，自動關掉
        if woke:
            with contextlib.suppress(Exception):
                await message.channel.send(random.choice(["醒了就好。", "終於醒了？", "早啊，鬧鐘幫你關了。"]))
    content = message.content.replace(f"<@{bot.user.id}>", "").strip()

    if content in ("!推播", "!推播測試", "!鬧鐘測試") and (not C.OWNER_ID or message.author.id == C.OWNER_ID):
        await handle_push_cmd(message, content)
        return

    if content.startswith("!tts"):
        if C.OWNER_ID and message.author.id == C.OWNER_ID:
            await handle_tts_admin(message, content)
        return

    fed = await handle_feed(message, content)
    if fed is True:
        return
    if isinstance(fed, str):
        content = fed                           # 正常餵食：讓她知道給了什麼，照一般聊天回

    if await service.schedule.handle_discord(message, content, C.OWNER_ID):   # 丟 .xlsx 日程、!日程
        return

    if not content and not message.attachments:
        return
    if not content:
        content = "你看這張照片！"

    cid = message.channel.id
    uid = message.author.id
    remember_discord_channel(memory, cid)     # 讓網頁那邊也讀得到這個頻道剛聊的
    want_voice = "語音" in content or "說話" in content or "聲音" in content

    # ----- 特殊回應：文字和圖片合成同一則 -----
    if "白飯" in content and not isinstance(fed, str):     # 用 !餵 給的白飯已經算過了，讓她自己回
        hg = getattr(service, "hunger", None)
        if hg is not None and hg.on and hg.value() >= 92:   # 🍙 撐到吃不下：不吃
            text = random.choice(["……我真的吃不下了，你自己吃啦。", "不要了，再吃我會爆炸。", "放著，我等一下再吃……大概。"])
            sent = await message.reply(text, mention_author=False)
            memory.commit_exchange(cid, uid, content, text, message.id, sent.id)
            return
        try:
            _body_op("drug", "rice")            # 真的吃到：胰島素、瘦素上升，有點想睡
        except Exception as e:
            print(f"[身體] 白飯沒算進去：{str(e)[:80]}")
        text = "哼，算你識相！我要開動啦！🍚🍚🍚"
        sent = await message.reply(f"{text}\n{RICE_IMG}", mention_author=False)
        memory.commit_exchange(cid, uid, content, text, message.id, sent.id)
        return
    tease = persona_mod.TEASE or {}
    if tease.get("trigger") and tease.get("reply") and tease["trigger"] in content:
        text = persona_mod.fill(tease["reply"])       # persona/character.json 的 tease：固定回一句，不花 AI
        sent = await message.reply(text, mention_author=False)
        memory.commit_exchange(cid, uid, content, text, message.id, sent.id)
        return

    if await service.life.handle_discord(message, content, C.OWNER_ID):
        return
    if await service.news.handle_discord(message, content, C.OWNER_ID):
        return
    if await service.reminders.handle_discord(message, content, C.OWNER_ID):
        return
    if await service.bili.handle_discord(message, content, C.OWNER_ID):
        return
    if await service.rituals.handle_discord(message, content, C.OWNER_ID):   # !作息 !記得 !藥
        return
    if await service.bond.handle_discord(message, content, C.OWNER_ID):      # !好感度 !和好
        return
    if await service.lifelog.handle_discord(message, content, C.OWNER_ID):   # !習慣 !打卡 !睡眠 !週報
        return
    if await img_mod.handle_discord(message, content, memory, service, get_channel_safe):
        return

    if ("影片" in content or "視頻" in content) and os.getenv("VIDEO_SEARCH", "0") == "1" and os.getenv("YOUTUBE_API_KEY"):   # 預設關；開了也只走 YouTube 官方 API
        async with message.channel.typing():
            query = random.choice(["程式碼 搞笑", "AutoCAD 教學", "鯨魚 紀錄片", "貓咪 搞笑"])
            try:
                info = await asyncio.to_thread(search_video, query)
                entries = info.get("entries") or []
                text = (f"撈到這部：`{entries[0]['title']}`\n{entries[0]['url']}"
                        if entries else "撈不到啦，換個說法？")
            except Exception as e:
                print(f"影片搜尋失敗：{e}")
                text = "網路不給力，你自己去 YT 搜啦。"
        sent = await message.reply(text, mention_author=False)
        memory.commit_exchange(cid, uid, content, text, message.id, sent.id)
        return

    if ("梗圖" in content or "meme" in content.lower()) and os.getenv("REDDIT_MEMES", "0") == "1" and os.getenv("REDDIT_CLIENT_ID"):   # 預設關；只走 Reddit 官方 API
        async with message.channel.typing():
            meme_url, meme_title = await fetch_meme()
            comment = None
            if meme_url:
                comment = await service.quick(
                    f"這張梗圖標題是：'{meme_title}'。用你平常的語氣簡短點評一句，不要動作描寫。",
                    max_tokens=150, include_events=False)
        if meme_url:
            src = meme_title.rsplit("來源：", 1)[-1].rstrip("）") if "來源：" in meme_title else ""
            text = (f"{comment}\n{meme_url}" if comment else meme_url) + (f"\n來源：<{src}>" if src else "")
            record = (comment or "") + f"\n[你剛傳了一張網路梗圖：{meme_title}]"
        else:
            text = record = "撈不到梗圖啦！"
        sent = await message.reply(text, mention_author=False)
        memory.commit_exchange(cid, uid, content, record.strip(), message.id, sent.id)
        return

    # ----- 一般對話 -----
    image, att_url, att_mime = None, None, None
    if message.attachments:
        att = message.attachments[0]
        if att.content_type and "image" in att.content_type:
            image = await download_image(att.url, att.content_type)
            if image is None:
                await message.reply("欸，那張圖我看不到，再傳一次啦。", mention_author=False)
                return
            att_url, att_mime = att.url, att.content_type

    # 先寫入待處理佇列：就算之後全部 AI 都故障，這則訊息也不會遺失
    pid = service.enqueue(cid, uid, message.id, content, att_url, att_mime)
    if pid is None:
        return

    # 💗 有時候先在你的訊息上按個表情（像她看到了），不花 AI
    if not C.OWNER_ID or uid == C.OWNER_ID:
        reactor.service = service
        emo = reactor.pick(message.content, has_image=image is not None)
        if emo:
            t = asyncio.create_task(_react_later(message, emo))
            _bg_tasks.add(t)
            t.add_done_callback(_bg_tasks.discard)

    msgs_since_meme += 1
    # 貼圖：冷卻過後有 STICKER_FREQ% 的機會給她看貼圖清單（每張都有說明），對得上就會傳
    meme_allowed = sticker_gate.tick()
    meme_section = sticker_gate.wrap(web_media.meme_section(memory, content)) if meme_allowed else ""
    meme_allowed = bool(meme_section)

    async with message.channel.typing():
        ans = await service.answer(pid, image=image, meme_section=meme_section)
    if ans is None:
        await message.reply(random.choice(BUSY_LINES), mention_author=False)
        return

    repo_meme = web_media.pick_repo(ans.meme_key) if meme_allowed and ans.meme_key else None
    meme = None
    if meme_allowed and ans.meme_key and not repo_meme:
        with contextlib.suppress(Exception):
            meme = memes_mod.pick(ans.meme_key)
    gen_meme = (img_mod.meme_pick(memory, ans.meme_key, random_ok=False)
                if meme_allowed and ans.meme_key and not meme and not repo_meme else None)

    sent = []
    try:
        if ans.text:
            sent = await send_like_human(message.channel, ans.text, reply_to=message)
    except Exception as e:
        print(f"回覆發送失敗：{str(e)[:120]}")
        service.abort(ans)
        return
    service.commit(ans, bot_message_id=sent[0].id if sent else None)
    if ans.text and re.search(r"[？?]\s*\S{0,3}$", ans.text.strip()) and \
            (not C.OWNER_ID or message.author.id == C.OWNER_ID):
        service.nudge.mark_sent("asked", ans.text)      # 她問你問題，你不回 → 也算已讀不回

    if want_voice and ans.text:
        await send_voice_file(message.channel, ans.text)

    if repo_meme:
        await asyncio.sleep(random.uniform(0.5, 1.2))
        if await send_repo_sticker(message.channel, repo_meme):
            msgs_since_meme = 0
            sticker_gate.sent()
            memory.add_message(cid, "assistant", f"[你剛傳了一張貼圖：{repo_meme['caption']}]")
    elif meme:
        await asyncio.sleep(random.uniform(0.5, 1.2))
        if await memes_mod.send_meme(message.channel, meme):
            msgs_since_meme = 0
            sticker_gate.sent()
            memory.add_message(cid, "assistant",
                               f"[你剛傳了一張表情包：{meme.get('description', meme['id'])}]")
    elif gen_meme:
        await asyncio.sleep(random.uniform(0.5, 1.2))
        if await img_mod.send_gen_meme(get_channel_safe, message.channel, gen_meme, memory):
            msgs_since_meme = 0
            sticker_gate.sent()
            memory.add_message(cid, "assistant", f"[你剛傳了一張自己做的梗圖：{gen_meme.get('caption', '')}]")


# ---------------- 主程式 ----------------
async def final_backup():
    """收到關機訊號（Render 重新部署／重啟）時，最後備份一次，減少資料遺失。"""
    if memory is None or not bot.is_ready() or not memory.take_dirty():
        return
    ch = await get_channel_safe(C.BACKUP_CHANNEL_ID)
    if not ch:
        return
    try:
        await asyncio.wait_for(backup_mod.upload_backup(ch, memory, bot.user.id), timeout=20)
        print("關機前已完成備份")
    except Exception as e:
        print(f"關機前備份失敗：{str(e)[:100]}")


# ---------------- 登入被 Discord 擋（429）時：等一下再試，不要整個關掉 ----------------
LOGIN_RETRY_FIRST = 60          # 第一次等 60 秒
LOGIN_RETRY_MAX = 30 * 60       # 最多等 30 分鐘一次
LOGIN_RETRY_AFTER_CAP = 2 * 3600   # Discord 說要等更久的話照它說的，最多 2 小時


def _login_retry_after(e):
    """Discord 有說要等幾秒（Retry-After）就照它；沒說回傳 None。"""
    headers = getattr(getattr(e, "response", None), "headers", None) or {}
    v = headers.get("Retry-After")
    if v:
        with contextlib.suppress(ValueError):
            return float(v)
    return None


def _is_temporary_login_error(e):
    """429（太多請求／暫時封鎖）、Cloudflare 擋、Discord 自己掛掉、網路斷 → 等一下再試。
    Token 錯（401）不算，那個等也沒用。"""
    if isinstance(e, discord.LoginFailure):
        return False
    if isinstance(e, discord.HTTPException):
        return e.status == 429 or e.status >= 500
    return isinstance(e, (aiohttp.ClientError, asyncio.TimeoutError, OSError))


async def _reset_discord_http():
    """登入失敗後把連線關乾淨，下次重試用新的連線（避免 Unclosed connector）。"""
    with contextlib.suppress(Exception):
        await bot.http.close()
    bot.http.connector = discord.utils.MISSING


async def run_bot_with_retry(token):
    """原本：登入被 429 擋 → 程式結束 → Render 馬上重開 → 又被擋，一直循環（越撞封越久）。
    現在：被擋就留著網頁伺服器，自己慢慢等（60 秒 → 2 分 → 4 分 … 最多 30 分）再試。
    「我醒了」和備份只在第一次真的登入成功時跑（on_ready 本來就有 started_once 擋著）。"""
    wait = LOGIN_RETRY_FIRST
    tries = 0
    while True:
        try:
            await bot.start(token)
            return                       # 正常關機
        except asyncio.CancelledError:
            raise
        except Exception as e:
            if bot.is_ready() or not _is_temporary_login_error(e):
                raise                    # 已經登入過才出錯、或 token 錯：照舊結束
            tries += 1
            await _reset_discord_http()
            ra = _login_retry_after(e)
            if ra is not None and ra > 0:
                delay = min(ra + random.uniform(1, 10), LOGIN_RETRY_AFTER_CAP)
            else:
                delay = wait + random.uniform(0, wait * 0.2)
                wait = min(wait * 2, LOGIN_RETRY_MAX)
            status = getattr(e, "status", type(e).__name__)
            print(f"⚠️ Discord 登入被擋（{status}），第 {tries} 次。網頁照常開著，"
                  f"{int(delay // 60)} 分 {int(delay % 60)} 秒後自己再試。不用重新部署。")
            await asyncio.sleep(delay)


async def main():
    global memory, service, chat_router, diary_router

    if not C.DISCORD_TOKEN:
        print("錯誤：找不到 DISCORD_TOKEN！")
        raise SystemExit(1)
    if not C.TARGET_CHANNEL_ID:
        print("錯誤：沒設定 TARGET_CHANNEL_ID（她聊天的 Discord 頻道 ID），見 docs/02_從零部署.md")
        raise SystemExit(1)
    if not has_any_provider():
        print("錯誤：至少要設定 GEMINI_API_KEY、GROQ_API_KEY、OPENROUTER_API_KEY、"
              "MISTRAL_API_KEY、NVIDIA_API_KEY 其中一個！")
        raise SystemExit(1)
    persona = persona_mod.persona_text()        # 人設：persona/persona.txt（換人設看 docs/04）
    print(f"角色：{persona_mod.NAME}（{persona_mod.TITLE}）　使用者：{persona_mod.USER}")

    memory = MemoryManager(C.DB_PATH)
    chat_router, diary_router = build_routers()
    service = ChatService(memory, chat_router, persona)
    service.fish = fish_cloud.FishCloud(memory, lambda: pet_ready)   # 還原備份完成後才會讀寫
    service.body = body_cloud.BodyCloud(service, memory, lambda: pet_ready)
    service.life = life.LifeCloud(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.news = news.NewsCloud(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.reminders = reminders.Reminders(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.schedule = schedule.Schedule(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.bili = bili.BiliDiary(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.nudge = nudge.Nudge(service, memory, lambda: pet_ready, C.OWNER_NAME)
    service.games = games.Games(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.rituals = rituals.Rituals(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.bond = bond.Bond(service, memory, lambda: pet_ready, C.OWNER_NAME)
    service.ledger = ledger.Ledger(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.album = album.Album(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.widget = widget.Widget(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID, C.OWNER_NAME)
    service.hunger = hunger.Hunger(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.location = location_mod.Location(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.care = care.Care(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.lifelog = lifelog.LifeLog(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.journal = journal.Journal(service, memory, lambda: pet_ready, C.OWNER_NAME, diary_router)
    service.together = together.Together(service, memory, lambda: pet_ready, C.OWNER_NAME, C.TARGET_CHANNEL_ID)
    service.usage = datakit.Usage(service, memory, lambda: pet_ready, C.TARGET_CHANNEL_ID)
    service.usage.wrap(chat_router, "chat")   # 📊 每次叫 AI 都記一筆（不改 ai_router.py）
    service.usage.wrap(diary_router, "diary")
    service.push = push_mod.Push(getattr(C, "BOT_NAME", None) or os.getenv("BOT_NAME") or f"{_PN}")
    print("手機推播：", service.push.channels() or "沒設定（加 BARK_KEY 就有）")
    print("AI 服務商（對話）：", [(p.name, p.models) for p in chat_router.providers])
    print("AI 服務商（日記）：", [(p.name, p.models) for p in diary_router.providers])
    if not diary_router.available():
        print("⚠️ 日記沒有可用的服務商（預設只走 Gemini 和 Groq），日記功能暫時無法運作。"
              "可設定 DIARY_PROVIDER_ORDER 指定別的服務商。")

    asyncio.create_task(start_web_server())

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)

    bot_task = asyncio.create_task(run_bot_with_retry(C.DISCORD_TOKEN))
    stop_task = asyncio.create_task(stop.wait())
    done, _ = await asyncio.wait({bot_task, stop_task}, return_when=asyncio.FIRST_COMPLETED)
    if stop_task in done:
        await final_backup()
        await bot.close()
        if not bot_task.done():
            bot_task.cancel()           # 還在等 Discord 解封的話，直接停掉等待
        with contextlib.suppress(BaseException):
            await bot_task
    else:
        stop_task.cancel()
        try:
            bot_task.result()
        finally:
            with contextlib.suppress(Exception):
                await bot.close()       # 關乾淨，不會再出現 Unclosed connector


if __name__ == "__main__":
    asyncio.run(main())