"""
💗 她會在你的訊息上按表情（Discord 的「反應」），像真人一樣：不是每則都按，看內容、看心情。

  * 完全不花 AI 額度：照你說的話挑（好笑 🤣、累 🫂、考試 🍀、吃東西 🤤、晚安 🌙、說她可愛 😳…）。
  * 有對上的話大約 1/3 會按；沒對上的偶爾按個 ❤️／👀；連續幾則內不會一直按。
  * 心情差、在鬧脾氣的時候不太按愛心，可能給你一個 🙄。
  * 傳照片給她，她比較常按（👀／😍／🤣）。

Render 環境變數（都可以不加）：
  REACT=0          整個關掉
  REACT_FREQ=35    對上關鍵字時按的機率（%）
  REACT_RANDOM=8   沒對上時隨手按的機率（%）
  REACT_GAP=2      按過之後，至少隔幾則才會再按
"""
import os
import random
import re

RULES = [
    # (關鍵字, 表情池) ── 由上往下比，第一個對上的就用
    (r"哈哈|笑死|XD|xd|好好笑|lol|噗|wwww|🤣|😂", ["🤣", "😂", "😆"]),
    (r"晚安|睡了|去睡|好睏|想睡", ["🌙", "😴", "💤"]),
    (r"早安|起床了|醒了", ["☀️", "🌅", "👋"]),
    (r"考試|期中|期末|報告|面試|比賽|作業", ["🍀", "💪", "🔥"]),
    (r"考完|做完|寫完|交了|過了|上岸|拿到|成功|贏了|及格", ["🎉", "👏", "🥳", "💯"]),
    (r"好累|累死|好煩|難過|不開心|心情不好|崩潰|哭|壓力|生病|不舒服|頭痛|發燒", ["🫂", "🥺", "💙"]),
    (r"可愛|好看|漂亮|喜歡妳|愛妳|想妳|喜歡你|愛你|想你|老婆", ["😳", "🥰", "💗", "❤️"]),
    (r"吃|好餓|晚餐|午餐|早餐|宵夜|飲料|奶茶|咖啡|點心|甜點|火鍋|拉麵", ["🤤", "😋", "🍜"]),
    (r"鯨魚|大肥魚|魚", ["🐋", "🐟", "😤"]),
    (r"遊戲|打電動|上分|排位|開黑", ["🎮", "🕹️"]),
    (r"謝謝|感謝|多謝|thx|thank", ["🥰", "💗", "☺️"]),
    (r"對不起|抱歉|sorry|我錯了", ["🫶", "😤", "🥺"]),
    (r"真的假的|不會吧|蛤|什麼！|！？|\?!|嚇死", ["😮", "👀", "😱"]),
    (r"媽媽|爸爸|家人|阿嬤|阿公", ["🥹", "💗"]),
    (r"下雨|好冷|好熱|颱風", ["☔", "🥶", "🥵"]),
]
_RULES = [(re.compile(p, re.I), pool) for p, pool in RULES]
SULKY = ["🙄", "😒", "😤"]
SOFT = ["❤️", "👀", "💙", "👍"]
PHOTO = ["👀", "😍", "🤣", "✨"]


def _int(k, d):
    try:
        return int(os.getenv(k, "").strip() or d)
    except ValueError:
        return d


class Reactor:
    def __init__(self, service=None):
        self.service = service
        self.since = 99                 # 距離上次按表情過了幾則

    @property
    def on(self):
        return os.getenv("REACT", "1").strip().lower() not in ("0", "false", "off", "no")

    def _mood(self):
        """回傳 (心情 0~100 或 None, 在鬧脾氣?)"""
        mv, sulky = None, False
        try:
            snap = self.service.body.mood_snapshot()
            mv = snap.get("mood") if snap else None
        except Exception:
            pass
        try:
            bond = getattr(self.service, "bond", None)
            st = bond._get() if bond is not None else None
            sulky = isinstance(st, dict) and st.get("mode") == "sulk"
        except Exception:
            pass
        return mv, sulky

    def pick(self, text, has_image=False):
        """回傳要按的表情（字串）或 None。每則你的訊息呼叫一次。"""
        self.since += 1
        if not self.on or self.since <= _int("REACT_GAP", 2):
            return None
        text = text or ""
        pool = None
        for rx, p in _RULES:
            if rx.search(text):
                pool = p
                break
        chance = _int("REACT_FREQ", 35)
        if pool is None and has_image:
            pool, chance = PHOTO, max(chance, 40)
        if pool is None:
            pool, chance = SOFT, _int("REACT_RANDOM", 8)
        if random.randint(1, 100) > chance:
            return None
        mv, sulky = self._mood()
        hearts = {"❤️", "💗", "🥰", "💙", "🫶", "😳", "🥹"}
        if sulky or (mv is not None and mv < 40):
            if random.random() < 0.5:
                return None                     # 心情差：懶得理
            pool = [e for e in pool if e not in hearts] or SULKY
        self.since = 0
        return random.choice(pool)
