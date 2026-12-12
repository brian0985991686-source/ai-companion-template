# -*- coding: utf-8 -*-
"""
角色的一天（雲端）  life.py ── 像旅行青蛙：她會跑去世界各地，一天 24 格行程，換行程就傳自拍給使用者

  * 一天 = 台灣時間 0～23 點，一格一小時，一個行程可以佔好幾格（逛街 2 小時）。
  * 每天台灣 0 點（或那天第一次醒來）請 LLM 排當天行程；人在國外就照「當地時間」排，
    例如人在巴黎，台灣下午 3 點是當地早上 8 點，她會在吃早餐。
  * 一趟旅行 1～3 天，之後回家（台灣）或飛下一站。去過的地方記 15 個，不會一直重複。
  * 每換一個行程：寫進共享記憶（三邊的她都知道自己在幹嘛），在 Discord 對話頻道傳「一句話＋自拍」，
    手機網頁 🗺️ 面板看得到今天的時間軸和自拍縮圖。
  * 不打擾：台灣 LIFE_QUIET（預設 0～8 點）不傳；她睡覺的行程不畫圖。漏掉的行程不補傳，只傳「現在這一個」。
  * 畫圖用 image_gen.draw()（Cloudflare FLUX，跟 🎨 畫圖共用同一個每日上限 IMAGE_DAILY_LIMIT）。
    自拍一天最多 LIFE_SELFIES 張，而且一定留 LIFE_RESERVE 張給你手動叫她畫；不夠就只傳文字。
  * 全部存在 SQLite kv（life_trip／life_day／life_pics），跟著原本的備份一起走。縮圖只留今天的。

環境變數（都可以不設）：
  LIFE=0              整個關掉
  LIFE_SELFIES=10     一天最多幾張自拍
  LIFE_RESERVE=10     每日畫圖上限裡，留幾張給你手動畫
  LIFE_QUIET=0-8      台灣時間幾點到幾點不傳（左含右不含）
  LIFE_HOME_CHANCE=0.3  每趟旅行結束後回家待一天的機率
  LIFE_MENTION=0      傳自拍要不要 @你（1＝要）

入口：
  Discord   !行程（今天的時間軸）、!自拍（現在補一張，只有你能用）
  手機      GET /api/life、POST /api/life {"op":"selfie"}（WEB_ACCESS_TOKEN／記住這台裝置）
  桌面      GET /pet/life（Bearer PET_API_TOKEN）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import base64
import hmac
import io
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

KV_TRIP = "life_trip"
KV_DAY = "life_day"
KV_PICS = "life_pics"

TW = timezone(timedelta(hours=8))
HOME = {"country": "台灣", "city": "家裡", "en": "a cozy small apartment in Taipei, Taiwan",
        "tz": "Asia/Taipei", "offset": 8}

# LLM 掛掉時的備用目的地（時區用 IANA 名稱算當地時間，offset 是查不到時的備用）
FALLBACK_PLACES = [
    ("日本", "京都", "Kyoto, Japan", "Asia/Tokyo", 9), ("日本", "北海道小樽", "Otaru, Hokkaido, Japan", "Asia/Tokyo", 9),
    ("韓國", "釜山", "Busan, South Korea", "Asia/Seoul", 9), ("泰國", "清邁", "Chiang Mai, Thailand", "Asia/Bangkok", 7),
    ("越南", "會安", "Hoi An, Vietnam", "Asia/Ho_Chi_Minh", 7), ("新加坡", "新加坡", "Singapore", "Asia/Singapore", 8),
    ("印尼", "峇里島", "Bali, Indonesia", "Asia/Makassar", 8), ("澳洲", "雪梨", "Sydney, Australia", "Australia/Sydney", 11),
    ("紐西蘭", "皇后鎮", "Queenstown, New Zealand", "Pacific/Auckland", 13), ("法國", "巴黎", "Paris, France", "Europe/Paris", 1),
    ("義大利", "威尼斯", "Venice, Italy", "Europe/Rome", 1), ("西班牙", "巴塞隆納", "Barcelona, Spain", "Europe/Madrid", 1),
    ("英國", "愛丁堡", "Edinburgh, Scotland", "Europe/London", 0), ("冰島", "雷克雅維克", "Reykjavik, Iceland", "Atlantic/Reykjavik", 0),
    ("挪威", "特羅姆瑟", "Tromso, Norway", "Europe/Oslo", 1), ("希臘", "聖托里尼", "Santorini, Greece", "Europe/Athens", 2),
    ("土耳其", "伊斯坦堡", "Istanbul, Turkey", "Europe/Istanbul", 3), ("埃及", "開羅", "Cairo, Egypt", "Africa/Cairo", 2),
    ("摩洛哥", "馬拉喀什", "Marrakesh, Morocco", "Africa/Casablanca", 1), ("美國", "紐約", "New York City, USA", "America/New_York", -5),
    ("美國", "夏威夷", "Honolulu, Hawaii", "Pacific/Honolulu", -10), ("加拿大", "溫哥華", "Vancouver, Canada", "America/Vancouver", -8),
    ("墨西哥", "坎昆", "Cancun, Mexico", "America/Cancun", -5), ("秘魯", "庫斯科", "Cusco, Peru", "America/Lima", -5),
    ("阿根廷", "布宜諾斯艾利斯", "Buenos Aires, Argentina", "America/Argentina/Buenos_Aires", -3),
    ("南非", "開普敦", "Cape Town, South Africa", "Africa/Johannesburg", 2), ("印度", "齋浦爾", "Jaipur, India", "Asia/Kolkata", 5.5),
    ("蒙古", "烏蘭巴托", "Ulaanbaatar, Mongolia", "Asia/Ulaanbaatar", 8), ("馬爾地夫", "馬列", "Male, Maldives", "Indian/Maldives", 5),
    ("芬蘭", "羅瓦涅米", "Rovaniemi, Finland", "Europe/Helsinki", 2),
]

SAFE_EN = "family-friendly, fully clothed, no nudity, wholesome"


def _env(k, d):
    v = os.getenv(k)
    return d if v is None or not str(v).strip() else str(v).strip()


def _on(v):
    return str(v).strip().lower() not in ("0", "false", "off", "no")


def _quiet():
    m = re.match(r"^\s*(\d{1,2})\s*-\s*(\d{1,2})\s*$", _env("LIFE_QUIET", "0-8"))
    return (int(m.group(1)) % 24, int(m.group(2)) % 24) if m else (0, 8)


def _in_quiet(h):
    a, b = _quiet()
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


def _local(tz, offset, dt_utc):
    """台灣時間 dt → 當地時間。先用 IANA 時區（含夏令時間），不行就用 offset。"""
    try:
        from zoneinfo import ZoneInfo
        return dt_utc.astimezone(ZoneInfo(tz))
    except Exception:
        return dt_utc.astimezone(timezone(timedelta(hours=float(offset or 8))))


def _light(h):
    if 5 <= h < 7:
        return "soft dawn light"
    if 7 <= h < 16:
        return "bright daylight"
    if 16 <= h < 19:
        return "warm golden hour sunset light"
    return "night time, city lights and warm lamps"


def _json_from(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


class LifeCloud:
    """service.life = LifeCloud(service, memory, ready)。還原備份完成（ready()=True）前不讀不寫。"""

    def __init__(self, service, memory, ready, channel_id=None, owner_name=f"{_PU}"):
        self.service = service
        self.memory = memory
        self.ready = ready
        self.channel_id = channel_id
        self.owner_name = owner_name
        self.on = _on(_env("LIFE", "1"))
        self.deliver = None          # bot.py 接上：async deliver(text, image_bytes 或 None) → 訊息 id 或 None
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
        d = self._get(KV_DAY, None)
        return d if isinstance(d, dict) and d.get("date") == self.now().strftime("%Y-%m-%d") else None

    # ---------- 旅程 ----------
    async def _ask_json(self, system, prompt, max_tokens=1400):
        from ai_router import ChatRequest
        res = await self.service.router.generate(ChatRequest(
            system, [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.9))
        return _json_from(res.text)

    async def _new_trip(self, old):
        visited = list((old or {}).get("visited") or [])[-15:]
        home_chance = float(_env("LIFE_HOME_CHANCE", "0.3"))
        if old and old.get("city") != HOME["city"] and random.random() < home_chance:
            t = dict(HOME, days=1, day_no=1)
            t["visited"] = visited
            return t
        place = None
        try:
            got = await self._ask_json(
                "你幫一個喜歡到處旅行的角色挑下一個旅行地點。只回 JSON，不要其他字。",
                "挑一個世界上的城市或小鎮（任何國家都可以，冷門的也好，安全、適合觀光）。不要選這些：%s。\n"
                '格式：{"country":"國家（繁體中文）","city":"城市（繁體中文）","en":"City, Country（英文）",'
                '"tz":"IANA 時區，例如 Europe/Paris","offset":當地 UTC 時差數字,"days":1到3}'
                % ("、".join(visited) or "（還沒去過）"), max_tokens=200)
            if got and got.get("city") and got.get("en") and got.get("city") not in visited:
                place = {"country": str(got.get("country") or "")[:12], "city": str(got["city"])[:16],
                         "en": str(got["en"])[:80], "tz": str(got.get("tz") or "UTC")[:40],
                         "offset": float(got.get("offset") or 0), "days": int(got.get("days") or 2)}
        except Exception as e:
            print("[一天] 挑地點失敗，用備用清單：%s" % str(e)[:100])
        if place is None:
            pool = [p for p in FALLBACK_PLACES if p[1] not in visited] or FALLBACK_PLACES
            c = random.choice(pool)
            place = {"country": c[0], "city": c[1], "en": c[2], "tz": c[3], "offset": c[4],
                     "days": random.randint(1, 3)}
        place["days"] = max(1, min(3, int(place["days"])))
        place["day_no"] = 1
        place["visited"] = (visited + [place["city"]])[-15:]
        return place

    async def _trip_for_today(self, date):
        trip = self._get(KV_TRIP, None)
        if isinstance(trip, dict) and trip.get("date") == date:
            return trip
        if isinstance(trip, dict) and trip.get("day_no", 1) < trip.get("days", 1):
            trip["day_no"] += 1
            trip["moved"] = False
        else:
            trip = await self._new_trip(trip if isinstance(trip, dict) else None)
            trip["moved"] = True
        trip["date"] = date
        self._set(KV_TRIP, trip)
        return trip

    # ---------- 排行程 ----------
    def _alone(self):
        """她一個人旅行：使用者一直在台灣過自己的生活，不在她身邊。"""
        o = self.owner_name
        return ("重要：旅行是妳一個人去的。%s一直待在台灣過他自己的生活，沒有跟妳一起出國、也不在妳旁邊；"
                "不要說或想像他陪妳去、跟妳一起吃、一起逛、一起拍照、牽手同行，也不要約他現在一起做什麼。"
                "妳只分享妳自己看到、吃到、做的事，他只是在手機那頭收到妳的訊息。" % o)

    async def _plan(self, trip, date):
        base = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=TW)
        locs = [_local(trip["tz"], trip["offset"], base + timedelta(hours=h)) for h in range(24)]
        table = "\n".join("台灣 %02d 點 = 當地 %02d 點" % (h, locs[h].hour) for h in range(24))
        where = "在家（台灣）休息的一天" if trip["city"] == HOME["city"] else \
            "人在%s%s旅行，這趟第 %d 天（共 %d 天）" % (trip["country"], trip["city"], trip["day_no"], trip["days"])
        move = "今天剛抵達，要有搭飛機／交通移動的行程。" if trip.get("moved") and trip["city"] != HOME["city"] else ""
        if trip.get("day_no") == trip.get("days") and trip["city"] != HOME["city"]:
            move += "這是這趟最後一天，晚上可以收行李。"
        system = (f"你是「{_PN}」，{_PD}。你在排自己今天的生活行程。"
                  "全年齡、日常、健康：不要曖昧或色情、不要危險或違法的活動。"
                  f"行程裡只有妳自己，不要出現%s或任何同行的人（不要寫「和{_PU}」「陪{_PU}」「跟他」）。只回 JSON。" % self.owner_name)
        prompt = (
            "今天 %s，%s。%s\n下面是台灣時間對當地時間，行程要照『當地時間』合理安排（當地深夜要睡覺）：\n%s\n\n"
            "用台灣時間 0～23 點排滿 24 格，一個行程可以佔好幾格（例如逛街 2 小時）。總共 8～14 個行程，要有當地特色"
            "（在地美食、景點、市場、交通、天氣），睡覺可以一整段。\n"
            '格式：{"blocks":[{"start":台灣幾點開始,"hours":幾小時,"what":"做什麼（繁中 12 字內）",'
            '"place":"人在哪裡（繁中 8 字內，例如 家裡廚房、巷口麵店、海邊步道）",'
            '"en":"English scene for a selfie, under 25 words, include the specific place","sleep":true 或 false}]}'
        ) % (date, where, move, table)
        blocks = None
        try:
            got = await self._ask_json(system, prompt)
            blocks = self._clean_blocks((got or {}).get("blocks"))
        except Exception as e:
            print("[一天] 排行程失敗，用簡單版：%s" % str(e)[:100])
        if not blocks:
            blocks = self._fallback_blocks(trip, locs)
        for b in blocks:
            b["local"] = locs[b["start"]].strftime("%H:00")
        return blocks

    @staticmethod
    def _clean_blocks(raw):
        if not isinstance(raw, list):
            return None
        cells = [None] * 24
        for b in raw:
            try:
                s, n = int(b.get("start")), max(1, min(10, int(b.get("hours") or 1)))
            except Exception:
                continue
            if not 0 <= s < 24 or cells[s] is not None:
                continue
            item = {"start": s, "what": str(b.get("what") or "").strip()[:20],
                    "place": str(b.get("place") or "").strip()[:10],
                    "en": re.sub(r"\s+", " ", str(b.get("en") or "")).strip()[:200], "sleep": bool(b.get("sleep"))}
            if not item["what"]:
                continue
            for h in range(s, min(24, s + n)):
                if cells[h] is None:
                    cells[h] = item
        if sum(1 for c in cells if c) < 12:
            return None
        out, prev = [], None
        for h in range(24):
            c = cells[h] or prev or {"what": "發呆", "en": "relaxing", "sleep": False}
            if out and c is prev:
                out[-1]["hours"] += 1
            else:
                out.append({"start": h, "hours": 1, "what": c["what"], "en": c["en"] or c["what"],
                            "sleep": c["sleep"], "place": c.get("place", "")})
            prev = c
        return out if len(out) >= 3 else None

    @staticmethod
    def _fallback_blocks(trip, locs):
        home = trip["city"] == HOME["city"]
        acts = [(7, "吃早餐", "having breakfast at a local cafe"), (9, "在街上亂逛", "walking around the old streets"),
                (12, "吃在地午餐", "eating a local specialty lunch"), (14, "去有名的景點", "visiting a famous landmark"),
                (17, "看夕陽", "watching the sunset at a viewpoint"), (19, "吃晚餐", "having dinner at a local restaurant"),
                (21, "回住的地方", "back at the hotel room, relaxing")]
        if home:
            acts = [(8, "煮白飯當早餐", "eating a big bowl of white rice at home"), (10, "窩在家看海洋紀錄片", "watching an ocean documentary on the sofa"),
                    (13, "去超市買米", "shopping for rice at a supermarket"), (16, "在河堤散步", "walking along a riverside park"),
                    (19, "吃晚餐", "eating dinner at a night market"), (21, "在家整理照片", "sorting travel photos at home")]
        by_local = {}
        for h in range(24):
            by_local.setdefault(locs[h].hour, h)
        out, cur = [], None
        for h in range(24):
            lh = locs[h].hour
            pick = None
            if lh >= 23 or lh < 7:
                pick = ("睡覺", "sleeping", True)
            else:
                for a in acts:
                    if lh >= a[0]:
                        pick = (a[1], a[2], False)
            if pick != cur:
                out.append({"start": h, "hours": 1, "what": pick[0], "en": pick[1], "sleep": pick[2]})
                cur = pick
            else:
                out[-1]["hours"] += 1
        return out

    async def ensure_day(self):
        """拿今天的行程，沒有就排（同時只會排一次）。"""
        d = self.today()
        if d:
            return d
        async with self._lock:
            d = self.today()
            if d:
                return d
            date = self.now().strftime("%Y-%m-%d")
            old = self._get(KV_DAY, None)
            trip = await self._trip_for_today(date)
            blocks = await self._plan(trip, date)
            d = {"date": date, "country": trip["country"], "city": trip["city"], "en": trip["en"],
                 "tz": trip["tz"], "offset": trip["offset"], "day_no": trip.get("day_no", 1),
                 "days": trip.get("days", 1), "home": trip["city"] == HOME["city"], "blocks": blocks,
                 "selfies": 0}
            self._set(KV_DAY, d)
            self._set(KV_PICS, {"date": date, "items": {}})
            self._remember_yesterday(old)
            print("[一天] %s：%s%s，%d 個行程" % (date, d["country"], d["city"], len(blocks)))
            return d

    def _remember_yesterday(self, old):
        """昨天去了哪、做了什麼，寫一條進記憶星圖（會照遺忘曲線慢慢淡掉）。"""
        if not isinstance(old, dict) or not old.get("blocks"):
            return
        try:
            f = self.service.fish.get() if getattr(self.service, "fish", None) else None
            if f is None:
                return
            done = [b["what"] for b in old["blocks"] if b.get("status") in ("sent", "text", "quiet") and not b.get("sleep")]
            where = "在家" if old.get("home") else "在%s%s旅行" % (old.get("country", ""), old.get("city", ""))
            text = "%s 我%s：%s" % (old["date"][5:], where, "、".join(done[:6]) or "沒做什麼特別的")
            f.remember(text[:120], importance=0.35, source="一天生活")
        except Exception as e:
            print("[一天] 寫進星圖失敗：%s" % str(e)[:100])

    @staticmethod
    def block_at(d, hour):
        for b in d["blocks"]:
            if b["start"] <= hour < b["start"] + b["hours"]:
                return b
        return d["blocks"][-1]

    # ---------- 每 5 分鐘 ----------
    async def tick(self):
        if not self.on or not self.ready():
            return
        d = await self.ensure_day()
        h = self.now().hour
        b = self.block_at(d, h)
        if b.get("status"):
            return
        hook = getattr(self, "meal_hook", None)      # 🍙 hunger.py：還很飽就跳過這餐（改行程內容）
        if hook is not None:
            try:
                hook(d, b)
            except Exception as e:
                print("[一天] 飢餓判斷失敗：%s" % str(e)[:100])
        # 先標記再做事，就算畫圖失敗也不會一直重試同一格
        if b.get("sleep"):
            b["status"] = "sleep"
        elif _in_quiet(h):
            b["status"] = "quiet"
        else:
            b["status"] = "pending"
        self._set(KV_DAY, d)
        self._note(d, b)
        if b["status"] == "pending":
            await self._send(d, b)

    def _note(self, d, b):
        """寫進共享記憶（Discord、手機、桌面雲端模式的她都看得到）。"""
        try:
            where = "家裡" if d.get("home") else d["city"]
            self.memory.record_event("life_now", self.channel_id, None,
                                     "%s：%s" % (where, b["what"]), log_message=False)
        except Exception:
            pass

    def _quota_left(self):
        try:
            import image_gen as img
            if not img.enabled():
                return 0
            limit = int(os.getenv("IMAGE_DAILY_LIMIT", "40") or 40)
            c = json.loads(self.memory.kv_get(img.KV_COUNT, "{}") or "{}")
            used = int(c.get("n", 0)) if c.get("day") == img._today() else 0
            return limit - used
        except Exception:
            return 0

    def can_selfie(self, d):
        return (d.get("selfies", 0) < int(_env("LIFE_SELFIES", "10"))
                and self._quota_left() > int(_env("LIFE_RESERVE", "10")))

    async def _line(self, d, b, loc_h):
        where = "在家" if d.get("home") else "在%s%s" % (d["country"], d["city"])
        p = ("你現在%s，當地時間 %02d 點，正要「%s」。你傳一張自拍給%s，配一句話，20 字以內，"
             "像傳訊息那樣隨口說（可以分享、吐槽、炫耀或管他），不要動作描寫，不要 emoji，不要提到自拍這兩個字。"
             % (where, loc_h, b["what"], self.owner_name) + self._alone())
        try:
            t = await self.service.quick(p, max_tokens=80, include_events=False)
        except Exception:
            t = None
        return (t or "%s，%s。" % (where, b["what"])).strip()[:60]

    def _prompt(self, d, b, loc_h):
        try:
            import image_gen as img
            # 外觀統一讀 persona/look.txt（image_gen.load_look）；舊版 image_gen 沒有就用 SELF_EN
            me = img.load_look() if hasattr(img, "load_look") else img.SELF_EN
        except Exception:
            me = "anime girl"
        place = HOME["en"] if d.get("home") else d["en"]
        return ("%s, taking a selfie with a smartphone, upper body, looking at the camera, %s, in %s, %s, "
                "travel photo vibe, she is traveling alone, no other people next to her, "
                "anime illustration, same character design every time, %s"
                % (me, b["en"], place, _light(loc_h), SAFE_EN))

    async def _send(self, d, b, force=False):
        """畫自拍（額度夠的話）＋一句話，送出，存縮圖。回傳 (文字, 圖片 bytes 或 None)。"""
        loc = _local(d["tz"], d["offset"], self.now())
        line = await self._line(d, b, loc.hour)
        data = None
        if force or self.can_selfie(d):
            try:
                import image_gen as img
                data = await img.draw(self._prompt(d, b, loc.hour), "928x1664", self.memory)
                d["selfies"] = d.get("selfies", 0) + 1
            except Exception as e:
                print("[一天] 自拍畫不出來：%s" % str(e)[:120])
        b["line"] = line
        b["status"] = "sent" if data else "text"
        b["sent_at"] = self.now().strftime("%H:%M")
        d2 = self.today() or d
        for x in d2["blocks"]:
            if x["start"] == b["start"]:
                x.update(line=b["line"], status=b["status"], sent_at=b["sent_at"])
        d2["selfies"] = max(d2.get("selfies", 0), d.get("selfies", 0))
        self._set(KV_DAY, d2)
        if data:
            self._save_thumb(d2["date"], b["start"], data)
        try:
            self.memory.add_message(self.channel_id, "assistant",
                                    "%s\n[你傳了一張自拍給%s：%s，%s]" % (line, self.owner_name,
                                                                   "家裡" if d.get("home") else d["city"], b["what"]))
        except Exception as e:
            print("[一天] 寫聊天紀錄失敗：%s" % str(e)[:100])
        if self.deliver is not None:
            try:
                await self.deliver(line, data)
            except Exception as e:
                print("[一天] 送到 Discord 失敗：%s" % str(e)[:120])
        return line, data

    def _save_thumb(self, date, start, data):
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((512, 512))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=70)
            small = out.getvalue()
        except Exception:
            return
        pics = self._get(KV_PICS, {})
        if pics.get("date") != date:
            pics = {"date": date, "items": {}}
        pics["items"][str(start)] = base64.b64encode(small).decode("ascii")
        self._set(KV_PICS, pics)

    async def selfie_now(self):
        """你主動要一張（!自拍、手機按鈕）：10 分鐘一次，額度還是會檢查保留量。"""
        if not self.on or not self.ready():
            return "我還沒醒。", None
        if time.time() - self._last_force < 600:
            return "剛拍過了，等一下啦。", None
        d = await self.ensure_day()
        b = self.block_at(d, self.now().hour)
        if b.get("sleep"):
            return "我在睡覺，不要吵。", None
        if self._quota_left() <= int(_env("LIFE_RESERVE", "10")) // 2:
            return "今天拍太多了，手機沒電。", None
        self._last_force = time.time()
        b.setdefault("status", "pending")
        return await self._send(d, b, force=True)

    # ---------- 聊天時她知道自己在幹嘛 ----------
    def prompt_text(self):
        d = self.today() if self.ready() else None
        if not d:
            return ""
        h = self.now().hour
        b = self.block_at(d, h)
        loc = _local(d["tz"], d["offset"], self.now())
        before = [x["what"] for x in d["blocks"] if x["start"] + x["hours"] <= h and not x.get("sleep")][-3:]
        after = [x["what"] for x in d["blocks"] if x["start"] > h and not x.get("sleep")][:2]
        where = "今天待在家（台灣）" if d.get("home") else \
            "你人在%s%s旅行（第 %d/%d 天），當地時間 %d月%d日（星期%s）%s" % (
                d["country"], d["city"], d["day_no"], d["days"], loc.month, loc.day,
                "一二三四五六日"[loc.weekday()], loc.strftime("%H:%M"))
        s = "【你今天的生活】%s。現在：%s。" % (where, b["what"])
        if before:
            s += "稍早：%s。" % "、".join(before)
        if after:
            s += "等一下：%s。" % "、".join(after)
        if not d.get("home"):
            s += "你說的早晚、吃飯睡覺照當地時間，%s那邊照台灣時間。" % self.owner_name
        s += "%s問你在哪、在幹嘛就照這個說；平常不用硬提。" % self.owner_name
        if not d.get("home"):
            s += self._alone()
        return s

    def install(self):
        """把「今天的生活」接進系統提示（跟 body_cloud.install 一樣是包一層）。"""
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
        try:
            import memory as memory_mod
            memory_mod.EVENT_LABELS.setdefault("life_now", "你的行程換成了")
        except Exception:
            pass

    # ---------- 給面板 ----------
    def snapshot(self, with_pics=True):
        d = self.today()
        if not d:
            return None
        pics = self._get(KV_PICS, {}) if with_pics else {}
        items = pics.get("items", {}) if pics.get("date") == d["date"] else {}
        h = self.now().hour
        loc = _local(d["tz"], d["offset"], self.now())
        blocks = []
        for b in d["blocks"]:
            x = {k: b.get(k) for k in ("start", "hours", "what", "place", "local", "sleep", "status", "line", "sent_at")}
            x["now"] = b["start"] <= h < b["start"] + b["hours"]
            if str(b["start"]) in items:
                x["pic"] = "data:image/jpeg;base64," + items[str(b["start"])]
            blocks.append(x)
        return {"date": d["date"], "country": d["country"], "city": d["city"], "home": d.get("home", False),
                "day_no": d.get("day_no", 1), "days": d.get("days", 1), "local_now": loc.strftime("%H:%M"),
                "tw_now": self.now().strftime("%H:%M"), "selfies": d.get("selfies", 0),
                "selfie_max": int(_env("LIFE_SELFIES", "10")), "blocks": blocks}

    def timeline_text(self):
        s = self.snapshot(with_pics=False)
        if not s:
            return "我今天的行程還沒排好，等一下再問。"
        head = ("今天在家。" if s["home"] else "我在%s%s，第 %d/%d 天，這裡現在 %s。"
                % (s["country"], s["city"], s["day_no"], s["days"], s["local_now"]))
        rows = []
        for b in s["blocks"]:
            end = b["start"] + b["hours"]
            mark = "▶ " if b["now"] else ("📷 " if b.get("status") == "sent" else "")
            rows.append("%s%02d–%02d（當地 %s）%s" % (mark, b["start"], end, b.get("local") or "", b["what"]))
        return head + "\n```\n" + "\n".join(rows) + "\n```"

    # ---------- Discord ----------
    async def handle_discord(self, message, content, owner_id=None):
        """!行程、!自拍。處理了回 True。"""
        t = (content or "").strip()
        if not self.on or not t:
            return False
        if t in ("!行程", "/行程", "!今天", "今天行程", "妳今天的行程", "你今天的行程"):
            if self.ready():
                await self.ensure_day()
            await message.reply(self.timeline_text(), mention_author=False)
            return True
        if t in ("!自拍", "/自拍"):
            if owner_id and message.author.id != owner_id:
                return True
            keep = self.deliver
            self.deliver = None                   # 這次直接回在你的訊息底下
            try:
                text, data = await self.selfie_now()
            finally:
                self.deliver = keep
            import discord
            if data:
                await message.reply(text, file=discord.File(io.BytesIO(data), filename="wei_selfie.png"),
                                    mention_author=False)
            else:
                await message.reply(text, mention_author=False)
            return True
        return False


# ---------- HTTP 入口 ----------
def register(app, life):
    """GET/POST /api/life（手機：WEB_ACCESS_TOKEN／記住這台裝置的 cookie）、GET /pet/life（桌面：PET_API_TOKEN）。"""
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok_web(request):
        return len(web_token) >= 16 and hmac.compare_digest(_tok(request).encode(), web_token.encode())

    def ok_pet(request):
        return len(pet_token) >= 16 and hmac.compare_digest(_tok(request).encode(), pet_token.encode())

    async def get_life(request):
        if not (ok_web(request) or ok_pet(request)):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not life.on:
            return web.json_response({"error": "一天生活模組關著（LIFE=0）"}, status=503)
        if not life.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        try:
            await asyncio.wait_for(life.ensure_day(), timeout=60)
        except Exception as e:
            print("[一天] 排行程逾時：%s" % str(e)[:100])
        s = life.snapshot(with_pics=request.path.startswith("/api/"))
        return web.json_response(s if s else {"error": "行程還沒排好"}, status=200 if s else 503)

    async def post_life(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        if data.get("op") != "selfie":
            return web.json_response({"error": "bad op"}, status=400)
        text, img = await life.selfie_now()
        pic = None
        if img:
            mime = "image/png" if img[:4] == b"\x89PNG" else "image/jpeg"
            pic = "data:%s;base64,%s" % (mime, base64.b64encode(img).decode("ascii"))
        return web.json_response({"reply": text, "image": pic})

    app.router.add_get("/api/life", get_life)
    app.router.add_post("/api/life", post_life)
    app.router.add_get("/pet/life", get_life)
    print("一天生活入口已啟用：/api/life、/pet/life")
