"""
📍 我的位置＋☂️ 天氣穿搭  location.py

讓角色大概知道你在哪：
  * 手機網頁 ☰ →「我的位置」打開開關後，網頁開著時大約每 15 分鐘傳一次位置（關掉網頁就不傳）。
    也可以按「現在傳一次」。iPhone 捷徑也能在背景傳（見放置說明）。
  * 你可以把常去的地方存起來（學校、宿舍、家、打工…），她就會說「你在學校」，而不是一串地址。
  * 不在存過的地方時，只說到「新竹市東區」這種區的程度（OpenStreetMap 反查，座標先四捨五入到約 1 公里才送出去）。
  * 天氣：Open-Meteo（免費、不用金鑰），座標一樣先四捨五入到約 1 公里。30 分鐘內同一格不重查。

存什麼（都在資料庫 kv，會跟著原本的備份）：
  * 最後一次的位置，四捨五入到約 100 公尺；不存軌跡、不存歷史。
  * 上一個地點的名字（「剛從宿舍到學校」用）。
  * 你存的常去地點。
  隨時可以在同一個畫面按「清除位置紀錄」，或把開關關掉（關掉時伺服器也會一起清掉最後位置）。

給她的系統提示只多一行（大約 40～80 字），超過 3 小時沒更新就不放。

☂️ 早上天氣穿搭（rituals.py 早安那句會用到 morning_hint()）：
  照第一堂課的地點（課表「地點」欄跟你存的地點名字對得上就用那裡，不然用最後的位置／家）查今天的天氣，
  規則判斷要不要帶傘、穿外套（不花 AI），塞進早安那句讓她自然講。

🚶 出門提醒（☰ → 位置天氣 → 出門提醒，可以關、可以改提早幾分鐘）：
  每天日程上第一件事（例如第一堂課）前 30 分鐘算「出門時間」。網頁開著的話，到點前會自動抓一次位置；
  出門時間一到，她照第一堂課的地點查天氣，傳一句「該出門了，記得帶傘／穿外套」。
  有出門提醒的日子，早安那句就不重複講天氣；沒課的日子天氣還是放在早安。

Render 環境變數（都可以不加）：
  LOCATION=0            整個關掉
  WEATHER_LAT / WEATHER_LON   沒開位置時，早上天氣用這裡（例如學校的座標）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import os
import asyncio
import math
import re
import time
from datetime import datetime, timedelta, timezone

from ks_common import Store, env_on

TW = timezone(timedelta(hours=8))
KV = "owner_location"
KV_GEO = "owner_location_geo"          # 反查快取（約 1 公里一格）
# Nominatim 規定要能辨識、聯絡得到的 User-Agent：Render 設 GEO_USER_AGENT="我的陪伴bot/1.0 (你的email或倉庫網址)"
UA = os.getenv("GEO_USER_AGENT", "").strip() or "ai-companion-template/1.0 (personal hobby bot)"
STALE_H = 3                            # 超過幾小時沒更新就不告訴她

WMO = {
    0: "晴", 1: "大致晴", 2: "多雲", 3: "陰", 45: "有霧", 48: "有霧",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 56: "凍雨", 57: "凍雨",
    61: "小雨", 63: "下雨", 65: "大雨", 66: "凍雨", 67: "凍雨",
    71: "小雪", 73: "下雪", 75: "大雪", 77: "雪", 80: "陣雨", 81: "陣雨", 82: "大陣雨",
    85: "陣雪", 86: "陣雪", 95: "雷雨", 96: "雷雨", 99: "雷雨",
}
HOME_RE = re.compile(r"家|宿舍|租屋|住處|房間")


def _clip(s, n):
    s = re.sub(r"[\[\]【】<>{}\n\r]", "", str(s or "")).strip()
    return s[:n]


def dist_m(a_lat, a_lon, b_lat, b_lon):
    r = 6371000.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def fmt_dist(m):
    return "%d 公尺" % (round(m / 50) * 50) if m < 1000 else "%.1f 公里" % (m / 1000) if m < 20000 else "%d 公里" % round(m / 1000)


def wx_text(code):
    try:
        return WMO.get(int(code), "")
    except (TypeError, ValueError):
        return ""


def outfit_advice(day):
    """day = {"tmax","tmin","rain"(%),"code","rain_hours":[...]} → 一句建議（不花 AI）。"""
    if not day:
        return ""
    tips = []
    rain = day.get("rain") or 0
    hrs = day.get("rain_hours") or []
    if rain >= 50 or (day.get("code") or 0) >= 51:
        tips.append("會下雨，帶傘" + ("（%s左右機會最高）" % hrs[0] if hrs else ""))
    elif rain >= 30:
        tips.append("可能會下雨，包包放把折傘")
    tmin, tmax = day.get("tmin"), day.get("tmax")
    if tmin is not None:
        if tmin <= 12:
            tips.append("很冷，穿厚外套")
        elif tmin <= 16:
            tips.append("偏冷，穿外套")
        elif tmax is not None and tmax - tmin >= 8:
            tips.append("早晚溫差大，帶件薄外套")
    if tmax is not None and tmax >= 31:
        tips.append("很熱，多喝水、防曬")
    return "、".join(tips)


class Location:
    """service.location = Location(service, memory, ready, owner_name)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service, self.memory, self.ready, self.owner = service, memory, ready, owner_name
        self.channel_id = channel_id
        self.on = env_on("LOCATION")
        self.db = Store(memory)
        self._wx = {}                     # (lat2, lon2) -> (ts, data)
        self._geo_lock = asyncio.Lock()
        self.fetch_json = self._fetch_json   # 測試時可以換掉

    # ---------- 存取 ----------
    def state(self):
        s = self.db.get(KV, {})
        if not isinstance(s, dict):
            s = {}
        s.setdefault("enabled", False)
        s.setdefault("places", [])
        s.setdefault("depart", {"on": True, "lead": 30})
        return s

    def _save(self, s):
        s["places"] = s.get("places", [])[:20]
        self.db.set(KV, s)

    # ---------- 網路 ----------
    async def _fetch_json(self, url, params):
        import aiohttp
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),
                                         headers={"User-Agent": UA}) as sess:
            async with sess.get(url, params=params) as r:
                if r.status != 200:
                    raise RuntimeError("HTTP %d" % r.status)
                return await r.json(content_type=None)

    async def area_name(self, lat, lon):
        """反查成「某某市某某區」這種程度；約 1 公里一格快取。失敗回空字串。"""
        key = "%.2f,%.2f" % (lat, lon)
        cache = self.db.get(KV_GEO, {})
        if not isinstance(cache, dict):
            cache = {}
        if key in cache:
            return cache[key]
        async with self._geo_lock:                       # Nominatim 規定一秒最多一次
            try:
                j = await self.fetch_json("https://nominatim.openstreetmap.org/reverse", {
                    "format": "jsonv2", "lat": "%.2f" % lat, "lon": "%.2f" % lon, "zoom": "14",
                    "accept-language": "zh-TW"})
                a = (j or {}).get("address") or {}
                city = a.get("city") or a.get("county") or a.get("state") or ""
                dist = (a.get("city_district") or a.get("district") or a.get("town") or a.get("suburb")
                        or a.get("village") or "")
                name = _clip((city + dist) if dist not in city else city, 20) or _clip(
                    ((j or {}).get("display_name") or "").split(",")[0], 20)
            except Exception as e:
                print("[位置] 反查失敗：%s" % str(e)[:100])
                return ""
            await asyncio.sleep(1.1)
        if name:
            if len(cache) > 60:
                cache = dict(list(cache.items())[-40:])
            cache[key] = name
            self.db.set(KV_GEO, cache)
        return name

    async def weather(self, lat, lon):
        """現在天氣＋今天預報（30 分鐘快取）。回 {"now":{t,code,text}, "today":{tmax,tmin,rain,code,rain_hours}}"""
        key = (round(lat, 2), round(lon, 2))
        hit = self._wx.get(key)
        if hit and time.time() - hit[0] < 1800:
            return hit[1]
        try:
            j = await self.fetch_json("https://api.open-meteo.com/v1/forecast", {
                "latitude": "%.2f" % key[0], "longitude": "%.2f" % key[1],
                "current": "temperature_2m,weather_code,precipitation",
                "hourly": "precipitation_probability",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                "timezone": "Asia/Taipei", "forecast_days": "1"})
        except Exception as e:
            print("[位置] 天氣查詢失敗：%s" % str(e)[:100])
            return hit[1] if hit else None
        data = self.parse_weather(j)
        if data:
            self._wx[key] = (time.time(), data)
            if len(self._wx) > 30:
                self._wx.pop(next(iter(self._wx)))
        return data

    @staticmethod
    def parse_weather(j):
        if not isinstance(j, dict):
            return None
        out = {}
        cur = j.get("current") or {}
        if cur.get("temperature_2m") is not None:
            out["now"] = {"t": round(float(cur["temperature_2m"])), "code": cur.get("weather_code"),
                          "text": wx_text(cur.get("weather_code"))}
        d = j.get("daily") or {}
        try:
            out["today"] = {"tmax": round(float(d["temperature_2m_max"][0])),
                            "tmin": round(float(d["temperature_2m_min"][0])),
                            "rain": int(d.get("precipitation_probability_max", [0])[0] or 0),
                            "code": int(d.get("weather_code", [0])[0] or 0)}
            out["today"]["text"] = wx_text(out["today"]["code"])
        except (KeyError, IndexError, TypeError, ValueError):
            pass
        h = j.get("hourly") or {}
        try:
            hrs = []
            for t, p in zip(h.get("time") or [], h.get("precipitation_probability") or []):
                hh = int(t[11:13])
                if 7 <= hh <= 21 and (p or 0) >= 50:
                    hrs.append(("早上 %d 點" % hh) if hh < 12 else "中午" if hh == 12 else
                               ("下午 %d 點" % (hh - 12)) if hh < 18 else ("晚上 %d 點" % (hh - 12)))
            if "today" in out:
                out["today"]["rain_hours"] = hrs[:1]
        except (TypeError, ValueError):
            pass
        return out or None

    # ---------- 地點 ----------
    def match_place(self, lat, lon, acc=0, s=None):
        s = s or self.state()
        best = None
        for p in s.get("places", []):
            d = dist_m(lat, lon, p["lat"], p["lon"])
            if d <= max(p.get("r", 200), min(acc or 0, 400)) and (best is None or d < best[1]):
                best = (p, d)
        return best[0] if best else None

    def home_place(self, s=None):
        s = s or self.state()
        ps = s.get("places", [])
        return next((p for p in ps if p.get("home")), None) or next((p for p in ps if HOME_RE.search(p["name"])), None)

    def place_by_name(self, text, s=None):
        """課表的「地點」欄（例如「工三 316」）跟存過的地點對得上就回那個地點。"""
        s = s or self.state()
        t = str(text or "")
        if not t:
            return None
        for p in sorted(s.get("places", []), key=lambda x: -len(x["name"])):
            n = p["name"]
            if n and (n in t or t in n or any(k and k in t for k in p.get("alias", []))):
                return p
        return None

    # ---------- 收到位置 ----------
    async def update(self, lat, lon, acc=None, source="web"):
        s = self.state()
        if not s.get("enabled"):
            return {"ok": False, "error": "位置分享是關著的"}
        lat, lon = float(lat), float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return {"ok": False, "error": "座標不對"}
        acc = max(0, min(5000, int(float(acc or 0))))
        prev = s.get("last") or {}
        place = self.match_place(lat, lon, acc, s)
        pname = place["name"] if place else ""
        if prev.get("area") and dist_m(lat, lon, prev.get("lat", 0), prev.get("lon", 0)) < 800:
            area = prev["area"]                          # 沒走多遠：不用再反查
        else:
            area = await self.area_name(lat, lon)
        wx = await self.weather(lat, lon)
        now = time.time()
        last = {"lat": round(lat, 3), "lon": round(lon, 3), "acc": acc, "at": now, "place": pname,
                "area": area, "src": source}
        if wx and wx.get("now"):
            last["wx"] = wx["now"]
        moved_from = prev.get("place") or ""
        if prev and (prev.get("place") or "") != pname and (moved_from or pname):
            s["moved"] = {"from": moved_from or prev.get("area", ""), "to": pname or area, "at": now}
        s["last"] = last
        self._save(s)
        return {"ok": True, "last": self.public_last(s)}

    def set_enabled(self, on):
        s = self.state()
        s["enabled"] = bool(on)
        if not on:
            s.pop("last", None)
            s.pop("moved", None)
        self._save(s)

    def clear(self):
        s = self.state()
        s.pop("last", None)
        s.pop("moved", None)
        self._save(s)
        self.db.set(KV_GEO, {})

    def save_place(self, name, lat=None, lon=None, r=200, home=False):
        s = self.state()
        name = _clip(name, 12)
        if not name:
            return False, "地點要取個名字"
        if lat is None or lon is None:
            last = s.get("last")
            if not last:
                return False, "還不知道你現在在哪，先按「現在傳一次」"
            lat, lon = last["lat"], last["lon"]
        r = max(80, min(1500, int(float(r or 200))))
        ps = [p for p in s.get("places", []) if p["name"] != name]
        if home:
            for p in ps:
                p["home"] = False
        ps.append({"name": name, "lat": round(float(lat), 4), "lon": round(float(lon), 4), "r": r, "home": bool(home)})
        s["places"] = ps
        if s.get("last") and dist_m(s["last"]["lat"], s["last"]["lon"], lat, lon) <= r:
            s["last"]["place"] = name
        self._save(s)
        return True, "存好了：%s" % name

    def del_place(self, name):
        s = self.state()
        s["places"] = [p for p in s.get("places", []) if p["name"] != name]
        self._save(s)

    def public_last(self, s=None):
        s = s or self.state()
        last = s.get("last")
        if not last:
            return None
        out = {k: last.get(k) for k in ("place", "area", "at", "acc", "wx")}
        home = self.home_place(s)
        if home and last.get("place") != home["name"]:
            out["from_home"] = fmt_dist(dist_m(last["lat"], last["lon"], home["lat"], home["lon"]))
        return out

    # ---------- 🚶 出門提醒 ----------
    def depart_today(self, now=None):
        """今天的出門時間：日程第一件事前 N 分鐘。沒開、沒日程、已經過了很久 → None。
        回 {"at": datetime, "first": {...}, "lead": N}"""
        if not self.on:
            return None
        d = self.state().get("depart") or {}
        if not d.get("on", True):
            return None
        rit = getattr(self.service, "rituals", None)
        if rit is None:
            return None
        now = now or datetime.now(TW)
        try:
            first = rit.plan(now.date()).get("first")
            hh, mm = map(int, first["start"].split(":"))
        except Exception:
            return None
        lead = max(5, min(120, int(d.get("lead") or 30)))
        start = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return {"at": start - timedelta(minutes=lead), "first": first, "lead": lead}

    def set_depart(self, on=None, lead=None):
        s = self.state()
        d = s["depart"]
        if on is not None:
            d["on"] = bool(on)
        if lead is not None:
            d["lead"] = max(5, min(120, int(float(lead))))
        self._save(s)

    async def depart_tick(self):
        if not self.on or not self.ready():
            return
        now = datetime.now(TW)
        dp = self.depart_today(now)
        if not dp or not (dp["at"] <= now < dp["at"] + timedelta(minutes=30)):
            return
        s = self.state()
        today = now.strftime("%Y-%m-%d")
        if s.get("depart_sent") == today:
            return
        last = s.get("last") if s.get("enabled") else None
        fresh = bool(last) and time.time() - float(last.get("at") or 0) < 15 * 60
        if not fresh and now < dp["at"] + timedelta(minutes=5):
            return                                       # 給網頁／捷徑 5 分鐘抓一次位置
        s["depart_sent"] = today
        self._save(s)
        first = dp["first"]
        wx = await self.morning_hint(first)
        where = ""
        if fresh:
            pl = last.get("place") or ""
            home = self.home_place(s)
            cls = self.place_by_name(first.get("where") or first.get("what"), s)
            if cls and pl == cls["name"]:
                where = "他已經在%s了" % pl
            elif home and pl == home["name"]:
                where = "他現在還在%s" % pl
            elif pl or last.get("area"):
                where = "他現在在%s" % (pl or last["area"])
        o = self.owner
        what = "%s %s%s" % (first.get("start", ""), first.get("what", ""),
                            "（在 %s）" % _clip(first["where"], 12) if first.get("where") else "")
        prompt = ("（系統：這不是%s打的字）現在 %s，再 %d 分鐘他有%s，該出門了。%s%s"
                  "傳一句出門叮嚀：天氣有建議（帶傘、穿外套）一定要提醒，像女朋友叮嚀那樣，不要報氣象。"
                  "40 字以內，只寫說出口的話，不要動作描寫、括號、表情符號。"
                  % (o, now.strftime("%H:%M"), dp["lead"], what,
                     (where + "。") if where else "", ("【今天天氣】%s。" % wx) if wx else ""))
        text = None
        try:
            text = await asyncio.wait_for(self.service.quick(prompt, max_tokens=100), 25)
            text = (text or "").strip().strip("「」\"").split("\n")[0][:90]
        except Exception as e:
            print("[位置] 出門提醒 AI 失敗：%s" % str(e)[:80])
        if not text:
            tip = re.sub(r"（[^）]*）", "", wx.split("建議：", 1)[1]) if wx and "建議：" in wx else ""
            text = "差不多該出門了，%s 有%s。%s" % (first.get("start", ""), first.get("what", "課"),
                                                 ("今天%s喔。" % tip) if tip else "路上小心。")
        from ks_common import tell_owner
        await tell_owner(self.service, self.memory, getattr(self, "channel_id", None), text, "depart")
        print("[位置] 出門提醒：%s" % text[:50])

    def snapshot(self):
        s = self.state()
        dp = None
        try:
            x = self.depart_today()
            if x:
                f = x["first"]
                dp = {"at": x["at"].strftime("%H:%M"), "ts": x["at"].timestamp(), "what": f.get("what", ""),
                      "start": f.get("start", ""), "where": f.get("where") or ""}
        except Exception:
            pass
        return {"on": self.on, "enabled": s.get("enabled", False), "last": self.public_last(s),
                "depart": dict(s.get("depart") or {}, today=dp, sent=s.get("depart_sent")),
                "places": [{"name": p["name"], "r": p.get("r", 200), "home": bool(p.get("home"))}
                           for p in s.get("places", [])]}

    # ---------- 給她的一行 ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        s = self.state()
        last = s.get("last")
        if not s.get("enabled") or not last:
            return ""
        age = time.time() - float(last.get("at") or 0)
        if age > STALE_H * 3600:
            return ""
        o = self.owner
        hm = datetime.fromtimestamp(last["at"], TW).strftime("%H:%M")
        where = ("在「%s」" % last["place"] + ("（%s）" % last["area"] if last.get("area") else "")) if last.get("place") \
            else ("在%s一帶" % last["area"] if last.get("area") else "在外面某個地方")
        t = "【%s的位置】%s 他%s" % (o, hm, where)
        wx = last.get("wx")
        if wx:
            t += "，那裡 %s°C%s" % (wx.get("t"), wx.get("text") and " " + wx["text"] or "")
        home = self.home_place(s)
        away = False
        if home and last.get("place") != home["name"]:
            d = dist_m(last["lat"], last["lon"], home["lat"], home["lon"])
            if d > 500:
                t += "，離%s %s" % (home["name"], fmt_dist(d))
                away = True
        mv = s.get("moved")
        if mv and time.time() - float(mv.get("at") or 0) < 3600 and mv.get("from") and mv.get("to"):
            t += "；%s 從%s到%s" % (datetime.fromtimestamp(mv["at"], TW).strftime("%H:%M"), mv["from"], mv["to"])
        h = datetime.now(TW).hour
        if away and (h >= 23 or h < 5):
            t += "。這麼晚還在外面，可以關心他怎麼回去、注意安全"
        return t + "。自然帶到就好，不用每句都提，也不要報座標。"

    def install(self):
        if not self.on:
            return
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception as e:
                print("[位置] 組提示失敗：%s" % str(e)[:100])
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system
        from ks_common import start_loop
        start_loop(self.depart_tick, every=120, name="出門提醒")

    # ---------- ☂️ 早上天氣穿搭 ----------
    def _weather_spot(self, first=None):
        """回 (lat, lon, 地名)。優先：第一堂課的地點 → 最後位置 → 家 → 環境變數。"""
        import os
        s = self.state()
        if first:
            p = self.place_by_name(first.get("where") or first.get("what"), s)
            if p:
                return p["lat"], p["lon"], p["name"]
        last = s.get("last")
        if s.get("enabled") and last and time.time() - float(last.get("at") or 0) < 18 * 3600:
            return last["lat"], last["lon"], last.get("place") or last.get("area") or ""
        home = self.home_place(s)
        if home:
            return home["lat"], home["lon"], home["name"]
        try:
            return float(os.getenv("WEATHER_LAT")), float(os.getenv("WEATHER_LON")), ""
        except (TypeError, ValueError):
            return None

    async def morning_hint(self, first=None):
        """給早安用的一句：「今天新竹 14～21°C，下午 3 點可能下雨 → 帶傘、早晚溫差大帶外套」。查不到回空字串。"""
        if not self.on:
            return ""
        spot = self._weather_spot(first)
        if not spot:
            return ""
        wx = await self.weather(spot[0], spot[1])
        day = (wx or {}).get("today")
        if not day:
            return ""
        tip = outfit_advice(day)
        where = ("在%s" % spot[2]) if spot[2] else ""
        cls = ""
        if first and first.get("where"):
            cls = "（第一堂 %s %s 在 %s）" % (first.get("start", ""), first.get("what", ""), _clip(first["where"], 12))
        t = "今天%s %d～%d°C %s，降雨機率 %d%%%s" % (where, day["tmin"], day["tmax"], day.get("text") or "",
                                               day.get("rain") or 0, cls)
        return t + ("。建議：%s" % tip if tip else "")

    async def weather_card(self):
        """手機面板用：現在＋今天＋建議。"""
        spot = self._weather_spot()
        if not spot:
            return None
        wx = await self.weather(spot[0], spot[1])
        if not wx:
            return None
        return {"where": spot[2], "now": wx.get("now"), "today": wx.get("today"),
                "tip": outfit_advice(wx.get("today"))}


def register(app, loc):
    from aiohttp import web
    from ks_common import web_ok

    def ok(request):
        import os
        return len(os.getenv("WEB_ACCESS_TOKEN", "").strip()) >= 16 and web_ok(request)

    async def get_loc(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not loc.on:
            return web.json_response({"on": False})
        if not loc.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        out = loc.snapshot()
        if request.query.get("weather"):
            try:
                out["weather"] = await loc.weather_card()
            except Exception as e:
                print("[位置] 天氣卡失敗：%s" % str(e)[:100])
        return web.json_response(out)

    async def post_loc(request):
        """{op: update(lat,lon,acc) / enable(on) / save(name, r, home) / delete(name) / clear}"""
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not loc.on or not loc.ready():
            return web.json_response({"error": "位置功能沒開或她還在醒來"}, status=503)
        try:
            j = await request.json()
        except Exception:
            j = {}
        op = str(j.get("op") or "update")
        try:
            if op == "update":
                res = await loc.update(j.get("lat"), j.get("lon"), j.get("acc"), _clip(j.get("src") or "web", 10))
                return web.json_response(res, status=200 if res.get("ok") else 400)
            if op == "enable":
                loc.set_enabled(bool(j.get("on")))
            elif op == "save":
                good, msg = loc.save_place(j.get("name"), r=j.get("r") or 200, home=bool(j.get("home")))
                if not good:
                    return web.json_response({"error": msg}, status=400)
            elif op == "delete":
                loc.del_place(str(j.get("name") or ""))
            elif op == "depart":
                loc.set_depart(j.get("on"), j.get("lead"))
            elif op == "clear":
                loc.clear()
            else:
                return web.json_response({"error": "不認識的操作"}, status=400)
        except (TypeError, ValueError):
            return web.json_response({"error": "資料格式不對"}, status=400)
        return web.json_response(loc.snapshot())

    app.router.add_get("/api/location", get_loc)
    app.router.add_post("/api/location", post_loc)
    print("我的位置已啟用：/api/location")
