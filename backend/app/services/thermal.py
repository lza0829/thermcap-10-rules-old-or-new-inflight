from __future__ import annotations
import sqlite3
from app.services.common import TIERS, now

# 升档阈改写时，冷却未满这一拍“档位听谁”的两种听法。
VOICES = ("冷却钉档", "新阈即时")
DEFAULT_VOICE = "冷却钉档"

STRICT = {"全速": 0, "降频": 1, "只读": 2, "停写": 3}


def active_board_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT id FROM boards WHERE active='是' LIMIT 1").fetchone()
    if not row:
        raise RuntimeError("无活动板芯")
    return int(row["id"])


def get_tier(conn: sqlite3.Connection, board_id: int) -> str:
    row = conn.execute("SELECT tier FROM tier_state WHERE board_id=?", (board_id,)).fetchone()
    return row["tier"] if row else "全速"


def get_budget(conn: sqlite3.Connection, board_id: int) -> tuple[int, int]:
    row = conn.execute("SELECT points_left, points_cap FROM budget WHERE board_id=?", (board_id,)).fetchone()
    return (int(row["points_left"]), int(row["points_cap"])) if row else (0, 0)


def get_rules(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM rules WHERE id=1").fetchone()


def max_probe_c(conn: sqlite3.Connection, board_id: int) -> float:
    row = conn.execute(
        "SELECT MAX(celsius) AS c FROM probes WHERE board_id=? AND alive='是'",
        (board_id,),
    ).fetchone()
    return float(row["c"] or 0.0)


def add_event(conn: sqlite3.Connection, board_id: int, kind: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO events(board_id, kind, detail, at) VALUES (?,?,?,?)",
        (board_id, kind, detail, now()),
    )


def set_tier(conn: sqlite3.Connection, board_id: int, tier: str, detail: str) -> None:
    if tier not in TIERS:
        raise ValueError("未知档位")
    conn.execute(
        "INSERT INTO tier_state(board_id, tier, at) VALUES (?,?,?) "
        "ON CONFLICT(board_id) DO UPDATE SET tier=excluded.tier, at=excluded.at",
        (board_id, tier, now()),
    )
    add_event(conn, board_id, "改档", f"{tier}|{detail}")


def get_cool(conn: sqlite3.Connection, board_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT remain_sec, forced, fan FROM cool_state WHERE board_id=?", (board_id,)
    ).fetchone()


def get_voice(conn: sqlite3.Connection) -> str:
    rules = get_rules(conn)
    if rules and "up_rule_voice" in rules.keys():
        v = rules["up_rule_voice"]
        return v if v in VOICES else DEFAULT_VOICE
    return DEFAULT_VOICE


def refresh_verify(conn: sqlite3.Connection, board_id: int) -> None:
    tier = get_tier(conn, board_id)
    left, cap = get_budget(conn, board_id)
    c = max_probe_c(conn, board_id)
    cool = get_cool(conn, board_id)
    rules = get_rules(conn)
    up = f"{float(rules['up_celsius']):.1f}" if rules else "-"
    voice = get_voice(conn)
    remain = cool["remain_sec"] if cool else 0
    proj = (
        f"档位={tier};探温最高={c:.1f};升档阈={up};听法={voice};"
        f"预算={left}/{cap};冷却秒={remain};急冷={cool['forced'] if cool else '否'}"
    )
    conn.execute("DELETE FROM verify_proj WHERE board_id=?", (board_id,))
    conn.execute(
        "INSERT INTO verify_proj(board_id, kind, projection, at) VALUES (?,?,?,?)",
        (board_id, "综合", proj, now()),
    )


def tier_by_temp(
    c: float, cur: str, up: float, down: float, remain: int, voice: str,
    immediate: bool = False,
) -> tuple[str, str]:
    """按当前温度与规则算出应落档位与原因；不改库。

    冷却钉档：冷却剩余 > 0 时档位不得比降频更松（全速被钉回降频），
    新升档阈只作旁读，不因新阈下“当前温不够升”而松回全速。
    新阈即时：按最高温与新升档阈/降档阈的即时可核关系收档，可到全速，
    冷却剩余只作旁读。改规这一拍 immediate=True：只要最高温低于新升档阈，
    就不许仍钉降频，须落与探温匹配的更松可核档（全速）。
    """
    hot = c >= up + 15
    mid = c >= up + 5
    over = c >= up
    pin = remain > 0 and voice == "冷却钉档"
    if hot:
        return "停写", f"高温{c:.1f}"
    if mid:
        return "只读", f"高温{c:.1f}"
    if over:
        if STRICT[cur] < STRICT["降频"]:
            return "降频", f"过阈{c:.1f}"
        return cur, f"过阈{c:.1f}已不松"
    # 最高温低于升档阈
    if pin:
        # 冷却钉档：不得因新阈回全速，保持降频或更严
        if STRICT[cur] < STRICT["降频"]:
            return "降频", f"冷却{remain}钉降频"
        return cur, f"冷却{remain}仍钉{cur}"
    if voice == "新阈即时" or immediate:
        # 新阈即时：与探温匹配的更松可核档，可到全速
        return "全速", f"新阈下{c:.1f}"
    # 静阈对照（未开冷却/冷却已滴完）：守住降档阈迟滞
    if c <= down and STRICT[cur] > STRICT["全速"]:
        return "全速", f"冷却后{c:.1f}"
    return cur, f"阈间{c:.1f}"


def maybe_auto_tier(conn: sqlite3.Connection, board_id: int) -> None:
    rules = get_rules(conn)
    if rules and rules["frozen"] == "是":
        return
    collect_tier(conn, board_id, "温规自动")


def collect_tier(conn: sqlite3.Connection, board_id: int, reason: str = "", immediate: bool = False) -> dict:
    """按当前听法收档，返回落档与原因。只在档位确实变化时写库。"""
    rules = get_rules(conn)
    c = max_probe_c(conn, board_id)
    cur = get_tier(conn, board_id)
    cool = get_cool(conn, board_id)
    remain = int(cool["remain_sec"]) if cool else 0
    voice = get_voice(conn)
    up = float(rules["up_celsius"])
    down = float(rules["down_celsius"])
    target, why = tier_by_temp(c, cur, up, down, remain, voice, immediate=immediate)
    if target != cur:
        set_tier(conn, board_id, target, f"{reason}|听法={voice}|{why}")
    return {"改前档": cur, "档位": target, "原因": why}


def state_snapshot(conn: sqlite3.Connection, board_id: int) -> dict:
    cool = get_cool(conn, board_id)
    rules = get_rules(conn)
    return {
        "升档阈": float(rules["up_celsius"]) if rules else None,
        "档名": get_tier(conn, board_id),
        "剩余秒": int(cool["remain_sec"]) if cool else None,
        "最高": max_probe_c(conn, board_id),
        "听法": get_voice(conn),
    }


def audit_voice(conn: sqlite3.Connection, board_id: int) -> dict:
    """改前改后四格读拓印；旁证按**当前活状态**核，避免活账被外部改动后仍判可核。"""
    rows = conn.execute(
        "SELECT * FROM rule_trace WHERE board_id=? ORDER BY id DESC LIMIT 2", (board_id,)
    ).fetchall()
    rules = get_rules(conn)
    voice = get_voice(conn)
    live = state_snapshot(conn, board_id)
    cool = get_cool(conn, board_id)
    if cool is None or not rows:
        pre = post = live
    else:
        trace = dict(rows[0])
        pre = {
            "升档阈": trace["up_before"],
            "档名": trace["tier_before"],
            "剩余秒": trace["remain_before"],
            "最高": trace["max_c"],
            "听法": trace["voice"],
        }
        post = {
            "升档阈": trace["up_after"],
            "档名": trace["tier_after"],
            "剩余秒": trace["remain_after"],
            "最高": trace["max_c"],
            "听法": trace["voice"],
        }
    checks = []
    red = []
    # 分袋：冷却在滴主路径按听法核；冷却为0（静阈对照袋）按温度关系核，不要求剩余>0。
    cool_on = live["剩余秒"] is not None and live["剩余秒"] > 0
    if cool_on:
        if voice == "冷却钉档":
            checks.append({"项": "冷却钉档·剩余大于0", "成": True})
            if live["档名"] != "全速":
                checks.append({"项": "冷却钉档·档名非全速", "成": True})
            else:
                checks.append({"项": "冷却钉档·档名非全速", "成": False})
                red.append("剩余仍大于0却已全速，不得声称贯彻冷却钉档")
        elif voice == "新阈即时":
            up = float(live["升档阈"])
            if live["最高"] < up:
                checks.append({"项": "新阈即时·最高低于新升档阈", "成": True})
            else:
                checks.append({"项": "新阈即时·最高低于新升档阈", "成": False})
                red.append("新阈即时侧需最高低于新升档阈")
            if live["档名"] != "降频":
                checks.append({"项": "新阈即时·档名已离开仍钉降频", "成": True})
            else:
                checks.append({"项": "新阈即时·档名已离开仍钉降频", "成": False})
                red.append("新阈即时侧仍钉降频但最高已低于新升档阈")
    else:
        # 静阈10甲对照袋：冷却剩余为0，按无冷却时的应然档核当前档是否可核
        checks.append({"项": "静阈对照·冷却为0另袋", "成": True})
        rules = get_rules(conn)
        up = float(live["升档阈"])
        down = float(rules["down_celsius"]) if rules else 45.0
        expect, _why = tier_by_temp(
            live["最高"], live["档名"], up, down, 0, "静阈"
        )
        if live["档名"] == expect:
            checks.append({"项": "静阈对照·档名与应然档一致", "成": True})
        else:
            checks.append({"项": "静阈对照·档名与应然档一致", "成": False})
            red.append(f"静阈对照袋档名{live['档名']}与应然档{expect}不一致")
    if live["剩余秒"] is None:
        red.append("缺冷却剩余读数")
    return {
        "听法": voice,
        "冷却在滴": cool_on,
        "袋": "冷却在滴主路径" if cool_on else "静阈对照",
        "活状态": live,
        "改前": pre,
        "改后": post,
        "拓印": [dict(r) for r in reversed(rows)],
        "旁证": checks,
        "红": red,
        "可核": len(red) == 0,
    }


def save_up_rule(conn: sqlite3.Connection, board_id: int, up_celsius: float, voice: str) -> dict:
    """改升档阈 + 按所选听法收档 + 拓印，同一事务内完成。

    返回改前/改后四格与收档结果，供端点与对拍共用。调用方负责事务提交/回滚。
    """
    if voice not in VOICES:
        raise ValueError("未知听法")
    before = state_snapshot(conn, board_id)
    conn.execute(
        "UPDATE rules SET up_celsius=?, up_rule_voice=? WHERE id=1",
        (float(up_celsius), voice),
    )
    add_event(conn, board_id, "改温规", f"up_celsius=?|听法={voice}")
    moved = collect_tier(conn, board_id, "改升档阈", immediate=True)
    after = state_snapshot(conn, board_id)
    conn.execute(
        "INSERT INTO rule_trace(board_id, up_before, up_after, voice, remain_before, "
        "remain_after, max_c, tier_before, tier_after, cool_on, at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            board_id, before["升档阈"], after["升档阈"], voice,
            before["剩余秒"], after["剩余秒"], after["最高"],
            before["档名"], after["档名"],
            "是" if after["剩余秒"] and after["剩余秒"] > 0 else "否",
            now(),
        ),
    )
    add_event(
        conn, board_id, "改规收档",
        f"听法={voice}|改前档={before['档名']}|改后档={after['档名']}"
        f"|新升档阈={after['升档阈']}|剩余={after['剩余秒']}",
    )
    refresh_verify(conn, board_id)
    return {"听法": voice, "改前": before, "改后": after, "收档": moved}
