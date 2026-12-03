from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        '''
        CREATE TABLE IF NOT EXISTS boards (
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          active TEXT NOT NULL DEFAULT '否'
        );
        CREATE TABLE IF NOT EXISTS probes (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          name TEXT NOT NULL,
          celsius REAL NOT NULL,
          alive TEXT NOT NULL DEFAULT '是',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tier_state (
          board_id INTEGER PRIMARY KEY,
          tier TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS budget (
          board_id INTEGER PRIMARY KEY,
          points_left INTEGER NOT NULL,
          points_cap INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cool_state (
          board_id INTEGER PRIMARY KEY,
          remain_sec INTEGER NOT NULL,
          forced TEXT NOT NULL DEFAULT '否',
          fan TEXT NOT NULL DEFAULT '怠速'
        );
        CREATE TABLE IF NOT EXISTS rules (
          id INTEGER PRIMARY KEY CHECK (id = 1),
          up_celsius REAL NOT NULL,
          down_celsius REAL NOT NULL,
          cool_seconds INTEGER NOT NULL,
          write_cost INTEGER NOT NULL,
          frozen TEXT NOT NULL DEFAULT '否',
          -- 改升档阈时若冷却未满，档位听谁：'冷却钉档' | '新阈即时'
          up_rule_voice TEXT NOT NULL DEFAULT '冷却钉档'
        );
        CREATE TABLE IF NOT EXISTS write_log (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          result TEXT NOT NULL,
          tier_seen TEXT NOT NULL,
          voice_seen TEXT NOT NULL DEFAULT '',
          budget_after INTEGER,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS load_log (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          action TEXT NOT NULL,
          delta_c REAL NOT NULL,
          result TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS inflight (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          state TEXT NOT NULL,
          tier_at_start TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '',
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verify_proj (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          kind TEXT NOT NULL,
          projection TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS store_kv (
          board_id INTEGER NOT NULL,
          key TEXT NOT NULL,
          value TEXT NOT NULL,
          PRIMARY KEY(board_id, key)
        );
        -- 升档阈改写拓印：每次成功保存升档阈留一行，供改前/改后对拍与重开回读
        CREATE TABLE IF NOT EXISTS rule_trace (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          up_before REAL NOT NULL,
          up_after REAL NOT NULL,
          voice TEXT NOT NULL,
          remain_before INTEGER NOT NULL,
          remain_after INTEGER NOT NULL,
          max_c REAL NOT NULL,
          tier_before TEXT NOT NULL,
          tier_after TEXT NOT NULL,
          cool_on TEXT NOT NULL,
          at TEXT NOT NULL
        );
        '''
    )
    # 旧库补列：升档阈听法（幂等）。
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(rules)")}
    if "up_rule_voice" not in cols:
        conn.execute(
            "ALTER TABLE rules ADD COLUMN up_rule_voice TEXT NOT NULL DEFAULT '冷却钉档'"
        )
    wcols = {r["name"] for r in conn.execute("PRAGMA table_info(write_log)")}
    if "voice_seen" not in wcols:
        conn.execute(
            "ALTER TABLE write_log ADD COLUMN voice_seen TEXT NOT NULL DEFAULT ''"
        )
