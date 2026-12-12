"""
Memory Manager：所有 AI 服務商共用的持久化記憶（SQLite）。

- messages ：聊天歷史（user / assistant）
- events   ：Bot 自身行為記憶（喝水、早晚安、主動聊天、日記）
- diary    ：日記索引（不用每次都去翻 Discord）
- pending  ：已收到但還沒回覆的訊息佇列
- kv       ：其他小資料

注意：Render 免費方案的磁碟不是永久的。持久化靠 backup.py 把資料庫備份到 Discord。
"""
import gzip
import os
import sqlite3
import tempfile
import time
import uuid
from datetime import datetime

import config as C

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    user_id INTEGER,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    discord_message_id INTEGER,
    created_at REAL NOT NULL,
    day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_ch ON messages(channel_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_day ON messages(day);

CREATE TABLE IF NOT EXISTS events(
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    channel_id INTEGER NOT NULL,
    message_id INTEGER,
    message_content TEXT NOT NULL,
    created_at REAL NOT NULL,
    delivery_status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(created_at);

CREATE TABLE IF NOT EXISTS diary(
    day TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    discord_message_id INTEGER,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pending(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    user_id INTEGER,
    discord_message_id INTEGER UNIQUE,
    content TEXT NOT NULL,
    attachment_url TEXT,
    attachment_mime TEXT,
    created_at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
"""

EVENT_LABELS = {
    "water_reminder": "向主人發送喝水提醒",
    "greeting_morning": "向主人發送早安",
    "greeting_night": "向主人發送晚安",
    "proactive_chat": "主動找主人聊天",
    "diary": "寫了今天的日記",
}


class MemoryManager:
    def __init__(self, path=":memory:", clock=time.time):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self.clock = clock
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.dirty = False

    # ---------- 基本工具 ----------
    @staticmethod
    def day_of(ts):
        return datetime.fromtimestamp(ts, C.TW).strftime("%Y-%m-%d")

    def today(self):
        return self.day_of(self.clock())

    def close(self):
        self.conn.close()

    def take_dirty(self):
        d, self.dirty = self.dirty, False
        return d

    # ---------- 聊天歷史 ----------
    def add_message(self, channel_id, role, content, user_id=None,
                    discord_message_id=None, ts=None):
        ts = ts or self.clock()
        with self.conn:
            self.conn.execute(
                "INSERT INTO messages(channel_id,user_id,role,content,discord_message_id,created_at,day) "
                "VALUES(?,?,?,?,?,?,?)",
                (channel_id, user_id, role, content, discord_message_id, ts, self.day_of(ts)),
            )
        self.dirty = True

    def recent_chat(self, channel_id, limit=C.HISTORY_LIMIT):
        rows = self.conn.execute(
            "SELECT role, content FROM messages WHERE channel_id=? ORDER BY id DESC LIMIT ?",
            (channel_id, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def messages_for_day(self, day, limit=40):
        rows = self.conn.execute(
            "SELECT role, content, created_at FROM messages WHERE day=? ORDER BY id DESC LIMIT ?",
            (day, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    # ---------- Bot 自身行為記憶 ----------
    def record_event(self, event_type, channel_id, message_id, content,
                     status="sent", log_message=True, ts=None):
        """記錄一次主動行為。成功發送的事件預設也會寫進聊天歷史，讓對話接得上。"""
        ts = ts or self.clock()
        eid = uuid.uuid4().hex
        with self.conn:
            self.conn.execute(
                "INSERT INTO events(event_id,event_type,channel_id,message_id,message_content,"
                "created_at,delivery_status) VALUES(?,?,?,?,?,?,?)",
                (eid, event_type, channel_id, message_id, content, ts, status),
            )
            if log_message and status == "sent":
                self.conn.execute(
                    "INSERT INTO messages(channel_id,user_id,role,content,discord_message_id,created_at,day) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (channel_id, None, "assistant", content, message_id, ts, self.day_of(ts)),
                )
        self.dirty = True
        return eid

    def recent_events(self, within_hours=C.EVENT_LOOKBACK_HOURS, limit=C.EVENT_MAX, now=None):
        """只取「成功發送」且在近期內的事件，數量有上限，不會無限塞進 Prompt。"""
        now = now or self.clock()
        rows = self.conn.execute(
            "SELECT * FROM events WHERE delivery_status='sent' AND created_at>=? "
            "ORDER BY created_at DESC LIMIT ?",
            (now - within_hours * 3600, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    @staticmethod
    def _when(ts, now):
        d = datetime.fromtimestamp(ts, C.TW)
        n = datetime.fromtimestamp(now, C.TW)
        delta = (n.date() - d.date()).days
        prefix = "今天" if delta == 0 else "昨天" if delta == 1 else d.strftime("%m/%d")
        return f"{prefix} {d.strftime('%H:%M')}"

    def format_events_block(self, now=None):
        now = now or self.clock()
        events = self.recent_events(now=now)
        if not events:
            return ""
        lines = ["【近期自身行為】"]
        for e in events:
            label = EVENT_LABELS.get(e["event_type"], "發送了訊息")
            content = e["message_content"].replace("\n", " ")
            if e["event_type"] == "diary" and len(content) > 40:
                content = content[:40] + "…"
            lines.append(f"{self._when(e['created_at'], now)}，我{label}：「{content}」")
        lines.append("（以上是我真正發送過的訊息；沒有列出的就是沒發生過，不要編造。）")
        return "\n".join(lines)

    # ---------- 待處理訊息佇列 ----------
    def enqueue_pending(self, channel_id, user_id, discord_message_id, content,
                        attachment_url=None, attachment_mime=None):
        """收到訊息先入佇列。同一則 Discord 訊息重複進來只會有一筆。"""
        with self.conn:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO pending(channel_id,user_id,discord_message_id,content,"
                "attachment_url,attachment_mime,created_at) VALUES(?,?,?,?,?,?,?)",
                (channel_id, user_id, discord_message_id, content,
                 attachment_url, attachment_mime, self.clock()),
            )
        self.dirty = True
        if cur.rowcount:
            return cur.lastrowid
        row = self.conn.execute(
            "SELECT id FROM pending WHERE discord_message_id=?", (discord_message_id,)
        ).fetchone()
        return row["id"] if row else None

    def get_pending(self, pid):
        row = self.conn.execute("SELECT * FROM pending WHERE id=?", (pid,)).fetchone()
        return dict(row) if row else None

    def claim_pending(self, pid):
        with self.conn:
            cur = self.conn.execute(
                "UPDATE pending SET status='processing' WHERE id=? AND status='pending'", (pid,)
            )
        return cur.rowcount > 0

    def release_pending(self, pid, max_attempts=C.PENDING_MAX_ATTEMPTS):
        """處理失敗：放回佇列、次數加一；超過上限就標記 failed（不再重試）。"""
        with self.conn:
            self.conn.execute(
                "UPDATE pending SET attempts=attempts+1, "
                "status=CASE WHEN attempts+1>=? THEN 'failed' ELSE 'pending' END WHERE id=?",
                (max_attempts, pid),
            )
        self.dirty = True

    def reset_processing(self):
        """重啟時，上次處理到一半的訊息放回佇列。"""
        with self.conn:
            self.conn.execute("UPDATE pending SET status='pending' WHERE status='processing'")

    def list_pending(self, max_age_hours=C.PENDING_MAX_AGE_HOURS, min_age_sec=0, limit=5):
        now = self.clock()
        rows = self.conn.execute(
            "SELECT * FROM pending WHERE status='pending' AND created_at>=? AND created_at<=? "
            "ORDER BY id LIMIT ?",
            (now - max_age_hours * 3600, now - min_age_sec, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def commit_exchange(self, channel_id, user_id, user_text, bot_text,
                        user_discord_id=None, bot_discord_id=None, pending_id=None):
        """回覆送出後，一次寫入：使用者訊息、Bot 回覆、並把佇列項目標記完成。"""
        ts = self.clock()
        day = self.day_of(ts)
        with self.conn:
            self.conn.execute(
                "INSERT INTO messages(channel_id,user_id,role,content,discord_message_id,created_at,day) "
                "VALUES(?,?,?,?,?,?,?)",
                (channel_id, user_id, "user", user_text, user_discord_id, ts, day),
            )
            if bot_text:
                self.conn.execute(
                    "INSERT INTO messages(channel_id,user_id,role,content,discord_message_id,created_at,day) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (channel_id, None, "assistant", bot_text, bot_discord_id, ts + 0.001, day),
                )
            if pending_id:
                self.conn.execute("UPDATE pending SET status='done' WHERE id=?", (pending_id,))
        self.dirty = True

    # ---------- 日記 ----------
    def has_diary(self, day):
        return self.conn.execute("SELECT 1 FROM diary WHERE day=?", (day,)).fetchone() is not None

    def save_diary(self, day, content, discord_message_id=None):
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO diary(day,content,discord_message_id,created_at) VALUES(?,?,?,?)",
                (day, content, discord_message_id, self.clock()),
            )
        self.dirty = True

    def recent_diaries(self, limit=40):
        rows = self.conn.execute(
            "SELECT day, content FROM diary ORDER BY day DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    # ---------- kv ----------
    def kv_get(self, key, default=None):
        row = self.conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def kv_set(self, key, value):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (key, value))
        self.dirty = True

    # ---------- 清理與備份 ----------
    def prune(self):
        cutoff = self.clock() - C.RETENTION_DAYS * 86400
        with self.conn:
            self.conn.execute("DELETE FROM messages WHERE created_at<?", (cutoff,))
            self.conn.execute("DELETE FROM events WHERE created_at<?", (cutoff,))
            self.conn.execute(
                "DELETE FROM pending WHERE status IN ('done','failed') AND created_at<?",
                (self.clock() - 2 * 86400,),
            )

    def is_empty(self):
        for table in ("messages", "events", "diary", "pending"):
            if self.conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                return False
        return True

    def export_gz(self):
        """把整個資料庫壓縮成 bytes（用 SQLite 內建備份 API，資料一致）。"""
        self.conn.commit()
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            dst = sqlite3.connect(tmp)
            try:
                self.conn.backup(dst)
            finally:
                dst.close()
            with open(tmp, "rb") as f:
                return gzip.compress(f.read())
        finally:
            os.remove(tmp)

    def import_gz(self, data):
        """用備份檔覆蓋目前資料庫內容（啟動還原用）。"""
        raw = gzip.decompress(data)
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with open(tmp, "wb") as f:
                f.write(raw)
            src = sqlite3.connect(tmp)
            try:
                self.conn.commit()
                src.backup(self.conn)
            finally:
                src.close()
        finally:
            os.remove(tmp)
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self.dirty = False