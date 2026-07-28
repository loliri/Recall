import sqlite3
from collections import namedtuple
from typing import List

from config import db_path

# Define the structure of a database entry using namedtuple
Entry = namedtuple("Entry", ["timestamp", "monitor_index", "app", "title", "text"])
Snapshot = namedtuple("Snapshot", ["timestamp", "monitor_count"])


def _ensure_entries_schema(conn: sqlite3.Connection) -> None:
    """确保 entries 表使用当前 schema，必要时迁移旧数据。"""
    cursor = conn.cursor()
    table_exists = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'entries'"
    ).fetchone()

    if not table_exists:
        cursor.execute(
            """CREATE TABLE entries (
                   timestamp INTEGER NOT NULL,
                   monitor_index INTEGER NOT NULL DEFAULT 0,
                   app TEXT NOT NULL,
                   title TEXT NOT NULL,
                   text TEXT NOT NULL DEFAULT '',
                   PRIMARY KEY (timestamp, monitor_index)
               )"""
        )
        conn.commit()
        return

    columns = [row[1] for row in cursor.execute("PRAGMA table_info(entries)").fetchall()]
    desired_columns = ["timestamp", "monitor_index", "app", "title", "text"]
    if columns == desired_columns:
        return

    cursor.execute("ALTER TABLE entries RENAME TO entries_old")
    cursor.execute(
        """CREATE TABLE entries (
               timestamp INTEGER NOT NULL,
               monitor_index INTEGER NOT NULL DEFAULT 0,
               app TEXT NOT NULL,
               title TEXT NOT NULL,
               text TEXT NOT NULL DEFAULT '',
               PRIMARY KEY (timestamp, monitor_index)
           )"""
    )

    if "monitor_index" in columns:
        cursor.execute(
            """INSERT INTO entries (timestamp, monitor_index, app, title)
               SELECT timestamp, monitor_index, app, title FROM entries_old"""
        )
    else:
        cursor.execute(
            """INSERT INTO entries (timestamp, monitor_index, app, title)
               SELECT timestamp, 0, app, title FROM entries_old"""
        )

    cursor.execute("DROP TABLE entries_old")
    conn.commit()


def create_db() -> None:
    """创建 entries 和 monitor_snapshots 表（如不存在）。"""
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            _ensure_entries_schema(conn)
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS monitor_snapshots (
                       timestamp INTEGER PRIMARY KEY,
                       monitor_count INTEGER NOT NULL
                   )"""
            )
            conn.commit()
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON entries (timestamp DESC)"
            )
            conn.commit()
    except sqlite3.Error as e:
        print(f"Database error during table creation: {e}")


def get_all_entries() -> List[Entry]:
    """获取所有 entries，按时间戳倒序。"""
    entries: List[Entry] = []
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT timestamp, monitor_index, app, title, text FROM entries ORDER BY timestamp DESC"
            )
            results = cursor.fetchall()
            for row in results:
                entries.append(
                    Entry(
                        timestamp=row["timestamp"],
                        monitor_index=row["monitor_index"],
                        app=row["app"],
                        title=row["title"],
                        text=row["text"] if row["text"] is not None else "",
                    )
                )
    except sqlite3.Error as e:
        print(f"Database error while fetching all entries: {e}")
    return entries


def get_timestamps() -> List[int]:
    """获取所有时间戳，按倒序。"""
    timestamps: List[int] = []
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT timestamp FROM entries ORDER BY timestamp DESC")
            results = cursor.fetchall()
            timestamps = [result[0] for result in results]
    except sqlite3.Error as e:
        print(f"Database error while fetching timestamps: {e}")
    return timestamps


def insert_entry(
    timestamp: int, monitor_index: int, app: str, title: str, text: str = ""
) -> bool:
    """插入一条截图记录（屏幕变化事件）。冲突时忽略。"""
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO entries (timestamp, monitor_index, app, title, text)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(timestamp, monitor_index) DO NOTHING""",
                (timestamp, monitor_index, app, title, text),
            )
            conn.commit()
            return cursor.rowcount > 0
    except sqlite3.Error as e:
        print(f"Database error during insertion: {e}")
    return False


def insert_monitor_snapshot(timestamp: int, monitor_count: int) -> None:
    """记录某时间戳下系统实际连接的显示器数量。冲突时忽略。"""
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR IGNORE INTO monitor_snapshots (timestamp, monitor_count) VALUES (?, ?)",
                (timestamp, monitor_count),
            )
            conn.commit()
    except sqlite3.Error as e:
        print(f"Database error during monitor snapshot insertion: {e}")


def get_monitor_snapshots() -> List[Snapshot]:
    """获取所有 monitor_snapshots，按时间戳倒序。"""
    results: List[Snapshot] = []
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                "SELECT timestamp, monitor_count FROM monitor_snapshots ORDER BY timestamp DESC"
            )
            for row in cursor.fetchall():
                results.append(
                    Snapshot(
                        timestamp=row["timestamp"],
                        monitor_count=row["monitor_count"],
                    )
                )
    except sqlite3.Error as e:
        print(f"Database error while fetching monitor snapshots: {e}")
    return results


def delete_old_entries(cutoff_timestamp: int) -> int:
    """删除时间戳早于 cutoff 的 entries 与 monitor_snapshots 记录。"""
    deleted_count: int = 0
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM entries WHERE timestamp < ?", (cutoff_timestamp,)
            )
            deleted_count = cursor.rowcount
            cursor.execute(
                "DELETE FROM monitor_snapshots WHERE timestamp < ?",
                (cutoff_timestamp,),
            )
            conn.commit()
            if deleted_count > 0:
                print(f"Deleted {deleted_count} old database entries")
    except sqlite3.Error as e:
        print(f"Database error during deletion: {e}")
    return deleted_count


def cleanup_orphaned_entries(screenshots_path: str) -> int:
    """删除文件不存在的数据库记录（孤立记录）。"""
    import os
    deleted_count = 0
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            # 获取所有entries
            cursor.execute("SELECT timestamp, monitor_index FROM entries")
            all_entries = cursor.fetchall()

            orphaned = []
            for ts, mi in all_entries:
                avif = os.path.join(screenshots_path, f"{ts}_{mi}.avif")
                webp = os.path.join(screenshots_path, f"{ts}_{mi}.webp")
                # AVIF 或 WebP 任一存在即视为非孤立（兼容新旧格式）
                if not (os.path.exists(avif) or os.path.exists(webp)):
                    orphaned.append((ts, mi))

            # 删除孤立记录
            for ts, mi in orphaned:
                cursor.execute(
                    "DELETE FROM entries WHERE timestamp = ? AND monitor_index = ?",
                    (ts, mi)
                )
                deleted_count += 1

            # 清理没有任何entries的snapshots
            cursor.execute("""
                DELETE FROM monitor_snapshots
                WHERE timestamp NOT IN (SELECT DISTINCT timestamp FROM entries)
            """)

            conn.commit()
            if deleted_count > 0:
                print(f"Cleaned up {deleted_count} orphaned database entries")
    except Exception as e:
        print(f"Error during orphaned entries cleanup: {e}")
    return deleted_count
