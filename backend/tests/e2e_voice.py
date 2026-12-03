#!/usr/bin/env python3
"""HTTP 端到端冒烟：走题面走法，两种听法各一遍 + 半截 + 许写 + 副芯 + 重开。"""
import json
import sys
import urllib.parse
import urllib.request

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18910/api"
FAIL = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + ("" if cond else f"  {detail}"))
    if not cond:
        FAIL.append(name)


def req(path, body=None, method=None):
    url = B + urllib.parse.quote(path, safe="/")
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, method=method or ("POST" if body is not None else "GET"))
    r.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(r) as resp:
        return json.loads(resp.read().decode())


print("== A. 冷却钉档：冷到中途改大升档阈 ==")
# 主芯打进降频，冷却剩余明显>0（种子已 12s、阈70、降频）
live0 = req("/对拍")["对拍"]["活状态"]
print("   改前活状态", json.dumps(live0, ensure_ascii=False))
req("/温规", {"up_celsius": 90, "up_rule_voice": "冷却钉档"})
d = req("/对拍")["对拍"]
print("   改前", json.dumps(d["改前"], ensure_ascii=False))
print("   改后", json.dumps(d["改后"], ensure_ascii=False))
check("改前档名=降频", d["改前"]["档名"] == "降频", d["改前"])
check("改前剩余>0", d["改前"]["剩余秒"] > 0, d["改前"])
check("改前旧升档阈", d["改前"]["升档阈"] == 70.0, d["改前"])
check("改后新升档阈=90", d["改后"]["升档阈"] == 90.0, d["改后"])
check("改后档名仍非全速", d["改后"]["档名"] != "全速", d["改后"])
check("改后剩余只作旁读(仍>0)", d["改后"]["剩余秒"] > 0, d["改后"])
check("对拍可核", d["可核"], d["红"])
check("旁证支钉档侧", d["活状态"]["剩余秒"] > 0 and d["活状态"]["档名"] != "全速", d["活状态"])

print("== B. 新阈即时：同一最高温、更大升档阈 ==")
d = req("/温规", {"up_celsius": 90, "up_rule_voice": "新阈即时"})
r = req("/对拍")["对拍"]
print("   改前", json.dumps(r["改前"], ensure_ascii=False))
print("   改后", json.dumps(r["改后"], ensure_ascii=False))
check("新阈即时：改后档名=全速", r["改后"]["档名"] == "全速", r["改后"])
check("新阈即时：最高低于新升档阈", r["活状态"]["最高"] < r["活状态"]["升档阈"], r["活状态"])
check("新阈即时：对拍可核", r["可核"], r["红"])

print("== C. 许写 thr 亥反推听法 ==")
w = req("/许写", {"payload": "亥"})
check("许写成功(全速档)", str(w["结果"]).startswith("成功"), w)
check("许写回执带听法=新阈即时", w["听法"] == "新阈即时", w)
wl = req("/许写")["回执"][0]
check("回执档名=全速", wl["tier_seen"] == "全速", wl)
check("回执听法=新阈即时", wl["voice_seen"] == "新阈即时", wl)

print("== D. 半截 thr 半10 ==")
h = req("/对拍/半截", {"thr": 10, "up_celsius": 99, "up_rule_voice": "冷却钉档"})
check("半截=真", h["半截"] is True, h)
check("升档阈同回", h["升档阈同回"], h)
check("档名同回", h["档名同回"], h)
check("半截后温规升档阈未变", h["温规"]["up_celsius"] == 90.0, h["温规"])

print("== E. 副芯不被主芯改规带走 ==")
sub_before = req("/冷却")["冷却"]  # 当前是主芯
req("/板芯/切换", {"board_id": 2})
sub_before = req("/冷却")["冷却"]
sub_tier_before = req("/档位")["档位"]
req("/板芯/切换", {"board_id": 1})
req("/温规", {"up_celsius": 95, "up_rule_voice": "冷却钉档"})
req("/板芯/切换", {"board_id": 2})
sub_after = req("/冷却")["冷却"]
sub_tier_after = req("/档位")["档位"]
check("副芯冷却秒不变", sub_before["remain_sec"] == sub_after["remain_sec"], (sub_before, sub_after))
check("副芯档名不变", sub_tier_before == sub_tier_after, (sub_tier_before, sub_tier_after))
req("/板芯/切换", {"board_id": 1})

print("== F. 烫迹改规与改档不互相否决 ==")
ev = req("/烫迹")["事件"]
kinds = {e["kind"] for e in ev}
check("烫迹含改温规", "改温规" in kinds, kinds)
check("烫迹含改规收档", "改规收档" in kinds, kinds)
vp = req("/烫核")["投影"][0]["projection"]
check("烫核投影含听法", "听法=" in vp, vp)
check("烫核投影含新升档阈", "升档阈=" in vp, vp)

print("== G. 静阈10甲：未开冷却只改升档阈，另袋 ==")
req("/急冷", {})  # POST 急冷，冷却秒归0
s = req("/对拍")["对拍"]
check("静阈对照：冷却=0", s["活状态"]["剩余秒"] == 0, s["活状态"])
check("静阈对照：改后档名可核", s["活状态"]["档名"] in ("全速", "降频", "只读", "停写"), s["活状态"])

print()
if FAIL:
    print(f"失败 {len(FAIL)}: {FAIL}")
    sys.exit(1)
print("E2E 全部通过")
