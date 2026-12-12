"""
把 SQLite 備份到 Discord 頻道，啟動時從頻道還原。
Render 免費方案的磁碟不是永久的，所以資料真正的備份在 Discord 裡。

備份檔包含聊天紀錄，建議用 BACKUP_CHANNEL_ID 指到私人頻道。
沒設定時會傳到日記頻道（不影響日記讀取：日記只認「📖」開頭的訊息）。
"""
import io
from datetime import datetime

import config as C

BACKUP_MARK = "💾 whale-backup"


def _default_file(data, name):
    import discord
    return discord.File(io.BytesIO(data), filename=name)


async def upload_backup(channel, memory, bot_user_id, keep=C.BACKUP_KEEP, make_file=_default_file):
    """上傳最新備份，並只保留最近 keep 份。回傳備份檔大小（bytes）。"""
    memory.prune()
    data = memory.export_gz()
    stamp = datetime.now(C.TW).strftime("%Y-%m-%d %H:%M:%S")
    name = "whale-backup-" + stamp.replace(" ", "_").replace(":", "") + ".db.gz"
    await channel.send(content=f"{BACKUP_MARK} {stamp}", file=make_file(data, name))

    old = []
    async for msg in channel.history(limit=50):
        if msg.author.id == bot_user_id and msg.content.startswith(BACKUP_MARK):
            old.append(msg)
    for msg in old[keep:]:  # history 由新到舊
        try:
            await msg.delete()
        except Exception as e:
            print(f"刪除舊備份失敗：{str(e)[:80]}")
    return len(data)


async def restore_latest_backup(channel, memory, bot_user_id):
    """從最新的備份還原。找不到或檔案損毀會試下一份，全部失敗回傳 False。"""
    try:
        async for msg in channel.history(limit=50):
            if msg.author.id != bot_user_id or not msg.content.startswith(BACKUP_MARK):
                continue
            for att in msg.attachments:
                if att.filename.endswith(".db.gz"):
                    try:
                        memory.import_gz(await att.read())
                        return True
                    except Exception as e:
                        print(f"備份檔讀取失敗，試下一份：{str(e)[:80]}")
    except Exception as e:
        print(f"尋找備份失敗：{str(e)[:120]}")
    return False