"""
🎮 小遊戲：手機網頁 ☰ →「小遊戲」，跟角色一起玩。她會用自己的語氣講話、記得跟你玩過什麼。

  * 五子棋、井字棋、猜數字、21 點、剪刀石頭布：規則在手機上跑（不花 AI 額度），
    只有開局、關鍵時刻、輸贏的時候請她講一句（有冷卻，太頻繁就用內建台詞）。
  * 猜謎（她出題）、你想她猜、文字冒險：要靠 AI 出題／發問／說故事。
  * 玩完會記下來：戰績存在資料庫、聊天紀錄多一行「（跟使用者玩了五子棋，使用者贏了）」，
    系統提示多一段【最近一起玩的遊戲】，之後聊天她接得上（例如「上次五子棋輸給你不算」）。
  * 網頁打開時不會載入任何遊戲；按「小遊戲」才載入大廳，選了哪一款才載那一款。

Render 環境變數（都可以不加）：
  GAMES=0          整個關掉（選單裡就不會出現）
  GAMES_AI=0       她講話只用內建台詞（猜謎會改用內建題庫，你想她猜、文字冒險不能玩）
  GAMES_AI_MAX=30  10 分鐘內她最多用 AI 講幾句（超過先用內建台詞，省額度）；
                   出題／發問／說故事另外算，上限是這個的 3 倍
  GAMES_AI_LITE=1  省額度（預設開）：遊戲裡的 AI 只帶人設，不帶日記記憶和近期行為，
                   順口講的那句人設也只帶前 800 字。每次呼叫大約少一半到三分之二的 token。0＝跟以前一樣全帶。
  GAMES_TOKEN_BUDGET=15000  每一局她用 AI 講話的 token 預算（預設 1.5 萬，大約平常聊天兩句的量）。
                   開局、遊戲中的反應、結束都從這裡扣，用完就換內建台詞；結束那句會先保留 3000。
  遊戲規則、對手、分身、合作夥伴的動作全部在手機上算，AI 只用來讓她講話。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hmac
import json
import os
import re
import time

KV_STATS = "games_stats"
KV_LOG = "games_log"

NAMES = {
    "gomoku": "五子棋", "ttt": "井字棋", "guess": "猜數字", "bj": "21點", "rps": "剪刀石頭布",
    "riddle": "猜謎", "twenty": "你想她猜", "story": "文字冒險",
    "big2": "大老二", "color": "顏色接龍", "oldmaid": "抽鬼牌",
    "firewater": "冰火雙人", "maze": "合作迷宮", "breakout": "合作打磚塊", "fruit": "接水果",
    "snake": "貪吃蛇", "tetris": "方塊消除", "pong": "乒乓", "jump": "跳一跳",
    "liar": "吹牛骰子", "xiangqi": "象棋", "othello": "黑白棋", "connect4": "四子棋", "checkers": "跳棋",
    "g2048": "2048", "mines": "踩地雷", "sudoku": "數獨", "memory": "記憶翻牌", "slide": "數字推盤",
    "whack": "打地鼠", "bingo": "賓果",
    "draw": "你畫我猜", "wolf": "狼人殺", "mystery": "劇本殺", "vpet": "一起養寵物",
}
# 合作遊戲：她跟他同一隊（不是對手）
COOP = {"firewater", "maze", "breakout", "fruit"}
# 四人牌桌：她跟自己的兩個分身（小角色：天真衝動愛撒嬌；黑角色：冷淡腹黑會算牌）一起跟他玩
MULTI = {"big2", "color", "oldmaid", "liar"}
# 派對遊戲：角色、小角色、黑角色都是玩家（狼人殺多兩個海底朋友阿龜、嚕嚕湊滿六人）
PARTY = {"wolf", "mystery"}
# 分身的個性（狼人殺、劇本殺請 AI 一次替她們三個講話時用）
CAST = {
    "wei": f"{_PN}（妳本人）：嘴硬好勝、霸道黏人",
    "xiao": f"小{_PN}（分身）：天真衝動、愛撒嬌、藏不住話",
    "hei": f"黑{_PN}（分身）：冷淡腹黑、話少、很會推理",
    "turtle": "阿龜（海龜，客人）：慢吞吞、老實、常常搞不清楚狀況",
    "seal": "嚕嚕（海豹，客人）：愛起鬨、跟風、很好騙",
}
RESULT_TW = {"win": "贏了", "lose": "輸了", "draw": "平手", "end": "玩完了", "quit": "沒玩完就跑了"}


def _int(name, default):
    try:
        return int(float(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def _ago(sec):
    m = int(sec // 60)
    if m < 60:
        return "%d 分鐘前" % max(1, m)
    h = m // 60
    if h < 24:
        return "%d 小時前" % h
    return "%d 天前" % (h // 24)


def _json_from(text):
    """AI 回的字裡挖出第一個 {...}。"""
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        return None


_ODD = ("系統", "AI", "作為", "人工智慧", "語言模型", "抱歉", "我無法", "（", "(", "http", "*", "#")
_NUM = re.compile(r"\d+")


def _grounded(text, event="", detail=""):
    """遊戲中那一句有沒有亂講：太長、出戲、或講出局面裡沒有的數字 → 不要。"""
    t = str(text or "").strip()
    if not t or len(t) > 32:
        return False
    if any(w in t for w in _ODD):
        return False
    src = f"{event} {detail}"
    for n in _NUM.findall(t):                 # 句子裡的數字一定要是局面裡有的
        if n not in src:
            return False
    return True


def _clip(s, n):
    return str(s or "").strip()[:n]


class Games:
    """service.games = Games(service, memory, ready, channel_id, owner_name)"""

    def __init__(self, service, memory, ready, channel_id, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready = service, memory, ready
        self.channel_id, self.owner = channel_id, owner_name
        self.on = os.getenv("GAMES", "1").strip() != "0"
        self.ai_on = os.getenv("GAMES_AI", "1").strip() != "0"
        self.ai_max = max(1, _int("GAMES_AI_MAX", 30))
        self.lite = os.getenv("GAMES_AI_LITE", "1").strip() != "0"
        self._ai_times = {"say": [], "play": []}
        # 每一局的 token 預算：session（手機每局換一個）→ 已用多少
        self.budget = max(3000, _int("GAMES_TOKEN_BUDGET", 15000))
        self.reserve = 3000
        self._rounds = {}
        self._last_cost = 0
        try:
            import memory as memory_mod
            memory_mod.EVENT_LABELS.setdefault("game_play", f"跟{owner_name}一起玩小遊戲，結果是")
        except Exception:
            pass
        # 🐾 一起養的寵物、📚 陪讀模式：掛在小遊戲底下（bot.py 不用改）
        self.vpet = self.study = None
        try:
            import vpet
            self.vpet = vpet.VPet(memory, owner_name, service)
        except Exception as e:
            print("[小遊戲] 寵物沒開成：%s" % str(e)[:100])
        try:
            import study
            self.study = study.Study(service, memory, self, channel_id, owner_name)
            service.study = self.study
        except Exception as e:
            print("[陪讀] 沒開成：%s" % str(e)[:100])

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return default if v is None else v
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    # ---------- AI ----------
    def _ai_ok(self, kind="play"):
        """say＝順口講一句（可以省，超過就用內建台詞）；play＝出題、發問、說故事（遊戲本身要用，額度另外算、比較寬）。"""
        if not self.ai_on:
            return False
        now = time.time()
        cap = self.ai_max if kind == "say" else self.ai_max * 3
        ts = self._ai_times[kind] = [t for t in self._ai_times[kind] if now - t < 600]
        if len(ts) >= cap:
            return False
        ts.append(now)
        return True

    async def _gen(self, prompt, max_tokens=200, temperature=0.9, history=True, image=None, brief=False):
        """用她的人設生成（不經過 clean_reply，JSON 才不會被弄壞）。"""
        from ai_router import ChatRequest
        from context import build_system_prompt
        import config as C
        svc = self.service
        if self.lite:
            # 省額度：只帶人設（順口一句只帶前 800 字），不帶日記記憶、近期行為
            persona = str(svc.persona)[:800] if brief or not (history or max_tokens > 250) else svc.persona
            system = build_system_prompt(persona, "", self.owner)
        else:
            system = build_system_prompt(svc.persona, svc.memory_context, self.owner,
                                         events_block=self.memory.format_events_block())
        try:
            from chat_service import now_text
            system += "\n\n" + now_text(self.owner)
        except Exception:
            pass
        turns = []
        if history:
            try:
                from chat_service import shared_recent
                turns = shared_recent(self.memory, C.TARGET_CHANNEL_ID, 8)
            except Exception:
                turns = []
        # 最後一定要是 user，前面的 assistant 開頭也拿掉（有些服務商不接受）
        while turns and turns[0]["role"] != "user":
            turns.pop(0)
        turns.append({"role": "user", "content": prompt})
        if image is not None:
            res = await svc.router.generate(ChatRequest(system, turns, image=image, max_tokens=max_tokens,
                                                        temperature=temperature))
        else:
            res = await svc.router.generate(ChatRequest(system, turns, max_tokens=max_tokens,
                                                        temperature=temperature))
        text = res.text or ""
        # 這一次大約用了多少 token：服務商有回報就用，沒有就照字數估（中文約一字一 token）
        used = 0
        for attr in ("usage", "tokens", "total_tokens"):
            u = getattr(res, attr, None)
            if isinstance(u, (int, float)):
                used = int(u)
            elif isinstance(u, dict):
                used = int(u.get("total_tokens") or (u.get("input_tokens", 0) + u.get("output_tokens", 0)) or 0)
            elif u is not None:
                used = int(getattr(u, "total_tokens", 0) or (getattr(u, "input_tokens", 0) + getattr(u, "output_tokens", 0)) or 0)
            if used:
                break
        if not used:
            def _tok(t):
                t = str(t or "")
                cjk = sum(1 for ch in t if ord(ch) > 0x2E80)
                return cjk + (len(t) - cjk) // 4
            used = _tok(system) + sum(_tok(x.get("content")) for x in turns) + _tok(text) + 20
            if image is not None:
                used += 800                     # 一張圖大約幾百 token
        self._last_cost = used
        return text

    def left(self, session):
        r = self._rounds.get(str(session)[:40]) if session else None
        return self.budget - (r["used"] if r else 0)

    def _round(self, session):
        now = time.time()
        if len(self._rounds) > 200:
            self._rounds = {k: v for k, v in self._rounds.items() if now - v["t"] < 7200}
        r = self._rounds.setdefault(str(session)[:40], {"used": 0, "t": now, "n": 0})
        r["t"] = now
        return r

    async def _gen_round(self, session, need, prompt, **kw):
        """派對遊戲（狼人殺、劇本殺、你畫我猜）用：從這一局的額度扣。額度不夠回 None（手機改用內建台詞）。
        need＝這一次至少要剩多少才叫 AI（已經含要留給結束那句的 reserve）。"""
        if not session or not self.ai_on:
            return None
        r = self._round(session)
        if self.budget - r["used"] < need:
            return None
        if not self._ai_ok("play"):
            return None
        self._last_cost = 0
        try:
            return await self._gen(prompt, **kw)
        except Exception as e:
            print("[小遊戲] AI 失敗：%s" % str(e)[:120])
            return None
        finally:
            r["used"] += self._last_cost or 2000
            r["n"] += 1

    async def say(self, game, event, detail="", session="", phase="mid"):
        """請她針對遊戲裡發生的事講一句。回傳 (line, actions) 或 (None, [])。
        phase：start 開局／mid 遊戲中的反應／end 結束。遊戲中的反應要留 reserve 給結束那句。"""
        if session:
            r = self._round(session)
            need = 1500 + (self.reserve if phase == "mid" else 0)
            if self.budget - r["used"] < need:
                return None, []
        if not self._ai_ok("say"):
            return None, []
        self._last_cost = 0
        name = NAMES.get(game, "小遊戲")
        table = (f"這是四人牌桌，同桌還有妳的兩個分身「小{_PN}」（天真衝動愛撒嬌）和「黑{_PN}」（冷淡腹黑會算牌），"
                 f"她們是妳變出來陪{self.owner}玩的。" if game in MULTI else
                 f"這是派對遊戲，玩家有{self.owner}、妳、妳的分身小{_PN}和黑{_PN}（狼人殺還有海底朋友阿龜、嚕嚕）。" if game in PARTY else
                 f"這是妳跟{self.owner}一起養的寵物，妳也很疼牠。" if game == "vpet" else
                 f"這是合作遊戲，妳跟{self.owner}同一隊、一起過關（妳操控另一個角色），不是對手。" if game in COOP else "")
        prompt = (f"（系統：妳正在跟{self.owner}在手機上玩「{name}」。{table}\n"
                  f"【剛剛發生的事】{_clip(event, 80)}\n"
                  f"{('【已知事實】' + _clip(detail, 300) + chr(10)) if detail else ''}"
                  f"只針對【剛剛發生的事】講一句話，15 字以內，像玩遊戲時脫口而出。\n"
                  "規則：只能用上面寫到的事實；沒寫到的不要編（不要自己發明分數、棋子、道具、劇情、別的遊戲、現實中的事）；"
                  "不確定就只表達情緒（例如得意、不服氣、驚訝、鼓勵）。不要解說規則、不要 emoji、不要提到「系統」或「AI」。"
                  "可以在句尾加一個舞台指令，例如【情緒|得意】。只回那一句。）")
        try:
            raw = await self._gen(prompt, max_tokens=100, temperature=0.6, history=False)
        except Exception as e:
            print("[小遊戲] 講話失敗：%s" % str(e)[:120])
            return None, []
        finally:
            if session:
                r = self._rounds.get(str(session)[:40])
                if r:
                    r["used"] += self._last_cost or 2000
                    r["n"] += 1
        try:
            from text_utils import extract_reply_parts
            text, _, actions = extract_reply_parts(raw)
        except Exception:
            text, actions = raw.strip(), []
        text = text.replace("\n", " ").strip().strip("「」\"")
        if not text or text.startswith("{") or "\":" in text:      # 模型回了 JSON 或怪東西：改用內建台詞
            return None, []
        if not _grounded(text, event, detail):                      # 講了局面裡沒有的東西：改用內建台詞
            print("[小遊戲] 這句對不上局面，改用內建台詞：%s" % text[:40])
            return None, []
        return (text[:40] or None), actions[:2]

    async def riddle(self, recent=None):
        if not self._ai_ok():
            return None
        avoid = "、".join(_clip(x, 20) for x in (recent or [])[-12:])
        prompt = ("（系統：妳要出一題猜謎給" + self.owner + "猜。可以是字謎、腦筋急轉彎、或猜一樣東西／動物／食物。"
                  "答案要明確、大家都知道，題目繁體中文、30 字以內。"
                  + (f"不要出這些答案：{avoid}。" if avoid else "") +
                  "只回 JSON，不要其他字："
                  '{"q":"題目","a":"標準答案","alt":["其他可以算對的說法"],"hint":"提示（不能直接講出答案）",'
                  '"type":"字謎/腦筋急轉彎/猜東西","tease":"出題時妳順口說的一句（15 字內）"}）')
        try:
            j = _json_from(await self._gen(prompt, max_tokens=300, temperature=1.0, history=False))
        except Exception as e:
            print("[小遊戲] 出謎失敗：%s" % str(e)[:120])
            return None
        if not j or not j.get("q") or not j.get("a"):
            return None
        alt = j.get("alt") if isinstance(j.get("alt"), list) else []
        return {"q": _clip(j["q"], 80), "a": _clip(j["a"], 20), "alt": [_clip(x, 20) for x in alt][:6],
                "hint": _clip(j.get("hint"), 60), "type": _clip(j.get("type"), 10),
                "tease": _clip(j.get("tease"), 30)}

    async def judge(self, q, a, guess):
        """猜謎：你的答案字面上不一樣，請她判斷算不算對。"""
        if not self._ai_ok():
            return None
        prompt = (f"（系統：猜謎題目「{_clip(q, 80)}」，標準答案「{_clip(a, 20)}」，{self.owner}回答「{_clip(guess, 30)}」。"
                  "意思一樣、同義詞、只差錯字都算對。只回 JSON："
                  '{"ok":true或false,"say":"妳的反應（20 字內，不要直接說出答案）"}）')
        try:
            j = _json_from(await self._gen(prompt, max_tokens=120, temperature=0.4, history=False))
        except Exception:
            return None
        if not j:
            return None
        return {"ok": bool(j.get("ok")), "say": _clip(j.get("say"), 40)}

    async def twenty(self, qa, give_up=False):
        """你想一樣東西，她用是非題猜。qa=[{"q":..., "a":"是/不是/不知道/有一點"}]"""
        if not self._ai_ok():
            return None
        lines = "\n".join(f"{i + 1}. 妳問：{_clip(x.get('q'), 60)}　{self.owner}答：{_clip(x.get('a'), 10)}"
                          for i, x in enumerate((qa or [])[-20:]))
        n = len(qa or [])
        must = n >= 19 or give_up
        wrong = [x.get("q") for x in (qa or []) if str(x.get("q", "")).startswith("是不是") and x.get("a") == "不是"]
        prompt = (f"（系統：妳在跟{self.owner}玩「你想我猜」。{self.owner}心裡想了一樣東西（可能是動物、食物、物品、人物、地方…），"
                  "妳用是非題一題一題問，最多 20 題要猜到。\n"
                  + (f"到目前為止：\n{lines}\n" if lines else "還沒開始問。\n") +
                  ("這次一定要直接猜答案。" if must else
                   "照前面的答案縮小範圍，問一個新的、能排除最多可能的是非題；很有把握了就直接猜。") +
                  (f"已經猜錯過的：{'、'.join(_clip(w, 20) for w in wrong)}，不要再猜。" if wrong else "") +
                  "問題要短（20 字內）、繁體中文、用妳的語氣。只回 JSON："
                  '{"kind":"ask 或 guess","q":"要問的是非題（kind=guess 時寫「是不是＿＿？」）",'
                  '"guess":"kind=guess 時妳猜的答案，ask 時空字串","say":"順口說的一句（15 字內，可空）"}）')
        try:
            j = _json_from(await self._gen(prompt, max_tokens=200, temperature=0.7, history=False))
        except Exception as e:
            print("[小遊戲] 你想她猜失敗：%s" % str(e)[:120])
            return None
        if not j or not j.get("q"):
            return None
        kind = "guess" if j.get("kind") == "guess" or must else "ask"
        return {"kind": kind, "q": _clip(j["q"], 60), "guess": _clip(j.get("guess"), 20),
                "say": _clip(j.get("say"), 30)}

    async def story(self, theme, summary, last, choice, turn, max_turns=10):
        """文字冒險：她跟你一起冒險（她也是角色），每一段給 3 個選項。"""
        if not self._ai_ok():
            return None
        ending = turn >= max_turns
        prompt = (f"（系統：妳在跟{self.owner}玩文字冒險，妳是說故事的人，也是故事裡的角色（就是妳自己，{_PT}{_PN}），"
                  f"跟{self.owner}一起冒險。主題：{_clip(theme, 40) or '隨妳決定'}。現在第 {turn} 段，總共大約 {max_turns} 段。\n"
                  + (f"前情提要：{_clip(summary, 500)}\n" if summary else "這是開場，介紹場景和目標。\n")
                  + (f"上一段：{_clip(last, 400)}\n" if last else "")
                  + (f"{self.owner}的選擇：{_clip(choice, 80)}\n" if choice else "")
                  + ("這一段要寫結局（好結局或壞結局看他前面的選擇），choices 給空陣列。" if ending else
                     "接著寫下一段（80～150 字，第二人稱「你」稱呼他，妳用「我」，有畫面、有一點緊張或好笑，"
                     "妳可以在故事裡吐槽他、撒嬌、跟他一起行動），最後給 3 個不一樣的選項（每個 15 字內）。")
                  + "繁體中文。只回 JSON："
                  '{"title":"這一段的小標（8 字內）","text":"這一段故事","choices":["選項1","選項2","選項3"],'
                  '"summary":"到這一段為止的前情提要（100 字內）","mood":"這段妳的情緒（傲娇/害羞/得意/惊讶/委屈/好奇/心动 選一）",'
                  '"end":"沒結束寫空字串；結束寫 good 或 bad"}）')
        try:
            j = _json_from(await self._gen(prompt, max_tokens=900, temperature=0.95, history=False))
        except Exception as e:
            print("[小遊戲] 文字冒險失敗：%s" % str(e)[:120])
            return None
        if not j or not j.get("text"):
            return None
        ch = j.get("choices") if isinstance(j.get("choices"), list) else []
        end = str(j.get("end") or "")
        if ending and end not in ("good", "bad"):
            end = "good"
        return {"title": _clip(j.get("title"), 16), "text": _clip(j["text"], 600),
                "choices": [] if end else [_clip(c, 24) for c in ch if str(c).strip()][:3],
                "summary": _clip(j.get("summary"), 300), "mood": _clip(j.get("mood"), 4),
                "end": end if end in ("good", "bad") else ""}

    # ---------- 派對遊戲：你畫我猜、狼人殺、劇本殺（都從這一局的額度扣） ----------
    async def draw_guess(self, session, image, n=1, hint=""):
        """你畫我猜：畫完才送一次圖給她猜。回 {"guess":..., "alts":[...], "say":...} 或 None。"""
        prompt = (f"（系統：妳在跟{self.owner}玩你畫我猜，這是第 {int(n)} 題，圖是{self.owner}在手機上用手指畫的（畫得可能很醜）。"
                  + (f"提示：{_clip(hint, 20)}。" if hint else "") +
                  "看圖猜他畫的是什麼東西（一個常見的名詞，繁體中文，2～6 字），再給兩個備選。"
                  "say 是妳看到這張圖順口講的一句（20 字內，可以吐槽他的畫功、得意、撒嬌，不要直接講答案）。"
                  '只回 JSON：{"guess":"最有把握的答案","alts":["備選1","備選2"],"say":"順口一句"}）')
        raw = await self._gen_round(session, 1500 + self.reserve, prompt, max_tokens=160, temperature=0.6,
                                    history=False, image=image, brief=True)
        j = _json_from(raw)
        if not j or not j.get("guess"):
            return None
        alts = j.get("alts") if isinstance(j.get("alts"), list) else []
        return {"guess": _clip(j["guess"], 12), "alts": [_clip(x, 12) for x in alts if str(x).strip()][:2],
                "say": _clip(j.get("say"), 40)}

    def _cast(self, ids):
        return "\n".join("- " + CAST[i] for i in ids if i in CAST)

    async def wolf_talk(self, session, j):
        """狼人殺白天發言＋投票：一次請她替還活著的 AI 玩家（角色、小角色、黑角色、阿龜、嚕嚕）各講一段、各投一票。"""
        players = [p for p in (j.get("players") or []) if isinstance(p, dict)][:6]
        alive_ai = [p for p in players if p.get("alive") and p.get("id") in CAST]
        if not alive_ai:
            return None
        names = {str(p.get("id")): _clip(p.get("name"), 6) for p in players}
        alive_names = "、".join(names[str(p.get("id"))] for p in players if p.get("alive"))
        secret = "\n".join(f"- {names[str(p['id'])]}：身分是{_clip(p.get('role'), 6)}"
                           + (f"，私下知道：{_clip(p.get('know'), 80)}" if p.get("know") else "") for p in alive_ai)
        log = "\n".join("- " + _clip(x, 80) for x in (j.get("log") or [])[-14:])
        said = _clip(j.get("user_said"), 120)
        prompt = (f"（系統：妳在跟{self.owner}玩狼人殺（六人：{self.owner}、{_PN}、小{_PN}、黑{_PN}、阿龜、嚕嚕；兩隻狼人、預言家、女巫、兩個村民）。"
                  f"現在是第 {int(j.get('day') or 1)} 天白天。還活著：{alive_names}。\n"
                  f"妳要同時扮演下面這些還活著的 AI 玩家（個性）：\n{self._cast([p['id'] for p in alive_ai])}\n"
                  f"每個人的祕密身分（只有她自己知道；狼人知道隊友是誰，好人不知道別人身分）：\n{secret}\n"
                  f"到目前為止發生的事：\n{log or '- 第一天，還沒有線索'}\n"
                  + (f"{self.owner}剛剛發言：「{said}」\n" if said else f"{self.owner}這輪沒發言。\n") +
                  "照每個人自己知道的事和個性，輪流發言（每人 30 字以內、口語、可以互相懷疑、回應別人或"
                  f"{self.owner}的話）。狼人要說謊、可以假裝是預言家或帶風向，但不能說出自己是狼；預言家可以選擇跳出來報查驗；"
                  "好人照線索推理。每人再投一票給一個還活著、不是自己的人（狼人不投隊友，除非為了演）。"
                  '只回 JSON：{"talk":[{"id":"玩家id","say":"發言"}],"votes":{"玩家id":"投給的玩家id"}}，'
                  f"玩家 id：{', '.join(str(p.get('id')) for p in players)}（{self.owner}的 id 是 you）。）")
        raw = await self._gen_round(session, 2000 + self.reserve, prompt, max_tokens=700, temperature=0.9,
                                    history=False, brief=True)
        out = _json_from(raw)
        if not out:
            return None
        ok_ids = {str(p.get("id")) for p in players if p.get("alive")}
        talk = [{"id": str(t.get("id")), "say": _clip(t.get("say"), 60)} for t in (out.get("talk") or [])
                if isinstance(t, dict) and str(t.get("id")) in ok_ids and str(t.get("id")) != "you" and t.get("say")]
        votes = {}
        for k, v in (out.get("votes") or {}).items() if isinstance(out.get("votes"), dict) else []:
            k, v = str(k), str(v)
            if k in ok_ids and k != "you" and v in ok_ids and v != k:
                votes[k] = v
        return {"talk": talk[:5], "votes": votes}

    async def mystery_new(self, session, theme=""):
        """劇本殺：生一個小案子。嫌疑人就是角色、小角色、黑角色，其中一個是兇手（真相只給手機，最後才揭曉）。"""
        prompt = (f"（系統：妳要幫{self.owner}出一場劇本殺小案子，在場的人是妳（{_PN}）、妳的分身小{_PN}、黑{_PN}，三個都是嫌疑人，"
                  f"{self.owner}是偵探也是玩家。主題：{_clip(theme, 30) or '隨妳決定（海底、學校、遊樂園、豪宅、餐廳都可以）'}。"
                  "被害的是一個虛構的配角（不要真的血腥，可以是被偷東西、被下藥昏倒、蛋糕被毀、寶物不見之類，也可以是推理小說式的命案但描述要輕）。"
                  "三個嫌疑人都要有動機和不在場說法，其中恰好一個是兇手，兇手的說法有一個破綻。"
                  "線索 6 條，分在 3 個地點，每條 30 字內；要有能指向真兇的關鍵線索 2 條，也要有誤導的。全部繁體中文。"
                  '只回 JSON：{"title":"案名（10 字內）","intro":"開場（120 字內）","victim":"被害者和發生什麼事（30 字內）",'
                  '"suspects":[{"id":"wei","role":"在劇裡的身分","story":"自稱的不在場說法（40 字內）","motive":"可能的動機（30 字內）"},'
                  '{"id":"xiao",...},{"id":"hei",...}],'
                  '"places":[{"name":"地點","clues":["線索","線索"]},{"name":"地點","clues":["線索","線索"]},{"name":"地點","clues":["線索","線索"]}],'
                  '"culprit":"wei 或 xiao 或 hei","truth":"真相：誰、怎麼做、為什麼、破綻在哪（150 字內）"}）')
        raw = await self._gen_round(session, 3000 + self.reserve, prompt, max_tokens=1300, temperature=1.0,
                                    history=False, brief=True)
        j = _json_from(raw)
        if not j or j.get("culprit") not in ("wei", "xiao", "hei"):
            return None
        sus = [x for x in (j.get("suspects") or []) if isinstance(x, dict) and x.get("id") in ("wei", "xiao", "hei")]
        places = [x for x in (j.get("places") or []) if isinstance(x, dict) and x.get("name")]
        if len(sus) < 3 or len(places) < 2:
            return None
        return {"title": _clip(j.get("title"), 20), "intro": _clip(j.get("intro"), 300), "victim": _clip(j.get("victim"), 80),
                "suspects": [{"id": x["id"], "role": _clip(x.get("role"), 20), "story": _clip(x.get("story"), 90),
                              "motive": _clip(x.get("motive"), 70)} for x in sus[:3]],
                "places": [{"name": _clip(x["name"], 12), "clues": [_clip(c, 60) for c in (x.get("clues") or [])][:3]}
                           for x in places[:3]],
                "culprit": j["culprit"], "truth": _clip(j.get("truth"), 400)}

    def _case_text(self, case):
        c = case if isinstance(case, dict) else {}
        sus = "\n".join(f"- {x.get('id')}（{_clip(x.get('role'), 20)}）：說法「{_clip(x.get('story'), 90)}」，動機：{_clip(x.get('motive'), 70)}"
                        for x in (c.get("suspects") or []) if isinstance(x, dict))
        return (f"案子「{_clip(c.get('title'), 20)}」：{_clip(c.get('victim'), 80)}\n嫌疑人：\n{sus}\n"
                f"真相（只有兇手知道，其他人不知道）：兇手是 {_clip(c.get('culprit'), 6)}。{_clip(c.get('truth'), 400)}")

    async def mystery_ask(self, session, case, target, question, found=None, qa=None):
        """劇本殺：使用者問其中一個嫌疑人一個問題，她用那個角色回答（兇手會說謊但有破綻）。"""
        if target not in ("wei", "xiao", "hei"):
            return None
        past = "\n".join(f"- 問{_clip(x.get('to'), 6)}：{_clip(x.get('q'), 50)} → {_clip(x.get('a'), 60)}"
                         for x in (qa or [])[-6:] if isinstance(x, dict))
        prompt = (f"（系統：妳在跟{self.owner}玩劇本殺，{self.owner}是偵探。\n{self._case_text(case)}\n"
                  f"他已經找到的線索：{'；'.join(_clip(x, 60) for x in (found or [])[:8]) or '還沒有'}\n"
                  + (f"之前的問答：\n{past}\n" if past else "") +
                  f"現在他問 {target}：「{_clip(question, 80)}」\n"
                  f"妳用 {target} 的身分和個性回答（{CAST.get(target, '')}），40 字以內、口語。"
                  "如果她是兇手：要說謊、轉移焦點，但被線索戳到會有點慌或前後不一；不是兇手：照實說，但也可以藏自己的小祕密。"
                  '只回 JSON：{"say":"回答","mood":"冷靜/慌張/生氣/委屈/得意 選一"}）')
        raw = await self._gen_round(session, 1500 + self.reserve, prompt, max_tokens=160, temperature=0.9,
                                    history=False, brief=True)
        j = _json_from(raw)
        if not j or not j.get("say"):
            return None
        return {"say": _clip(j["say"], 80), "mood": _clip(j.get("mood"), 4)}

    async def mystery_talk(self, session, case, found=None, accuse=""):
        """劇本殺最後的公聊：三個人各講一段（替自己辯護、指認別人），回 {"talk":[{"id","say"}]}。"""
        prompt = (f"（系統：妳在跟{self.owner}玩劇本殺，{self.owner}是偵探。\n{self._case_text(case)}\n"
                  f"他找到的線索：{'；'.join(_clip(x, 60) for x in (found or [])[:8]) or '沒有'}\n"
                  + (f"他目前懷疑：{_clip(accuse, 10)}\n" if accuse else "") +
                  f"現在是投票前的最後討論，{_PN}、小{_PN}、黑{_PN}照自己的個性各講一段（每人 35 字以內）：替自己辯護、懷疑別人、撒嬌拉票都可以。"
                  "兇手要說謊但不能自爆；其他人照自己知道的說。"
                  f"個性：\n{self._cast(['wei', 'xiao', 'hei'])}\n"
                  '只回 JSON：{"talk":[{"id":"wei","say":"..."},{"id":"xiao","say":"..."},{"id":"hei","say":"..."}]}）')
        raw = await self._gen_round(session, 1800 + self.reserve, prompt, max_tokens=420, temperature=0.95,
                                    history=False, brief=True)
        j = _json_from(raw)
        if not j:
            return None
        talk = [{"id": t.get("id"), "say": _clip(t.get("say"), 70)} for t in (j.get("talk") or [])
                if isinstance(t, dict) and t.get("id") in ("wei", "xiao", "hei") and t.get("say")]
        return {"talk": talk[:3]} if talk else None

    # ---------- 記錄 ----------
    def record(self, game, result, detail="", line=""):
        name = NAMES.get(game)
        if not name:
            return None
        result = result if result in RESULT_TW else "end"
        stats = self._get(KV_STATS, {})
        s = stats.setdefault(game, {"played": 0, "win": 0, "lose": 0, "draw": 0, "streak": 0, "best": 0})
        s["played"] += 1
        if result in ("win", "lose", "draw"):
            s[result] += 1
        s["streak"] = (s.get("streak", 0) + 1) if result == "win" else 0
        s["best"] = max(s.get("best", 0), s["streak"])
        s["last"] = time.time()
        self._set(KV_STATS, stats)

        detail = _clip(detail, 120).replace("她", "妳")      # 系統提示裡稱她「妳」
        now = time.time()
        log = self._get(KV_LOG, [])
        last = log[-1] if log else None
        # 同一款連續玩（15 分鐘內）就併成一筆「玩了幾局、幾勝幾敗」，不會把紀錄洗掉
        if last and last.get("game") == game and now - float(last.get("at", 0)) < 900:
            entry = last
        else:
            entry = {"game": game, "n": 0, "w": 0, "l": 0, "d": 0, "first": now}
            log.append(entry)
        entry["n"] = entry.get("n", 0) + 1
        k = {"win": "w", "lose": "l", "draw": "d"}.get(result)
        if k:
            entry[k] = entry.get(k, 0) + 1
        entry.update({"at": now, "result": result, "detail": detail})
        self._set(KV_LOG, log[-30:])

        who = self.owner
        res_txt = {"win": f"{who}贏了", "lose": "我贏了", "draw": "平手",
                   "end": "玩完了", "quit": f"{who}沒玩完就跑了"}[result]
        # 聊天紀錄：一局一行太洗版，快節奏的（井字棋、21點、剪刀石頭布、猜數字）同一款 10 分鐘內只寫一行
        notes = self._get("games_last_note", {})
        quick = game in ("ttt", "bj", "rps", "guess")
        if not quick or now - float(notes.get(game, 0)) >= 600 or line:
            mine = detail.replace("妳", "我")                  # 聊天紀錄是她自己說的話，用「我」
            note = f"（跟{who}玩了{name}，{res_txt}{('：' + mine) if mine else ''}）"
            try:
                self.memory.add_message(self.channel_id, "assistant", (note + (line or "")).strip()[:300])
                notes[game] = now
                self._set("games_last_note", notes)
            except Exception as e:
                print("[小遊戲] 寫聊天紀錄失敗：%s" % str(e)[:100])
        try:
            self.memory.record_event("game_play", self.channel_id, None, f"{name}：{res_txt}", log_message=False)
        except Exception:
            pass
        # 值得記很久的才進記憶星圖：第一次贏、連勝、冒險結局
        fish = getattr(self.service, "fish", None)
        if fish is not None:
            memo = None
            if result == "win" and s["win"] == 1:
                memo = f"{who}第一次在{name}贏了我"
            elif result == "win" and s["streak"] in (3, 5, 10):
                memo = f"{who}{name}連贏我 {s['streak']} 次"
            elif result == "lose" and s["lose"] == 1:
                memo = f"我第一次跟{who}玩{name}就贏了他"
            elif game in ("story", "mystery", "wolf") and detail and result != "quit":
                memo = f"跟{who}玩{name}：{detail}"
            if memo:
                try:
                    fish.remember(memo[:200], importance=0.55)
                except Exception:
                    pass
        try:
            nudge = getattr(self.service, "nudge", None)
            if nudge is not None:
                nudge.on_user()            # 他在陪她玩，不算已讀不回
        except Exception:
            pass
        return s

    # ---------- 系統提示 ----------
    def prompt_text(self):
        log = self._get(KV_LOG, [])
        now = time.time()
        recent = [x for x in log if now - float(x.get("at", 0)) < 3 * 86400][-6:]
        if not recent:
            return ""
        stats = self._get(KV_STATS, {})
        who = self.owner
        rows = []
        for x in recent:
            name = NAMES.get(x.get("game"), "小遊戲")
            n = int(x.get("n", 1) or 1)
            if n > 1:
                r = f"玩了 {n} 局（{who}贏 {x.get('w', 0)}、妳贏 {x.get('l', 0)}" + (f"、平手 {x['d']}" if x.get("d") else "") + "）"
            else:
                r = {"win": f"{who}贏", "lose": "妳贏", "draw": "平手", "end": "玩完", "quit": f"{who}中途跑掉"}.get(x.get("result"), "")
            rows.append(f"- {_ago(now - float(x['at']))}：{name}，{r}{('，最後一局：' + x['detail']) if x.get('detail') else ''}")
        tot = []
        for g, s in stats.items():
            if g in NAMES and (s.get("win") or s.get("lose")):
                tot.append(f"{NAMES[g]} {who}{s.get('win', 0)}勝{s.get('lose', 0)}敗")
        return (f"【最近跟{who}在手機上玩的小遊戲】\n" + "\n".join(rows) +
                (f"\n總戰績：{'、'.join(tot)}" if tot else "") +
                "\n聊天時可以自然提到（不服輸、炫耀、約他再玩），不用每次都講。")

    def install(self):
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            parts = []
            for fn in ((self.prompt_text if self.on else None),
                       (self.vpet.prompt_text if self.on and self.vpet else None),
                       (self.study.prompt_text if self.study else None)):
                if fn is None:
                    continue
                try:
                    t = fn()
                except Exception:
                    t = ""
                if t:
                    parts.append(t)
            return base + ("\n\n" + "\n\n".join(parts) if parts else "")
        svc._system = _system

    def snapshot(self):
        log = self._get(KV_LOG, [])
        return {"on": self.on, "ai": self.ai_on, "owner": self.owner, "budget": self.budget,
                "stats": self._get(KV_STATS, {}), "recent": list(reversed(log[-10:]))}


def register(app, games):
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok_web(request):
        return len(web_token) >= 16 and hmac.compare_digest(_tok(request).encode(), web_token.encode())

    def guard(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not games.on:
            return web.json_response({"error": "小遊戲關掉了（GAMES=0）"}, status=403)
        if not games.ready():
            return web.json_response({"error": "她還在醒來，等 10～30 秒"}, status=503)
        return None

    async def body(request):
        try:
            j = await request.json()
            return j if isinstance(j, dict) else {}
        except Exception:
            return {}

    async def get_info(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not games.on or not games.ready():
            return web.json_response({"on": games.on, "ai": games.ai_on, "stats": {}, "recent": []})
        return web.json_response(games.snapshot())

    async def post_say(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        sess = str(j.get("session", ""))[:40]
        phase = j.get("phase") if j.get("phase") in ("start", "mid", "end") else "mid"
        line, actions = await games.say(str(j.get("game", "")), str(j.get("event", "")), str(j.get("detail", "")), sess, phase)
        return web.json_response({"line": line, "actions": actions, "left": games.left(sess), "budget": games.budget})

    async def post_ai(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        kind = j.get("kind")
        if kind == "riddle":
            out = await games.riddle(j.get("recent") if isinstance(j.get("recent"), list) else [])
        elif kind == "judge":
            out = await games.judge(j.get("q"), j.get("a"), j.get("guess"))
        elif kind == "twenty":
            qa = j.get("qa") if isinstance(j.get("qa"), list) else []
            out = await games.twenty([x for x in qa if isinstance(x, dict)], bool(j.get("give_up")))
        elif kind in ("draw", "wolf", "mystery_new", "mystery_ask", "mystery_talk"):
            sess = str(j.get("session", ""))[:40]
            if not sess:
                return web.json_response({"error": "少了 session"}, status=400)
            if kind == "draw":
                got = None
                try:
                    import web_media
                    got = web_media.decode_data_url(j.get("image"), max_bytes=2 * 2 ** 20)
                    if got:
                        got = web_media.shrink(*got, side=512)
                except Exception as e:
                    print("[你畫我猜] 圖片讀不了：%s" % str(e)[:100])
                if not got:
                    return web.json_response({"error": "圖片讀不了"}, status=400)
                out = await games.draw_guess(sess, got, j.get("n", 1), j.get("hint", ""))
            elif kind == "wolf":
                out = await games.wolf_talk(sess, j)
            elif kind == "mystery_new":
                out = await games.mystery_new(sess, j.get("theme", ""))
            elif kind == "mystery_ask":
                out = await games.mystery_ask(sess, j.get("case"), str(j.get("target", "")), j.get("q", ""),
                                              j.get("found") if isinstance(j.get("found"), list) else [],
                                              j.get("qa") if isinstance(j.get("qa"), list) else [])
            else:
                out = await games.mystery_talk(sess, j.get("case"),
                                               j.get("found") if isinstance(j.get("found"), list) else [],
                                               str(j.get("accuse", "")))
            if out is None:
                return web.json_response({"error": "她現在想不出來（這局額度用完、AI 額度或網路）", "left": games.left(sess)}, status=503)
            out["left"] = games.left(sess)
            return web.json_response(out)
        elif kind == "story":
            try:
                turn = max(1, min(20, int(j.get("turn", 1))))
            except (TypeError, ValueError):
                turn = 1
            out = await games.story(j.get("theme"), j.get("summary"), j.get("last"), j.get("choice"), turn)
        else:
            return web.json_response({"error": "unknown kind"}, status=400)
        if out is None:
            return web.json_response({"error": "她現在想不出來（AI 額度或網路），等一下再試"}, status=503)
        return web.json_response(out)

    async def post_result(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        s = games.record(str(j.get("game", "")), str(j.get("result", "end")),
                         str(j.get("detail", "")), str(j.get("line", "")))
        if s is None:
            return web.json_response({"error": "unknown game"}, status=400)
        return web.json_response({"ok": True, "stats": s})

    app.router.add_get("/api/games", get_info)
    app.router.add_post("/api/games/say", post_say)
    app.router.add_post("/api/games/ai", post_ai)
    app.router.add_post("/api/games/result", post_result)
    if games.vpet is not None and games.on:
        import vpet
        vpet.register(app, games, games.vpet)
    if games.study is not None:
        import study
        study.register(app, games, games.study)
    print("小遊戲入口已啟用：/api/games")
