"""Discord 發送輔助。只用到 channel.send / reply / typing，方便用假物件測試。"""
import asyncio
import random

from text_utils import cut_at_sentence

DISCORD_LIMIT = 1900


async def send_like_human(channel, text, reply_to=None):
    """拆成最多 3 則短訊息，每則間隔 0.5~1.2 秒模擬打字。回傳送出的訊息清單。"""
    parts = [p.strip() for p in text.split("\n") if p.strip()][:3]
    sent = []
    for i, p in enumerate(parts):
        p = cut_at_sentence(p, DISCORD_LIMIT)
        async with channel.typing():
            await asyncio.sleep(random.uniform(0.5, 1.2))
        if i == 0 and reply_to is not None:
            sent.append(await reply_to.reply(p, mention_author=False))
        else:
            sent.append(await channel.send(p))
    return sent


async def send_scheduled(memory, channel, event_type, text, mention=""):
    """
    定時／主動訊息：送出後寫入 Bot 自身行為記憶（events），同時寫進聊天歷史。
    這樣主人回覆時，AI 才知道前一句是自己發的。送出失敗也會留下 failed 紀錄。
    """
    try:
        msg = await channel.send(mention + text)
    except Exception as e:
        print(f"⚠️ {event_type} 發送失敗：{str(e)[:120]}")
        memory.record_event(event_type, channel.id, None, text, status="failed", log_message=False)
        return None
    memory.record_event(event_type, channel.id, msg.id, text, status="sent", log_message=True)
    return msg