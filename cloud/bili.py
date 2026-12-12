# -*- coding: utf-8 -*-
"""
B 站觀影日記（合規版）  bili.py

為什麼改成這樣：
  《哔哩哔哩用户使用协议》禁止「未經事先書面許可，用自動化程式、爬蟲、腳本取得服務、內容或數據」，
  也只承認官方管道取得的服務。原本的版本會「自己登入你的帳號、自己搜尋、讀字幕、自己發動態」，
  這幾件事都屬於自動化存取，就算只是看不發，也一樣違反條款，帳號可能被封。

  所以這個版本：
  * 程式 **完全不連 B 站**（不呼叫任何 api.bilibili.com，不用 cookie，不登入，不發動態）。
  * 影片是「你自己用 B 站官方 App／網頁看」，看完把 BV 號＋你想讓她知道的內容（標題、簡介、
    你自己的心得，或你自己打的重點）丟給她。她只根據你給的文字回話，沒給的內容她不會假裝看過。
  * 晚上她把今天你分享給她的影片整理成一篇「觀影日記」，只傳到 Discord／手機網頁給你看。
  * 網頁上顯示的影片連結是 B 站官方的影片網址，要看請點過去用官方播放器看。

  台灣使用者不用登入 B 站、也不用跟 B 站的養魚／插件生態有任何關係，就能用這個功能。

入口：
  Discord   !B站看 BV1xxxxxxxxx 這部在講…（你自己打的標題／重點／心得）
            !B站日記     現在就把今天分享的影片寫成日記（只有主人能用）
            !B站狀態     今天分享了哪些、下一篇大概幾點
  手機/桌面 GET  /api/bili、/pet/bili         看今天和以前的日記
            POST /api/bili  {"bvid":"BV…","note":"…"}   從手機分享一部給她

環境變數：
  BILI=1             0＝整個關掉
  BILI_WINDOW=21-23  幾點到幾點之間寫當天的日記（台灣時間）；當天沒分享影片就不寫
  BILI_CHANNEL_ID=   日記要傳到哪個 Discord 頻道（不填＝TARGET_CHANNEL_ID）
"""
import asyncio
import hmac
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

try:
    from persona import NAME as _PN, USER as _PU, DESC as _PD
except Exception:                                      # 單獨測試時
    _PN, _PU, _PD = "她", "主人", ""

KV_DAY = "bili_day"
KV_LOG = "bili_log"
KV_QUEUE = "bili_queue"
TW = timezone(timedelta(hours=8))
MAX_NOTE = 1200
MAX_POST = 900
BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")


def _env(k, d):
    v = os.getenv(k)
    return d if v is None or not str(v).strip() else str(v).strip()


def _on(v):
    return str(v).strip().lower() not in ("0", "false", "off", "no")


def _in_quiet(h):
    try:
        import life
        return life._in_quiet(h)
    except Exception:
        return 0 <= h < 8


def _json_from(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.S)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def find_bvid(text):
    m = BV_RE.search(text or "")
    return m.group(1) if m else None


def video_url(bvid):
    """B 站官方影片頁網址（只是連結，程式不會去打開它）。"""
    return "https://www.bilibili.com/video/%s" % bvid


class BiliDiary:
    """service.bili = BiliDiary(service, memory, ready, channel_id, owner_name)。"""

    def __init__(self, service, memory, ready, channel_id=None, owner_name=_PU):
        self.service = service
        self.memory = memory
        self.ready = ready
        self.channel_id = channel_id
        self.owner_name = owner_name or _PU
        self.on = _on(_env("BILI", "1"))
        self.deliver = None
        self._lock = asyncio.Lock()
        self._last_force = 0.0

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return v if v is not None else default
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    @staticmethod
    def now():
        return datetime.now(TW)

    def today(self):
        date = self.now().strftime("%Y-%m-%d")
        d = self._get(KV_DAY, None)
        if not isinstance(d, dict) or d.get("date") != date:
            m = re.match(r"^\s*(\d+)\s*-\s*(\d+)\s*$", _env("BILI_WINDOW", "21-23"))
            lo, hi = (int(m.group(1)) % 24, int(m.group(2)) % 24 or 24) if m else (21, 23)
            if hi <= lo:
                lo, hi = 21, 23
            x = random.randrange(lo * 60, hi * 60)
            d = {"date": date, "at": "%02d:%02d" % (x // 60, x % 60), "status": "", "items": []}
            self._set(KV_DAY, d)
        return d

    # ---------- AI ----------
    async def _ask(self, prompt, max_tokens):
        from ai_router import ChatRequest
        system = ("你是「%s」，%s。主人叫%s。主人會把他自己在 B 站官方 App 看的影片分享給你，"
                  "你只知道他告訴你的內容，沒告訴你的不要編。只回 JSON，不要其他字。" % (_PN, _PD, self.owner_name))
        res = await self.service.router.generate(ChatRequest(
            system, [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.85))
        return _json_from(res.text) or {}

    # ---------- 你分享一部 ----------
    async def share(self, bvid, note):
        note = re.sub(r"https?://\S+", "", note or "").replace(bvid, "").strip()[:MAX_NOTE]
        q = [x for x in self._get(KV_QUEUE, []) if x["bvid"] != bvid]
        q.append({"bvid": bvid, "note": note, "at": self.now().strftime("%Y-%m-%d %H:%M")})
        self._set(KV_QUEUE, q[-8:])
        if not note:
            return ("收到 %s，可是你沒跟我說它在演什麼耶，我又不能自己點開。"
                    "跟我講一下標題或重點嘛，晚上的日記才寫得出來。" % bvid)
        say = ""
        try:
            got = await self._ask(("%s分享了一部 B 站影片給你（%s），他說：\n%s\n\n用你平常傳訊息的口氣回他一兩句"
                                   "（60 字內），只能根據他說的內容回，不要 emoji 和 markdown。"
                                   '格式：{"say":"..."}') % (self.owner_name, bvid, note), 200)
            say = str(got.get("say") or "").strip()
        except Exception as e:
            print("[B站] 回話失敗：%s" % str(e)[:100])
        return (say or "收到，我記下來了。") + "（今晚的觀影日記會寫到它）"

    # ---------- 寫日記 ----------
    async def write_diary(self, force=False):
        async with self._lock:
            queue = [x for x in self._get(KV_QUEUE, []) if x.get("note")]
            if not queue:
                return None
            blocks = "\n\n".join("【第 %d 部】%s\n主人說：%s" % (i, q["bvid"], q["note"]) for i, q in enumerate(queue))
            recent = "；".join(x.get("gist", "") for x in self._get(KV_LOG, [])[-3:]) or "（還沒寫過）"
            prompt = ("今天是 %s。主人今天分享給你這些 B 站影片：\n\n%s\n\n最近幾篇寫過：%s（不要重複）。\n"
                      "寫一篇只給主人看的「觀影日記」：第一人稱、你的口氣、120～280 字、繁體中文。"
                      "只能寫主人說過的內容，再加你的感想或吐槽；不要假裝你自己點開看過。"
                      "不要 markdown、網址、hashtag，最多 2 個 emoji。\n"
                      '格式：{"diary":"…","gist":"30 字內摘要"}') % (self.now().strftime("%m/%d"), blocks, recent)
            try:
                got = await self._ask(prompt, 700)
            except Exception as e:
                print("[B站] 寫日記失敗：%s" % str(e)[:100])
                return None
            diary = re.sub(r"https?://\S+", "", str(got.get("diary") or "")).strip()
            if len(diary) < 30:
                return None
            item = {"date": self.now().strftime("%Y-%m-%d"), "at": self.now().strftime("%H:%M"),
                    "diary": diary[:MAX_POST], "gist": str(got.get("gist") or "看了主人分享的影片")[:60],
                    "videos": [{"bvid": q["bvid"], "note": q["note"][:80], "url": video_url(q["bvid"])} for q in queue]}
            d = self.today()
            d["items"].append(item)
            d["status"] = "sent"
            self._set(KV_DAY, d)
            log = self._get(KV_LOG, [])
            log.append(item)
            self._set(KV_LOG, log[-30:])
            self._set(KV_QUEUE, [])
        self._remember(item)
        if self.deliver is not None and not force:
            try:
                await self.deliver(self.format(item), item)
            except Exception as e:
                print("[B站] 傳到 Discord 失敗：%s" % str(e)[:120])
        return item

    @staticmethod
    def format(item):
        vids = "\n".join("・%s <%s>" % (v.get("note") or v["bvid"], v["url"]) for v in item.get("videos") or [])
        return "📺 今天的觀影日記\n\n%s\n\n你分享的影片（點連結用 B 站官方播放器看）：\n%s" % (item["diary"], vids)

    def _remember(self, item):
        try:
            self.memory.add_message(self.channel_id, "assistant",
                                    "[你把主人今天分享的 B 站影片寫成觀影日記：%s]" % item["diary"][:300])
        except Exception as e:
            print("[B站] 寫聊天紀錄失敗：%s" % str(e)[:100])
        try:
            f = self.service.fish.get() if getattr(self.service, "fish", None) else None
            if f is not None:
                f.remember(("%s 主人分享 B 站影片給我：%s" % (item["date"][5:], item["gist"]))[:190],
                           importance=0.25, source="B站觀影日記")
        except Exception as e:
            print("[B站] 寫進星圖失敗：%s" % str(e)[:100])

    # ---------- 每 5 分鐘 ----------
    async def tick(self):
        if not self.on or not self.ready():
            return
        d = self.today()
        hm = self.now().strftime("%H:%M")
        if d.get("status") or hm < d["at"] or _in_quiet(self.now().hour):
            return
        d["status"] = "done"
        self._set(KV_DAY, d)
        await self.write_diary()

    # ---------- 聊天時記得 ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        log = self._get(KV_LOG, [])[-3:]
        q = self._get(KV_QUEUE, [])
        parts = []
        if log:
            parts.append("【你最近寫的觀影日記】" + "；".join("%s：%s" % (x["date"][5:], x["gist"]) for x in log))
        if q:
            parts.append("【主人今天分享、還沒寫進日記的 B 站影片】" + "；".join((x["note"] or x["bvid"])[:40] for x in q))
        if parts:
            parts.append("這些影片你只知道主人告訴你的內容，聊到時不要編細節。")
        return "\n".join(parts)

    def install(self):
        if not self.on:
            return
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception:
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

    def snapshot(self):
        d = self.today()
        log = self._get(KV_LOG, [])
        older = [x for x in log if x.get("date") != d["date"]][-10:]
        return {"date": d["date"], "today": d["items"], "older": list(reversed(older)),
                "next_at": None if d.get("status") else d["at"], "queue": self._get(KV_QUEUE, []),
                "mode": "share-only", "note": "程式不連 B 站；影片請用 B 站官方 App／網頁觀看"}

    def status_text(self):
        d = self.today()
        q = self._get(KV_QUEUE, [])
        lines = ["B 站觀影日記（分享模式：我不會自己上 B 站，只看你告訴我的）",
                 "今天分享了 %d 部%s" % (len(q), "：" + "、".join((x["note"] or x["bvid"])[:16] for x in q) if q else ""),
                 "今天的日記：%s" % ("寫好了" if d["items"] else ("大概 %s 寫" % d["at"] if q else "今天還沒分享，不寫"))]
        return "\n".join(lines)

    # ---------- Discord ----------
    async def handle_discord(self, message, content, owner_id=None):
        t = (content or "").strip()
        if not self.on or not t:
            return False
        low = t.lower()
        if not (low.startswith("!b站") or low.startswith("/b站")):
            return False
        cmd = t[3:].strip()
        if owner_id and message.author.id != owner_id:
            return True
        if not self.ready():
            await message.reply("我還沒醒。", mention_author=False)
            return True
        if cmd.startswith("狀態"):
            await message.reply(self.status_text()[:1900], mention_author=False)
            return True
        if cmd.startswith("日記"):
            if time.time() - self._last_force < 1800:
                await message.reply("剛寫完，手很痠，半小時後再說。", mention_author=False)
                return True
            self._last_force = time.time()
            async with message.channel.typing():
                item = await self.write_diary(force=True)
            await message.reply(self.format(item)[:1900] if item else "今天你還沒分享影片給我（要附上內容喔），寫不出來啦。",
                                mention_author=False)
            return True
        if cmd.startswith("看"):
            bvid = find_bvid(cmd)
            if not bvid:
                await message.reply("給我 BV 號，後面接你想跟我說的內容，像 `!B站看 BV1xx411c7mD 在講鯨魚怎麼睡覺`。",
                                    mention_author=False)
                return True
            async with message.channel.typing():
                say = await self.share(bvid, cmd[1:])
            await message.reply(say[:1900], mention_author=False)
            return True
        await message.reply("B 站指令：`!B站看 BV號 你的心得`、`!B站日記`、`!B站狀態`", mention_author=False)
        return True


def register(app, bili):
    """GET /api/bili、/pet/bili；POST /api/bili 分享一部。"""
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok(request):
        t = _tok(request).encode()
        return any(len(x) >= 16 and hmac.compare_digest(t, x.encode()) for x in (web_token, pet_token))

    async def get_bili(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not bili.on:
            return web.json_response({"error": "B 站觀影日記關著（BILI=0）"}, status=503)
        if not bili.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        return web.json_response(bili.snapshot())

    async def post_bili(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not bili.on or not bili.ready():
            return web.json_response({"error": "not ready"}, status=503)
        try:
            body = await request.json()
        except Exception:
            body = {}
        bvid = find_bvid(str(body.get("bvid") or "") + " " + str(body.get("note") or ""))
        if not bvid:
            return web.json_response({"error": "需要 BV 號"}, status=400)
        say = await bili.share(bvid, str(body.get("note") or ""))
        return web.json_response({"ok": True, "say": say})

    app.router.add_get("/api/bili", get_bili)
    app.router.add_get("/pet/bili", get_bili)
    app.router.add_post("/api/bili", post_bili)
    print("B 站觀影日記入口已啟用：/api/bili、/pet/bili（分享模式，不連 B 站）")
