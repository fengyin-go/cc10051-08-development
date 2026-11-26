"""发布证据与血缘排查的场景验证：领用 → 补证复核 → 范围冲突 → 撤回快照。

直接运行：.venv/bin/python tests/test_publish_evidence.py
进程内独立内存库，不影响运行中的服务。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import service_for  # noqa: E402
from app.services.golden_merge import GoldenMergeService  # noqa: E402
from app.services.golden_publish import GoldenPublishService  # noqa: E402
from app.services.lineage_graph import LineageGraphService  # noqa: E402

pub: GoldenPublishService = service_for("golden_publish")  # type: ignore[assignment]
merge: GoldenMergeService = service_for("golden_merge")  # type: ignore[assignment]
lineage: LineageGraphService = service_for("lineage_graph")  # type: ignore[assignment]

PUB1, PUB2, MERGE_C1 = 4, 5, 4
FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" | {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)


def main() -> int:
    # 初始：PUB1 只有 CRM 一条已确认关系，证据版 v1
    view = pub.publish_evidence_view(PUB1)
    check("PUB1 证据视图可打开", view["ok"])
    check("PUB1 初始只有 CRM 来源", [g["来源系统"] for g in view["来源"]] == ["CRM"])
    check("PUB1 证据版 v1", view["证据版"] == 1)

    # 批次隔离：同一合并对象的不同批次互不透传
    batches = {r["来源批次"] for g in view["来源"] for r in g["relations"]}
    check("PUB1 不含 PUB2 来源批次", not {"CRM-2026-10-A", "ERP-2026-10-A"} & batches)
    view2 = pub.publish_evidence_view(PUB2)
    batches2 = {r["来源批次"] for g in view2["来源"] for r in g["relations"]}
    check("PUB2 不含 PUB1 来源批次", "CRM-2026-09-A" not in batches2)

    # 调查员领用 PUB1 的 CRM 路径，尚未执行
    r = pub.claim_investigation(PUB1, "CRM", "调查员小赵")
    check("领用 CRM 路径成功", r["ok"], r.get("message"))
    order1 = r["order"]
    check("单号 INV-PUB1-1 / 证据版 v1 / 待执行",
          order1["单号"] == "INV-PUB1-1" and order1["证据版"] == 1 and order1["状态"] == "待执行")
    check("实际范围只含 CRM", [s["来源系统"] for s in order1["实际范围"]] == ["CRM"])
    check("重复领用被拒", not pub.claim_investigation(PUB1, "CRM", "调查员小赵")["ok"])

    # 重复送来的 CRM 关系不增加待排查记录数
    r = pub.register_evidence(PUB1, source_system="CRM", source_batch="CRM-2026-09-A",
                              merge_task_id=MERGE_C1, golden_id="GR-C1")
    check("重复 CRM 关系去重", r["ok"] and r.get("dedup"), r.get("message"))
    view = pub.publish_evidence_view(PUB1)
    check("待排查记录数不变", view["汇总"]["待排查记录数"] == 0)
    check("登记次数累计为 2", view["来源"][0]["relations"][0]["登记次数"] == 2)

    # 迟到的 ERP 补登：待复核，不发排查资格
    r = pub.register_evidence(PUB1, source_system="ERP", source_batch="ERP-2026-09-X",
                              merge_task_id=MERGE_C1, golden_id="GR-C1")
    erp_id = r["证据ID"]
    check("ERP 补登待复核、证据版不变", r["ok"] and r["证据版"] == 1, r.get("message"))
    check("待复核补证不能领用", not pub.claim_investigation(PUB1, "ERP", "调查员小赵")["ok"])

    # 审核员复核确认补证
    r = pub.review_evidence(PUB1, erp_id, "确认", "审核员老周")
    check("复核确认后证据版 v2", r["ok"] and r["证据版"] == 2, r.get("message"))

    # 重新打开证据视图：已领用与仅证据未领用同时列出
    view = pub.publish_evidence_view(PUB1)
    groups = {g["来源系统"]: g for g in view["来源"]}
    check("视图同时列出 CRM 与 ERP", set(groups) == {"CRM", "ERP"})
    check("CRM 已随单领用", groups["CRM"]["relations"][0]["领用单号"] == "INV-PUB1-1")
    check("ERP 仅证据未领用", groups["ERP"]["relations"][0]["领用状态"] == "未领用"
          and groups["ERP"]["relations"][0]["登记方式"] == "补登")

    # 原单范围冲突 + ERP 下一次在哪张单领到
    inv1 = view["排查单"][0]
    check("原单标记范围冲突", inv1["范围冲突"], inv1["冲突说明"])
    check("未覆盖关系是 ERP 且未领用",
          len(inv1["未覆盖关系"]) == 1 and inv1["未覆盖关系"][0]["领用状态"] == "未领用")
    check("ERP 下一次领到下一单", view["下一单号"] == "INV-PUB1-2")
    detail = pub.get_investigation(PUB1, inv1["id"])
    check("原单实际处理的关系只有 CRM",
          [s["来源系统"] for s in detail["order"]["实际范围"]] == ["CRM"])

    # 继续排查：领用 ERP 补证
    r = pub.claim_investigation(PUB1, "ERP", "调查员小赵")
    check("ERP 进 INV-PUB1-2 / 证据版 v2",
          r["ok"] and r["order"]["单号"] == "INV-PUB1-2" and r["order"]["证据版"] == 2)

    # 血缘关系图：实际受理范围概览，迟到补证不算已排查
    graph = lineage.build_publish_evidence_order(PUB1)
    accepted = graph["实际受理范围"]["已受理"]
    check("已受理含两张单", {a["单号"] for a in accepted} == {"INV-PUB1-1", "INV-PUB1-2"})
    check("待领用已清空", graph["实际受理范围"]["待领用"] == [])

    # 撤回边：写原因、不再用于新排查；已发出的原凭据照常可查
    r = pub.withdraw_evidence(PUB1, 1, "源系统确认该批次数据越权推送", "审核员老周")
    check("撤回成功并升证据版", r["ok"] and r["证据版"] == 3, r.get("message"))
    detail = pub.get_investigation(PUB1, inv1["id"])
    check("原单快照仍是当时结果", detail["order"]["实际范围"][0]["关系状态"] == "有效")
    check("原单附撤回原因", bool(detail["撤回说明"])
          and "越权推送" in detail["撤回说明"][0]["撤回原因"])

    # 合并模块从证据领用：关联来源登记与读取结果
    r = merge.claim_investigation_from_evidence(MERGE_C1)
    check("合并模块领用成功", r["ok"], r.get("message"))
    pub2_order = next(o for o in r["orders"] if o["发布批次"] == "PUB2")
    check("PUB2 单写入证据版和实际范围",
          pub2_order["证据版"] == 1 and {s["来源系统"] for s in pub2_order["实际范围"]} == {"CRM", "ERP"})
    check("关联来源登记", set(pub2_order["关联信息"]["来源登记"]) == {"CRM", "ERP"})
    check("关联读取结果", "复核结论" in pub2_order["关联信息"])

    # 排查单状态推进
    check("推进到排查中", pub.advance_investigation(PUB1, inv1["id"])["ok"])
    check("推进到已完成", pub.advance_investigation(PUB1, inv1["id"])["ok"])
    check("已完成不能再推进", not pub.advance_investigation(PUB1, inv1["id"])["ok"])

    # 未发布批次没有证据
    check("待发布批次无证据", not pub.publish_evidence_view(1)["ok"])

    print()
    if FAILURES:
        print(f"失败 {len(FAILURES)} 项：{FAILURES}")
        return 1
    print("全部场景验证通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
