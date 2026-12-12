"""
ChatService：不依賴 Discord 的對話核心。

流程：收到訊息 → 先寫入待處理佇列（不會遺失）→ 組上下文（人設＋長期記憶＋自身行為＋聊天歷史）
→ 交給 AI Router → 回覆送出後才 commit（寫入聊天歷史、佇列標記完成）。
三家全部失敗時，訊息留在佇列裡，稍後由背景任務補回覆。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

import config as C
from ai_router import AllProvidersFailed, ChatRequest
from context import build_system_prompt
from text_utils import clean_reply, cut_at_sentence, extract_reply_parts


TW_TZ = timezone(timedelta(hours=8))
_WEEK = "一二三四五六日"


def now_text(owner_name=C.OWNER_NAME):
    """【現在時間】台灣時間（日期、星期、幾點），每次組系統提示都重算。"""
    n = datetime.now(TW_TZ)
    h = n.hour
    part = ("凌晨" if h < 5 else "早上" if h < 11 else "中午" if h < 13 else
            "下午" if h < 18 else "晚上")
    return ("【現在時間】台灣時間 %d年%d月%d日（星期%s）%s %d:%02d（24 小時制 %02d:%02d）。"
            "說早安晚安、吃飯、睡覺、星期幾、幾點這類事就照這個時間；%s沒問就不用特別報時。"
            % (n.year, n.month, n.day, _WEEK[n.weekday()], part, h % 12 or 12, n.minute,
               h, n.minute, owner_name))

STAGE_INSTRUCTIONS = f"""【舞台身體動作指令（僅在網頁模式使用）】
你現在有 Live2D 身體站在{_PU}的手機螢幕上，可以在回覆開頭或結尾自然加上 1～2 個動作指令來表現情緒與姿勢（不要加在句子正中間，也不要每次都加太多）：
- 【情緒|名字】可用：傲娇、害羞、生气、撒娇、惊讶、得意、委屈、嫌弃、好奇、困倦、慌乱、心动
- 【動作|名字】可用：捂嘴偷笑、托腮、半平举、高举、挥手打招呼、杂鱼晃手、扭腰、护胸防御
- 【手勢|名字】可用：摸下巴、打招呼、捧胸、垂手、捂嘴、托腮、侧平举、半平举、高举
- 【姿勢|名字】可用：竖手指、举手、狗尾草、默认手
- 【表情|名字】可用：脸红、爱心眼、屑屑眼、圈圈眼、流冷汗、流泪、兔牙、黑脸、黑框眼镜、单片眼镜、＞＜
- 【換裙|长/短】、【尾巴|开/关】、【轉身|16】
只寫括號指令本身（例如：【情緒|得意】【手勢|打招呼】），其餘文字維持正常口語對話。"""


class StickerGate:
    """貼圖要像真人：不是每句都傳，但聊得起來時常常會丟一張，而且不會連著傳。

    Render 環境變數（都可以不加）：
      STICKER_FREQ（0～100，預設 45）：冷卻過後，每一句有這麼多 % 的機會「可以考慮」傳貼圖；
        可以的時候，只要有一張跟這句話的情緒對得上，她就會傳。0＝她不會主動傳（你叫她傳還是會傳）。
      STICKER_GAP（預設 2）：傳完一張之後至少隔幾句才會再考慮（Discord 和手機共用同一個計數）。
    大約每 4～6 句會有一張；嫌多就把 STICKER_FREQ 調低，嫌少就調高。
    """
    GAP = 2

    def __init__(self):
        import os
        try:
            self.freq = max(0, min(100, int(float(os.getenv("STICKER_FREQ", "45") or 45))))
        except ValueError:
            self.freq = 45
        try:
            self.gap = max(0, int(float(os.getenv("STICKER_GAP", str(self.GAP)) or self.GAP)))
        except ValueError:
            self.gap = self.GAP
        self.since = self.gap          # 剛開機時可以傳

    def tick(self):
        """每次她要回一句之前呼叫：這一句能不能考慮傳貼圖。"""
        import random
        self.since += 1
        return (bool(getattr(C, "MEME_ENABLED", True)) and self.freq > 0
                and self.since > self.gap and random.random() * 100 < self.freq)

    def sent(self):
        self.since = 0

    @staticmethod
    def wrap(section):
        """把貼圖清單包上怎麼傳的說明。"""
        if not section:
            return ""
        return ("【貼圖】這一句可以傳一張貼圖。下面每張都寫了「圖上是什麼、什麼時候用」，圖裡的女生就是妳自己，"
                f"圖上寫的「用户」指的就是{_PU}。\n" + section +
                "\n先看說明再挑：只挑說明跟妳現在的情緒、這句話的氣氛真的對得上的那張（例如在吐槽就挑吐槽的、"
                "在撒嬌就挑撒嬌的），對得上就傳，像平常聊天隨手丟一張那樣；整張清單都對不上才不傳。"
                "要傳就在回覆最後加 [MEME:代號]，代號就是每一行最前面那串英數字（例如 s_25059335、2026_12_03_001811），照抄，一次最多一張；"
                "文字照常回，不要在文字裡描述貼圖。")


sticker_gate = StickerGate()     # Discord 和手機共用


# ---------- 共用的「剛剛聊了什麼」 ----------
# 以前每個地方只讀自己頻道的聊天紀錄：網頁／手機／桌面都寫在 TARGET_CHANNEL_ID，
# Discord 卻是讀「你傳訊息的那個頻道」（私訊或別的頻道就不是同一個 id），
# 所以 Discord 看不到網頁剛聊的內容。現在兩邊都讀「主要頻道＋最近 Discord 聊天的頻道」合在一起。
LAST_CHAT_KEY = "last_discord_chat_channel"


def remember_discord_channel(memory, channel_id):
    """Discord 一般對話時呼叫：記下最近是在哪個頻道聊，網頁那邊也會一起讀這個頻道。"""
    try:
        if channel_id and int(channel_id) != int(C.TARGET_CHANNEL_ID):
            if memory.kv_get(LAST_CHAT_KEY) != str(channel_id):
                memory.kv_set(LAST_CHAT_KEY, str(channel_id))
    except Exception as e:
        print(f"記錄聊天頻道失敗：{str(e)[:100]}")


def shared_recent(memory, channel_id, limit=None):
    """網頁、手機、桌面、Discord 共用的最近聊天紀錄（依時間排好，最舊的在前）。"""
    limit = limit or getattr(C, "HISTORY_LIMIT", 20)
    ids = {int(C.TARGET_CHANNEL_ID)}
    try:
        ids.add(int(channel_id))
    except (TypeError, ValueError):
        pass
    try:
        last = int(memory.kv_get(LAST_CHAT_KEY) or 0)
        if last:
            ids.add(last)
    except (TypeError, ValueError):
        pass
    try:
        ids = sorted(ids)
        marks = ",".join("?" * len(ids))
        rows = memory.conn.execute(
            f"SELECT role, content FROM messages WHERE channel_id IN ({marks}) "
            f"ORDER BY id DESC LIMIT ?",
            (*ids, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    except Exception as e:
        print(f"讀共用聊天紀錄失敗，改用單一頻道：{str(e)[:100]}")
        return memory.recent_chat(channel_id, limit)


def shared_turns(memory, channel_id, user_text, limit=None):
    turns = shared_recent(memory, channel_id, limit)
    turns.append({"role": "user", "content": user_text})
    return turns


# ---------- 🍚 「問過了、他也回答了」：她不會一直重複問你吃飯了沒 ----------
# 以前主動聊天、已讀不回的碎念、自拍配的那句話、摸她的反應……都是用 quick() 生成的，
# quick() 只給她人設＋「自己傳過什麼」，完全看不到你回了什麼。
# 所以她問「吃飯了沒」、你回「吃了」，過一陣子她主動找你時又問一次，看起來像失憶。
# 現在：quick() 也會附上「剛剛的聊天」；另外用規則（不花 AI）把「她問過、你答過」的生活小事整理出來，
# 每次組系統提示都放進去，叫她不要再問同一件事。
import re as _re
import time as _time

_TOPICS = [
    # (名稱, 關鍵字, 幾小時內算「剛問過」)
    ("吃飯", r"吃飯|吃了沒|吃了嗎|吃過了|吃過沒|吃什麼|吃啥|午餐|午飯|晚餐|晚飯|早餐|早飯|宵夜|餓不餓|餓了|吃東西|吃飽", 4),
    ("睡覺", r"睡了沒|睡了嗎|還不睡|幾點睡|去睡|睡覺|睡飽|睡得好", 10),
    ("喝水", r"喝水|喝了沒", 1.5),
    ("洗澡", r"洗澡|洗好澡", 6),
    ("下課下班", r"下課了|下班了|放學了|回家了沒|到家了", 5),
]
_ASK_RE = _re.compile(r"[？?]|沒[？?。～~]?$|嗎|了沒|呢")
_NOISE_RE = _re.compile(r"\[[^\]]*\]|【[^】]*】|<@!?\d+>")


def _clean_line(t, n=60):
    t = _NOISE_RE.sub("", str(t or "")).replace("\n", " ").strip()
    return t[:n] + ("…" if len(t) > n else "")


def _recent_rows(memory, hours=6, limit=40):
    ids = {int(C.TARGET_CHANNEL_ID)}
    try:
        last = int(memory.kv_get(LAST_CHAT_KEY) or 0)
        if last:
            ids.add(last)
    except (TypeError, ValueError):
        pass
    ids = sorted(ids)
    marks = ",".join("?" * len(ids))
    try:
        rows = memory.conn.execute(
            f"SELECT role, content, created_at FROM messages WHERE channel_id IN ({marks}) "
            f"AND created_at>=? ORDER BY id DESC LIMIT ?",
            (*ids, _time.time() - hours * 3600, limit),
        ).fetchall()
        return [(r["role"], r["content"] or "", float(r["created_at"] or 0)) for r in reversed(rows)]
    except Exception as e:
        print(f"讀最近聊天失敗：{str(e)[:100]}")
        return []


def answered_block(memory, owner_name=C.OWNER_NAME):
    """規則判斷（不花 AI）：最近她問過、他也回答過的生活小事。沒有就回空字串。"""
    rows = _recent_rows(memory, hours=10, limit=60)
    if not rows:
        return ""
    now = _time.time()
    found = {}
    for i, (role, text, ts) in enumerate(rows):
        for name, pat, hrs in _TOPICS:
            if now - ts > hrs * 3600 or not _re.search(pat, text):
                continue
            if role == "user":
                found[name] = ("他自己說過", text, ts)
                continue
            if not _ASK_RE.search(_clean_line(text, 200)):
                continue
            ans = next(((t, ts2) for r2, t, ts2 in rows[i + 1:i + 6]
                        if r2 == "user" and ts2 - ts < 3 * 3600 and _clean_line(t)), None)
            if ans:
                found[name] = ("妳問過「%s」，他回" % _clean_line(text, 40), ans[0], ans[1])
            else:
                found.setdefault(name, ("妳問過「%s」，他還沒回" % _clean_line(text, 40), "", ts))
    if not found:
        return ""
    lines = []
    for name, (how, said, ts) in found.items():
        hm = datetime.fromtimestamp(ts, TW_TZ).strftime("%H:%M")
        lines.append(f"- {name}（{hm}）：{how}" + (f"：「{_clean_line(said)}」" if said else ""))
    return (f"【最近問過的生活小事（不要再問一次）】\n" + "\n".join(lines) +
            f"\n{owner_name}已經回答過的就當作妳知道了，不要再問同一個問題（例如他說吃了，就別再問吃飯了沒）；"
            "要提可以接著聊（吃了什麼、好不好吃），或聊別的。他還沒回的也不要一直重問，換個話題或等他。")


def recent_chat_block(memory, owner_name=C.OWNER_NAME, hours=6, limit=10):
    """給 quick()：剛剛聊了什麼（精簡成幾行），讓主動傳的話接得上。"""
    rows = _recent_rows(memory, hours=hours, limit=limit)
    lines = []
    for role, text, ts in rows:
        t = _clean_line(text, 70)
        if not t:
            continue
        hm = datetime.fromtimestamp(ts, TW_TZ).strftime("%H:%M")
        lines.append(f"{hm} {'妳' if role == 'assistant' else owner_name}：{t}")
    if not lines:
        return ""
    return "【剛剛的聊天（最舊在前）】\n" + "\n".join(lines) + "\n（要接得上這些，不要重複問已經問過的事。）"


@dataclass
class Answer:
    pending_id: int
    channel_id: int
    user_id: Optional[int]
    user_text: str
    user_discord_id: Optional[int]
    text: str
    meme_key: Optional[str]
    provider: str
    model: str
    actions: list[str] = field(default_factory=list)


class ChatService:
    def __init__(self, memory, router, persona, owner_name=C.OWNER_NAME,
                 max_reply_chars=C.MAX_REPLY_CHARS):
        self.memory = memory
        self.router = router
        self.persona = persona
        self.owner_name = owner_name
        self.max_reply_chars = max_reply_chars
        self.memory_context = "這是你剛誕生的一天，還沒有過去的記憶。"
        self.fish = None          # 記憶星圖（fish_cloud.FishCloud），bot.py 會接上

    # ---------- 佇列 ----------
    def enqueue(self, channel_id, user_id, discord_message_id, text,
                attachment_url=None, attachment_mime=None):
        return self.memory.enqueue_pending(channel_id, user_id, discord_message_id, text,
                                           attachment_url, attachment_mime)

    def _system(self, meme_section="", stage_mode=False):
        return build_system_prompt(
            self.persona, self.memory_context, self.owner_name,
            events_block=self.memory.format_events_block(),
            meme_section=meme_section,
            stage_instructions=STAGE_INSTRUCTIONS if stage_mode else "",
        ) + "\n\n" + now_text(self.owner_name) + self._answered()

    def _answered(self):
        try:
            b = answered_block(self.memory, self.owner_name)
            return ("\n\n" + b) if b else ""
        except Exception as e:
            print(f"整理問過的事失敗：{str(e)[:100]}")
            return ""

    # ---------- 生成回覆 ----------
    async def answer(self, pending_id, image=None, meme_section="", stage_mode=False):
        """成功回傳 Answer；三家都失敗回傳 None（訊息留在佇列）。不會重複處理同一筆。"""
        row = self.memory.get_pending(pending_id)
        if row is None or not self.memory.claim_pending(pending_id):
            return None
        system = self._system(meme_section, stage_mode=stage_mode)
        if self.fish is not None:
            extra = self.fish.prompt(row["content"])          # 想起來的事＋怎麼記
            if extra:
                system += "\n\n" + extra
        if not stage_mode:
            remember_discord_channel(self.memory, row["channel_id"])
        turns = shared_turns(self.memory, row["channel_id"], row["content"])
        try:
            res = await self.router.generate(
                ChatRequest(system, turns, image=image, max_tokens=1000, temperature=0.9)
            )
        except AllProvidersFailed as e:
            print(f"⚠️ 所有 AI 服務商都失敗，訊息 {pending_id} 留在佇列：{str(e)[:150]}")
            self.memory.release_pending(pending_id)
            return None
        except Exception:
            self.memory.release_pending(pending_id)
            raise

        raw = res.text
        if self.fish is not None:
            raw, _ = self.fish.absorb(raw, "iPhone" if stage_mode else "Discord")
        text, meme_key, actions = extract_reply_parts(raw)
        text = await self._fit_length(text, system, turns)
        if not text and not meme_key:
            text = "我詞窮了啦。"
        return Answer(pending_id, row["channel_id"], row["user_id"], row["content"],
                      row["discord_message_id"], text, meme_key, res.provider, res.model,
                      actions=actions if stage_mode else [])

    async def _fit_length(self, text, system, turns):
        """太長就請 AI 重新生成精簡版，不拆成多則；還是太長才在句尾截斷。"""
        if len(text) <= self.max_reply_chars:
            return text
        try:
            res = await self.router.generate(ChatRequest(
                system + f"\n\n【長度限制】這次回覆必須在 {self.max_reply_chars // 2} 字以內，精簡重說。",
                turns, max_tokens=800, temperature=0.8,
            ))
            shorter, _ = clean_reply(self.fish.strip(res.text) if self.fish is not None else res.text)
            if shorter:
                text = shorter
        except Exception as e:
            print(f"精簡重寫失敗：{str(e)[:100]}")
        return cut_at_sentence(text, self.max_reply_chars)

    def commit(self, ans, bot_message_id=None):
        """回覆已送出：寫入聊天歷史並把佇列項目標記完成。"""
        self.memory.commit_exchange(
            ans.channel_id, ans.user_id, ans.user_text, ans.text,
            user_discord_id=ans.user_discord_id, bot_discord_id=bot_message_id,
            pending_id=ans.pending_id,
        )

    def abort(self, ans):
        """生成成功但送出失敗：放回佇列，之後重試。"""
        self.memory.release_pending(ans.pending_id)

    # ---------- 簡單生成（主動聊天、梗圖點評等）----------
    async def quick(self, prompt, max_tokens=100, router=None, include_events=True, chat=True):
        """chat=True：附上剛剛的聊天＋問過的事（主動傳訊息、碎念、摸她的反應才接得上，不會重問）。"""
        system = build_system_prompt(
            self.persona, self.memory_context, self.owner_name,
            events_block=self.memory.format_events_block() if include_events else "",
        ) + "\n\n" + now_text(self.owner_name)
        if chat:
            try:
                rc = recent_chat_block(self.memory, self.owner_name)
                if rc:
                    system += "\n\n" + rc
            except Exception as e:
                print(f"quick 讀聊天失敗：{str(e)[:100]}")
            system += self._answered()
        try:
            res = await (router or self.router).generate(ChatRequest(
                system, [{"role": "user", "content": prompt}],
                max_tokens=max_tokens, temperature=0.9,
            ))
        except AllProvidersFailed as e:
            print(f"quick 生成失敗：{str(e)[:120]}")
            return None
        text, _ = clean_reply(res.text)
        return text or None