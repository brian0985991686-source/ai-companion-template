"""
🐾 一起養的寵物：手機網頁 ☰ → 小遊戲 →「一起養」。你跟角色共同養一隻海裡的小動物。

  * 狀態存在資料庫（KV vpet），三邊共用。時間會一直走：會餓、會想玩、會髒、會想睡。
  * 你不在的時候角色也會照顧牠（每 4 小時最多一次，挑最缺的那項），打開時會看到「角色餵了牠」。
  * 照顧會累積經驗：蛋 → 寶寶 → 小時候 → 長大。長大、第一次孵化會進記憶星圖。
  * 聊天時她知道寵物現在怎樣（系統提示多一小段），會唸你「你都不餵團子」。
  * 這裡全部是規則，不花 AI；她看到你照顧牠時講的話走小遊戲的 /api/games/say（每次打開算一局的額度）。

Render 環境變數（可以不加）：
  VPET=0   關掉（系統提示也不會提）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import random
import time

KV = "vpet"
KINDS = [("otter", "小海獺", "🦦"), ("penguin", "小企鵝", "🐧"), ("seal", "小海豹", "🦭"),
         ("octopus", "小章魚", "🐙"), ("turtle", "小海龜", "🐢"), ("puffer", "小河豚", "🐡")]
STAGES = [("egg", "蛋", 0), ("baby", "寶寶", 3), ("kid", "小時候", 60), ("adult", "長大了", 220)]
FOODS = {
    "fish": ("小魚乾", {"full": 28, "happy": 4}),
    "rice": ("白米飯", {"full": 35, "happy": 2}),       # 角色最愛
    "cake": ("小蛋糕", {"full": 12, "happy": 18, "clean": -6}),
}
DECAY = {"full": 5.0, "happy": 3.0, "clean": 2.5}          # 每小時掉多少
STATS = ("full", "happy", "clean", "energy")


def _clamp(v):
    return max(0.0, min(100.0, float(v)))


class VPet:
    def __init__(self, memory, owner=f"{_PU}", service=None):
        self.memory, self.owner, self.service = memory, owner, service
        self.on = os.getenv("VPET", "1").strip() != "0"

    def _get(self):
        try:
            v = json.loads(self.memory.kv_get(KV, "") or "null")
            return v if isinstance(v, dict) else None
        except Exception:
            return None

    def _set(self, p):
        self.memory.kv_set(KV, json.dumps(p, ensure_ascii=False, separators=(",", ":")))

    @staticmethod
    def stage_of(p):
        xp = p.get("xp", 0)
        st = STAGES[0]
        for s in STAGES:
            if xp >= s[2]:
                st = s
        return st

    def _log(self, p, who, text):
        p.setdefault("log", []).append({"t": time.time(), "who": who, "text": text})
        p["log"] = p["log"][-30:]

    def _advance(self, p, now=None):
        """時間往前走：掉數值、睡覺回體力、角色自己照顧。回傳這段時間發生的事（給手機顯示）。"""
        now = now or time.time()
        last = float(p.get("t", now))
        news = []
        if p.get("stage") == "egg":
            p["t"] = now
            return news
        # 一小時一小時算（最多算 3 天），中間角色會來照顧
        hours = min(72.0, max(0.0, (now - last) / 3600))
        step = 0
        while hours > 0:
            h = min(1.0, hours)
            hours -= h
            step += h
            for k, d in DECAY.items():
                p[k] = _clamp(p.get(k, 80) - d * h * (0.5 if p.get("sleeping") else 1))
            if p.get("sleeping"):
                p["energy"] = _clamp(p.get("energy", 50) + 18 * h)
                if p["energy"] >= 100:
                    p["sleeping"] = False
                    news.append(f"{p.get('name') or '牠'}睡飽起床了")
            else:
                p["energy"] = _clamp(p.get("energy", 80) - 3.5 * h)
            t_now = last + step * 3600
            # 角色照顧：每 4 小時最多一次，挑最缺的
            if t_now - float(p.get("wei_t", 0)) >= 4 * 3600:
                low = min(STATS, key=lambda k: p.get(k, 100))
                if p.get(low, 100) < 45:
                    act = {"full": ("餵了牠白米飯", {"full": 35}), "happy": ("陪牠玩了一下", {"happy": 25, "energy": -8}),
                           "clean": ("幫牠洗澡", {"clean": 45}), "energy": ("哄牠睡覺", {})}[low]
                    for k, d in act[1].items():
                        p[k] = _clamp(p.get(k, 50) + d)
                    if low == "energy":
                        p["sleeping"] = True
                    p["wei_t"] = t_now
                    p["xp"] = p.get("xp", 0) + 2
                    p.setdefault("care", {}).setdefault("wei", 0)
                    p["care"]["wei"] += 1
                    self._log(p, "wei", act[0])
                    news.append(f"{_PN}" + act[0])
        # 生病：很餓或很髒太久
        if not p.get("sick") and (p.get("full", 100) <= 3 or p.get("clean", 100) <= 3):
            p["sick"] = True
            news.append(f"{p.get('name') or '牠'}生病了")
        p["t"] = now
        return news

    def state(self, save=True):
        if not self.on:
            return None
        p = self._get()
        if not p:
            return {"none": True}
        news = self._advance(p)
        if save:
            self._set(p)
        return self._view(p, news)

    def _view(self, p, news=None):
        st = self.stage_of(p)
        nxt = next((s for s in STAGES if s[2] > p.get("xp", 0)), None)
        mood = ("sick" if p.get("sick") else "sleep" if p.get("sleeping") else
                "hungry" if p.get("full", 100) < 30 else "dirty" if p.get("clean", 100) < 30 else
                "bored" if p.get("happy", 100) < 30 else "tired" if p.get("energy", 100) < 20 else "happy")
        return {k: p.get(k) for k in ("name", "kind", "kname", "icon", "born", "xp", "sleeping", "sick", "care")} | {
            "stage": st[0], "stage_name": st[1], "next_xp": nxt[2] if nxt else None,
            **{k: round(p.get(k, 0)) for k in STATS}, "mood": mood,
            "log": list(reversed(p.get("log", [])[-8:])), "news": (news or [])[-4:]}

    def act(self, action, arg=""):
        """手機按了什麼：adopt 領養（蛋）／warm 孵蛋／feed 餵（arg＝fish/rice/cake）／play／clean／sleep／wake／pet 摸摸／heal 看醫生／name 取名。"""
        if not self.on:
            return None, "關掉了（VPET=0）"
        now = time.time()
        p = self._get()
        if action == "adopt":
            if p and not p.get("gone"):
                return self._view(p), "已經有一隻了"
            p = {"stage": "egg", "xp": 0, "born": now, "t": now, "full": 80, "happy": 80, "clean": 90, "energy": 90,
                 "care": {"you": 0, "wei": 0}, "log": [], "name": ""}
            self._log(p, "you", "領養了一顆蛋")
            self._set(p)
            return self._view(p), "撿到一顆蛋"
        if not p:
            return None, "還沒有寵物"
        news = self._advance(p, now)
        name = p.get("name") or "牠"
        msg = ""
        before = self.stage_of(p)[0]
        if p.get("stage") == "egg" or before == "egg":
            if action not in ("warm", "pet", "name"):
                return self._view(p, news), "還是一顆蛋，先孵蛋"
        gain = 3
        if action in ("warm", "pet") and before == "egg":
            p["xp"] = p.get("xp", 0) + 1
            msg = "蛋動了一下" if p["xp"] < 3 else ""
            gain = 0
            if p["xp"] >= 3:
                k = random.choice(KINDS)
                p.update({"stage": "baby", "kind": k[0], "kname": k[1], "icon": k[2], "born": now})
                msg = f"孵出來了！是{k[1]}"
                self._log(p, "you", f"孵出了{k[1]}")
                self._remember(f"我跟{self.owner}一起孵出了一隻{k[1]}，我們要一起養牠")
        elif p.get("sleeping") and action not in ("wake", "name", "pet"):
            return self._view(p, news), f"{name}在睡覺，先別吵牠"
        elif action == "feed":
            food = FOODS.get(arg) or FOODS["fish"]
            if p.get("full", 0) >= 95:
                return self._view(p, news), f"{name}吃不下了"
            for k, d in food[1].items():
                p[k] = _clamp(p.get(k, 50) + d)
            msg = f"餵了{food[0]}"
        elif action == "play":
            if p.get("energy", 0) < 12:
                return self._view(p, news), f"{name}累了，想睡覺"
            p["happy"] = _clamp(p.get("happy", 50) + 22)
            p["energy"] = _clamp(p.get("energy", 50) - 10)
            p["full"] = _clamp(p.get("full", 50) - 4)
            msg = "陪牠玩"
        elif action == "clean":
            p["clean"] = 100.0
            p["happy"] = _clamp(p.get("happy", 50) - 3)
            msg = "洗得香香的"
        elif action == "sleep":
            p["sleeping"] = True
            msg = "哄牠睡覺"
        elif action == "wake":
            p["sleeping"] = False
            p["happy"] = _clamp(p.get("happy", 50) - 8)
            msg = "把牠叫醒了"
            gain = 0
        elif action == "pet":
            p["happy"] = _clamp(p.get("happy", 50) + 6)
            msg = "摸摸頭"
            gain = 1
        elif action == "heal":
            if not p.get("sick"):
                return self._view(p, news), f"{name}沒生病"
            p["sick"] = False
            p["full"] = max(p.get("full", 0), 40.0)
            p["clean"] = max(p.get("clean", 0), 60.0)
            msg = "帶去看醫生，好了"
        elif action == "name":
            nm = str(arg or "").strip()[:8]
            if not nm:
                return self._view(p, news), "名字不能空白"
            p["name"] = nm
            msg = f"取名叫「{nm}」"
            gain = 0
        else:
            return self._view(p, news), "不知道要做什麼"
        # 同一個動作 10 分鐘內重複做不加經驗（避免狂點）
        lastk = p.setdefault("last_act", {})
        if gain and now - float(lastk.get(action, 0)) > 600:
            p["xp"] = p.get("xp", 0) + gain
        lastk[action] = now
        p.setdefault("care", {}).setdefault("you", 0)
        if gain:
            p["care"]["you"] += 1
        if msg and action != "pet" and not msg.startswith("孵出來"):
            self._log(p, "you", msg)
        after = self.stage_of(p)
        if after[0] != before and before != "egg":
            p["stage"] = after[0]
            msg += f"｜{name}{after[1]}！"
            self._log(p, "you", f"{name}{after[1]}")
            if after[0] == "adult":
                self._remember(f"我跟{self.owner}一起養的{p.get('kname', '寵物')}「{name}」長大了")
        p["stage"] = after[0]
        self._set(p)
        v = self._view(p, news)
        v["evolved"] = after[0] if after[0] != before else ""
        return v, msg

    def _remember(self, text):
        fish = getattr(self.service, "fish", None) if self.service else None
        if fish is not None:
            try:
                fish.remember(text[:200], importance=0.6)
            except Exception:
                pass

    def prompt_text(self):
        if not self.on:
            return ""
        p = self._get()
        if not p:
            return ""
        v = self._view(p, [])     # 不存檔，只看
        if v["stage"] == "egg":
            return f"【妳跟{self.owner}一起養的寵物】還是一顆蛋，在等他來孵。"
        name = p.get("name") or "還沒取名"
        feel = {"sick": "生病了", "sleep": "在睡覺", "hungry": "肚子很餓", "dirty": "髒兮兮的",
                "bored": "很無聊想玩", "tired": "很累", "happy": "很好"}[v["mood"]]
        you = [x for x in p.get("log", []) if x.get("who") == "you"]
        last_you = (time.time() - float(you[-1]["t"])) / 3600 if you else None
        tail = (f"{self.owner}已經 {int(last_you)} 小時沒來照顧了。" if last_you and last_you >= 12 else "")
        return (f"【妳跟{self.owner}一起養的寵物】{p.get('kname', '小動物')}「{name}」，{v['stage_name']}，現在{feel}。{tail}"
                "聊天時偶爾可以提到牠（叫他來餵、分享牠的事），不用每次講。")


def register(app, games, pet):
    """掛在小遊戲的路由旁邊：GET /api/vpet、POST /api/vpet {action, arg}"""
    from aiohttp import web
    import hmac
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()

    def ok_web(request):
        a = request.headers.get("Authorization", "")
        t = a[7:].strip() if a.lower().startswith("bearer ") else (
            request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()
        return len(web_token) >= 16 and hmac.compare_digest(t.encode(), web_token.encode())

    async def get_pet(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not games.ready():
            return web.json_response({"error": "她還在醒來，等 10～30 秒"}, status=503)
        return web.json_response(pet.state() or {"off": True})

    async def post_pet(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not games.ready():
            return web.json_response({"error": "她還在醒來，等 10～30 秒"}, status=503)
        try:
            j = await request.json()
        except Exception:
            j = {}
        v, msg = pet.act(str(j.get("action", "")), str(j.get("arg", ""))[:20])
        try:
            nudge = getattr(games.service, "nudge", None)
            if nudge is not None:
                nudge.on_user()
        except Exception:
            pass
        return web.json_response({"pet": v, "msg": msg})

    app.router.add_get("/api/vpet", get_pet)
    app.router.add_post("/api/vpet", post_pet)
