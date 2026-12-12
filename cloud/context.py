"""組出送給 AI 的上下文。所有服務商共用同一份，所以切換不會失憶。"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
from datetime import datetime

import config as C


def build_system_prompt(persona, memory_context, owner_name, events_block="",
                        meme_section="", stage_instructions="", now=None):
    now = now or datetime.now(C.TW)
    parts = [
        persona.strip(),
        (memory_context or "").strip(),
        f"【使用者資訊】你的主人是{owner_name}（你叫他{_PU}）。現在台灣時間 {now.strftime('%H:%M')}。",
        events_block,
        (meme_section or "").strip(),
        (stage_instructions or "").strip(),
    ]
    return "\n\n".join(p for p in parts if p)


def build_turns(memory, channel_id, user_text, limit=C.HISTORY_LIMIT):
    turns = memory.recent_chat(channel_id, limit)
    turns.append({"role": "user", "content": user_text})
    return turns