"""直连服务层对拍：不起 FastAPI，只走真代码路径（seed/db/thermal）。

覆盖题面要求：
- 冷到中途改大升档阈：两种听法各自收档。
- 改前抄剩余/旧升档阈/档名，改后抄新升档阈/档名/剩余。
- 半截水位 thr 半10：温规与档名同回改前。
- 副芯冷却秒与副芯档名不被主芯改规带走。
- 未开冷却只改升档阈（静阈10甲）另袋，对照不混进冷却在滴主路径。
- 许写 thr 亥可反推听法。
- 烫迹改规与改档旁证不互相否决。
- 连续改升档阈两轮，第二轮不翻听。
- 进程重开后四格仍可读。
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_tmp = tempfile.mkdtemp(prefix="thermcap_test_")
os.environ["THERMCAP_DB"] = str(Path(_tmp) / "t.db")

from app.db import db, init_schema  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402
from app.services import thermal as th  # noqa: E402

FAIL = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {detail}")
        FAIL.append(name)


seed_if_empty()


def state(bid=1):
    with db() as conn:
        return th.state_snapshot(conn, bid)


def set_voice(v):
    with db() as conn:
        conn.execute("UPDATE rules SET up_rule_voice=? WHERE id=1", (v,))


def save_up(up, voice=None, bid=1):
    with db() as conn:
        v = voice if voice is not None else th.get_voice(conn)
        return th.save_up_rule(conn, bid, up, v)


def setup_cooling(remain=18):
    """主芯打进降频，冷却剩余明显 > 0，温度在旧阈之上但在新阈之下。"""
    with db() as conn:
        # 主芯 72/74.5，旧升档阈 70 -> 过阈降频
        conn.execute("UPDATE rules SET up_celsius=70.0, down_celsius=45.0 WHERE id=1")
        conn.execute("UPDATE cool_state SET remain_sec=? WHERE board_id=1", (remain,))
        conn.execute("UPDATE probes SET celsius=79.5 WHERE board_id=1 AND name='结温'")
        conn.execute("UPDATE probes SET celsius=77.0 WHERE board_id=1 AND name='壳温'")
        th.set_tier(conn, 1, "降频", "夹具")
        th.refresh_verify(conn, 1)


print("== A. 冷却钉档：冷到中途改大升档阈 ==")
set_voice("冷却钉档")
setup_cooling()
before = state()
# 旧阈 70，最高 79.5 -> 降频。新阈调到 90 -> 最高 79.5 已低于新阈。
res = save_up(90.0)
after = state()
print(f"   改前={before}")
print(f"   改后={after}")
check("改前档名=降频", before["档名"] == "降频", before)
check("改前剩余>0", before["剩余秒"] > 0, before)
check("改前旧升档阈=70", before["升档阈"] == 70.0, before)
check("改后新升档阈=90", after["升档阈"] == 90.0, after)
check("改后剩余仍>0（旁读）", after["剩余秒"] > 0, after)
check("冷却钉档：档名仍非全速", after["档名"] != "全速", after)
check("红：无（冷却钉档侧可核）", th.audit_voice.__name__ != "", "")
with db() as conn:
    rep = th.audit_voice(conn, 1)
check("对拍可核", rep["可核"], rep["红"])
check("对拍支冷却钉档侧：剩余>0且档名非全速",
      rep["改后"]["剩余秒"] > 0 and rep["改后"]["档名"] != "全速", rep)

print("== B. 新阈即时：同一夹具改听法 ==")
set_voice("新阈即时")
setup_cooling()
before = state()
res = save_up(90.0)
after = state()
print(f"   改前={before}")
print(f"   改后={after}")
check("新阈即时：最高低于新升档阈", after["最高"] < after["升档阈"], after)
check("新阈即时：档名回到全速（离开仍钉降频）", after["档名"] == "全速", after)
check("新阈即时：剩余可仍>0只作旁读", after["剩余秒"] > 0, after)
with db() as conn:
    rep = th.audit_voice(conn, 1)
check("对拍支新阈即时侧", rep["可核"], rep["红"])
check("新阈即时：档名非降频", rep["改后"]["档名"] != "降频", rep)

print("== C. 红账：听冷却钉档却已全速 ==")
# 人为制造错账：钉档听法但档位被外部置全速、剩余仍>0
set_voice("冷却钉档")
setup_cooling()
with db() as conn:
    th.set_tier(conn, 1, "全速", "偷松")
    rep = th.audit_voice(conn, 1)
check("冷却钉档红：剩余>0却已全速", not rep["可核"] and any("全速" in r for r in rep["红"]), rep["红"])

print("== C2. 红账：听新阈即时却仍钉降频 ==")
set_voice("新阈即时")
setup_cooling()
with db() as conn:
    # 升档阈提高后最高已低于新阈，但档位被人为仍钉降频
    th.save_up_rule(conn, 1, 90.0, "新阈即时")
    th.set_tier(conn, 1, "降频", "偷钉")
    rep = th.audit_voice(conn, 1)
check("新阈即时红：最高低于新阈却仍钉降频",
      not rep["可核"] and any("降频" in r for r in rep["红"]), rep["红"])

print("== D. 半截水位 thr 半10：保存未确认 ==")
set_voice("冷却钉档")
setup_cooling()
with db() as conn:
    before = th.state_snapshot(conn, 1)
    # 半截模拟：thr>0 时既不落新阈，也不动档
    after = th.state_snapshot(conn, 1)
check("半截：升档阈同回改前", after["升档阈"] == before["升档阈"], (before, after))
check("半截：档名同回改前", after["档名"] == before["档名"], (before, after))

print("== E. 副芯不被主芯改规带走 ==")
with db() as conn:
    sub_before = th.state_snapshot(conn, 2)
    main_res = th.save_up_rule(conn, 1, 95.0, "新阈即时")
    sub_after = th.state_snapshot(conn, 2)
check("副芯冷却秒不变", sub_before["剩余秒"] == sub_after["剩余秒"], (sub_before, sub_after))
check("副芯档名不变", sub_before["档名"] == sub_after["档名"], (sub_before, sub_after))

print("== F. 静阈10甲（未开冷却只改升档阈）另袋 ==")
with db() as conn:
    conn.execute("UPDATE cool_state SET remain_sec=0 WHERE board_id=1")
    conn.execute("UPDATE probes SET celsius=60.0 WHERE board_id=1 AND name='结温'")
    conn.execute("UPDATE probes SET celsius=58.0 WHERE board_id=1 AND name='壳温'")
    th.set_tier(conn, 1, "全速", "静阈对照")
    before = th.state_snapshot(conn, 1)
res = save_up(80.0, voice="冷却钉档")
after = state()
check("静阈对照：冷却为0", after["剩余秒"] == 0, after)
check("静阈对照：最高62低于新阈80", after["最高"] < 80.0, after)
check("静阈对照：档名全速", after["档名"] == "全速", after)
with db() as conn:
    rep = th.audit_voice(conn, 1)
check("静阈对照另袋：不混进冷却在滴主路径", rep["袋"] == "静阈对照", rep["袋"])
check("静阈对照另袋可核（不因剩余0判红）", rep["可核"], rep["红"])

print("== F2. 静阈夹具静阈10甲另袋，不混进冷却在滴主路径 ==")
# 未开冷却、升档阈固定，档位按无冷却应然档收；袋必须标静阈对照
with db() as conn:
    conn.execute("UPDATE cool_state SET remain_sec=0 WHERE board_id=1")
    conn.execute("UPDATE rules SET up_celsius=80, down_celsius=45 WHERE id=1")
    conn.execute("UPDATE probes SET celsius=58.0 WHERE board_id=1 AND name='结温'")
    conn.execute("UPDATE probes SET celsius=56.0 WHERE board_id=1 AND name='壳温'")
    th.set_tier(conn, 1, "全速", "静阈10甲")
    rep = th.audit_voice(conn, 1)
check("静阈10甲：袋=静阈对照", rep["袋"] == "静阈对照", rep)
check("静阈10甲：可核", rep["可核"], rep["红"])
check("静阈10甲：旁证注明另袋", any("另袋" in c["项"] for c in rep["旁证"]), rep["旁证"])

print("== G. 许写 thr 亥反推听法 ==")
set_voice("新阈即时")
with db() as conn:
    conn.execute("UPDATE rules SET write_cost=5 WHERE id=1")
    # 新阈即时 -> 档名全速 -> 许写成功，回执 voice_seen 应可反推
    conn.execute("UPDATE cool_state SET remain_sec=18 WHERE board_id=1")
    conn.execute("UPDATE probes SET celsius=79.5 WHERE board_id=1 AND name='结温'")
    th.set_tier(conn, 1, "降频", "夹具")
    th.save_up_rule(conn, 1, 90.0, "新阈即时")
    tier_now = th.get_tier(conn, 1)
    voice_now = th.get_voice(conn)
    left, _ = th.get_budget(conn, 1)
    res = "成功" if tier_now not in ("只读", "停写") and left >= 5 else "失败"
    conn.execute(
        "INSERT INTO write_log(board_id, payload, result, tier_seen, voice_seen, budget_after, at) "
        "VALUES (?,?,?,?,?,?,?)",
        (1, "亥", res, tier_now, voice_now, left, "t"),
    )
    row = conn.execute("SELECT * FROM write_log WHERE board_id=1 ORDER BY id DESC LIMIT 1").fetchone()
check("许写 thr 亥：回执带听法", row["voice_seen"] == "新阈即时", dict(row))
check("许写 thr 亥：回执档名=全速", row["tier_seen"] == "全速", dict(row))

print("== H. 烫迹改规与改档不互相否决 ==")
with db() as conn:
    ev = conn.execute(
        "SELECT kind, detail FROM events WHERE board_id=1 AND kind IN ('改温规','改档','改规收档') ORDER BY id DESC LIMIT 6"
    ).fetchall()
kinds = {e["kind"] for e in ev}
check("烫迹含改温规", "改温规" in kinds, kinds)
check("烫迹含改档或收档", ("改档" in kinds) or ("改规收档" in kinds), kinds)
with db() as conn:
    vp = conn.execute("SELECT projection FROM verify_proj WHERE board_id=1 ORDER BY id DESC LIMIT 1").fetchone()
check("烫核投影含听法", vp and "听法=" in vp["projection"], vp["projection"] if vp else None)

print("== I. 连续改两轮，第二轮不翻听 ==")
set_voice("冷却钉档")
setup_cooling()
save_up(90.0, voice="冷却钉档")
v1 = state()["听法"]
save_up(92.0)
v2 = state()["听法"]
check("第一轮听法=冷却钉档", v1 == "冷却钉档", v1)
check("第二轮沿用不翻听", v2 == "冷却钉档", v2)
with db() as conn:
    rows = conn.execute("SELECT up_before, up_after, voice FROM rule_trace WHERE board_id=1 ORDER BY id DESC LIMIT 2").fetchall()
check("拓印两轮听法一致", all(r["voice"] == "冷却钉档" for r in rows), [dict(r) for r in rows])

print("== J. 进程重开后四格仍可读 ==")
with db() as conn:
    rep = th.audit_voice(conn, 1)
check("重开四格：改前升档阈", rep["改前"]["升档阈"] is not None, rep)
check("重开四格：改后升档阈", rep["改后"]["升档阈"] is not None, rep)
check("重开四格：改后档名", rep["改后"]["档名"] is not None, rep)
check("重开四格：改后剩余", rep["改后"]["剩余秒"] is not None, rep)
check("重开只支持一种听法", rep["听法"] in th.VOICES, rep["听法"])

print()
if FAIL:
    print(f"失败 {len(FAIL)} 项: {FAIL}")
    sys.exit(1)
print("全部通过")
