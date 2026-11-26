"""发布证据与血缘排查领域逻辑：按发布批次维护来源关系证据、复核补证并领用排查单。

数据链路位置：金记录发布的治理扩展层。发布批次确认后，把汇入合并任务的
各来源系统关系登记为发布证据；调查员按证据领用带范围的排查单（血缘证据单）。
迟到的源关系补登后必须复核确认，才进入可领用集合；排查单冻结生成时的
证据版与实际范围，之后撤回的边保留原因、不再用于新排查。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.store import store

EVIDENCE_TABLE = "publish_evidence"
ORDER_TABLE = "investigation_order"
META_TABLE = "publish_evidence_meta"

REVIEW_CONFIRMED = "已确认"
REVIEW_PENDING = "待复核"
REVIEW_REJECTED = "已驳回"
REL_VALID = "有效"
REL_WITHDRAWN = "已撤回"
CLAIM_NONE = "未领用"
CLAIM_DONE = "已领用"
ORDER_FLOW = ["待执行", "排查中", "已完成"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(r.get("id", 0)) for r in rows), default=0) + 1


def relation_key(row: dict[str, Any]) -> tuple:
    """关系键：发布批次+来源系统+来源批次+合并任务+金记录，判重与批次隔离都靠它。"""
    return (
        int(row.get("发布批次ID", 0)),
        str(row.get("来源系统", "")),
        str(row.get("来源批次", "")),
        int(row.get("合并任务ID", 0)),
        str(row.get("金记录", "")),
    )


def evidence_rows(publish_id: int) -> list[dict[str, Any]]:
    """只取本批次的证据关系：同一合并对象的后续批次关系不能冒充前一版来源。"""
    return [r for r in store.rows(EVIDENCE_TABLE) if int(r.get("发布批次ID", 0)) == publish_id]


def _meta(publish_id: int) -> dict[str, Any]:
    metas = store.rows(META_TABLE)
    for meta in metas:
        if int(meta.get("发布批次ID", 0)) == publish_id:
            return meta
    meta = {"发布批次ID": publish_id, "证据版": 0}
    metas.append(meta)
    return meta


def current_version(publish_id: int) -> int:
    return int(_meta(publish_id).get("证据版", 0))


def _bump_version(publish_id: int) -> int:
    meta = _meta(publish_id)
    meta["证据版"] = int(meta.get("证据版", 0)) + 1
    return int(meta["证据版"])


def _claimable(row: dict[str, Any]) -> bool:
    """可领用 = 有效 + 已确认 + 未领用；待复核补证与已撤回关系都进不了新排查。"""
    return (
        row.get("关系状态") == REL_VALID
        and row.get("复核状态") == REVIEW_CONFIRMED
        and row.get("领用状态") == CLAIM_NONE
    )


def _relation_label(row: dict[str, Any]) -> str:
    return f"{row.get('来源系统', '')}/{row.get('来源批次', '')}→{row.get('合并任务', '')}"


def distinct_relations(publish_id: int) -> list[dict[str, Any]]:
    """按关系键去重：重复送来的同源关系只累计登记次数，不增加待排查记录数。"""
    merged: dict[tuple, dict[str, Any]] = {}
    for row in evidence_rows(publish_id):
        key = relation_key(row)
        if key in merged:
            merged[key]["登记次数"] = int(merged[key].get("登记次数", 1)) + int(row.get("登记次数", 1))
        else:
            merged[key] = {**row, "登记次数": int(row.get("登记次数", 1))}
    return sorted(merged.values(), key=lambda r: (str(r.get("来源系统", "")), int(r.get("id", 0))))


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """领用时冻结的关系快照：排查单之后查询到的「当时结果」就是它。"""
    return {
        "证据ID": row.get("id"),
        "来源系统": row.get("来源系统", ""),
        "来源批次": row.get("来源批次", ""),
        "合并任务ID": row.get("合并任务ID"),
        "合并任务": row.get("合并任务", ""),
        "金记录": row.get("金记录", ""),
        "关系状态": row.get("关系状态", ""),
        "复核状态": row.get("复核状态", ""),
        "快照时间": _now(),
    }


def _orders(publish_id: int) -> list[dict[str, Any]]:
    return [o for o in store.rows(ORDER_TABLE) if int(o.get("发布批次ID", 0)) == publish_id]


def _next_order_no(publish_id: int, batch_name: str) -> str:
    return f"INV-{batch_name}-{len(_orders(publish_id)) + 1}"


def order_summary(order: dict[str, Any]) -> dict[str, Any]:
    """排查单概要：对照当前证据标出范围冲突，说明哪些已确认关系不在本单。"""
    publish_id = int(order.get("发布批次ID", 0))
    scope_keys = {
        (str(s.get("来源系统", "")), str(s.get("来源批次", "")),
         int(s.get("合并任务ID", 0)), str(s.get("金记录", "")))
        for s in order.get("实际范围", [])
    }
    uncovered = []
    for rel in distinct_relations(publish_id):
        if rel.get("关系状态") != REL_VALID or rel.get("复核状态") != REVIEW_CONFIRMED:
            continue
        key = (str(rel.get("来源系统", "")), str(rel.get("来源批次", "")),
               int(rel.get("合并任务ID", 0)), str(rel.get("金记录", "")))
        if key not in scope_keys:
            uncovered.append({
                "关系": _relation_label(rel),
                "领用状态": rel.get("领用状态", ""),
                "领用单号": rel.get("领用单号", ""),
            })
    version_now = current_version(publish_id)
    conflict = bool(uncovered) and int(order.get("证据版", 0)) < version_now
    return {
        "id": order.get("id"),
        "单号": order.get("单号", ""),
        "证据版": order.get("证据版", 0),
        "当前证据版": version_now,
        "状态": order.get("状态", ""),
        "范围关系数": len(order.get("实际范围", [])),
        "创建人": order.get("创建人", ""),
        "创建时间": order.get("创建时间", ""),
        "范围冲突": conflict,
        "冲突说明": (f"证据版已升至 v{version_now}，{len(uncovered)} 条已确认关系未纳入本单"
                    if conflict else ""),
        "未覆盖关系": uncovered,
    }


def build_evidence_view(publish_id: int) -> dict[str, Any]:
    """发布证据视图：按来源分组展示审核结果，已领用与仅证据未领用的关系同时列出。"""
    batch = store.find("golden_publish", publish_id)
    if batch is None:
        return {"ok": False, "message": f"发布批次 {publish_id} 不存在或已归档"}
    if batch.get("status") != "已发布":
        return {"ok": False, "message": "发布批次未确认发布，暂无发布证据"}
    relations = distinct_relations(publish_id)
    sources: dict[str, list[dict[str, Any]]] = {}
    for rel in relations:
        sources.setdefault(str(rel.get("来源系统", "")), []).append(rel)
    source_groups = []
    for src in sorted(sources):
        rels = sources[src]
        source_groups.append({
            "来源系统": src,
            "审核结果": (REVIEW_PENDING if any(r.get("复核状态") == REVIEW_PENDING for r in rels)
                       else REVIEW_CONFIRMED),
            "关系数": len(rels),
            "已领用": sum(1 for r in rels if r.get("领用状态") == CLAIM_DONE),
            "可领用": sum(1 for r in rels if _claimable(r)),
            "待复核": sum(1 for r in rels if r.get("复核状态") == REVIEW_PENDING),
            "relations": rels,
        })
    orders = [order_summary(o) for o in sorted(_orders(publish_id), key=lambda o: int(o.get("id", 0)))]
    summary = {
        "关系总数": len(relations),
        "有效关系": sum(1 for r in relations if r.get("关系状态") == REL_VALID),
        "已撤回": sum(1 for r in relations if r.get("关系状态") == REL_WITHDRAWN),
        "待复核补证": sum(1 for r in relations if r.get("复核状态") == REVIEW_PENDING),
        "已领用": sum(1 for r in relations if r.get("领用状态") == CLAIM_DONE),
        "待排查记录数": sum(1 for r in relations if _claimable(r)),
    }
    return {
        "ok": True,
        "发布批次ID": publish_id,
        "发布批次": batch.get("发布批次", ""),
        "实体编码": batch.get("实体编码", ""),
        "批次状态": batch.get("status", ""),
        "版本标识": batch.get("版本标识", ""),
        "证据版": current_version(publish_id),
        "下一单号": _next_order_no(publish_id, str(batch.get("发布批次", ""))),
        "来源": source_groups,
        "汇总": summary,
        "排查单": orders,
    }


def register_relation(
    publish_id: int,
    *,
    source_system: str,
    source_batch: str,
    merge_task_id: int,
    golden_id: str = "",
    register_kind: str = "补登",
    operator: str = "",
) -> dict[str, Any]:
    """登记来源关系：重复送来的同源关系并入现有证据；补登进入待复核，不发排查资格。"""
    batch = store.find("golden_publish", publish_id)
    if batch is None:
        return {"ok": False, "message": f"发布批次 {publish_id} 不存在或已归档"}
    if batch.get("status") != "已发布":
        return {"ok": False, "message": "发布批次未确认发布，不能登记发布证据"}
    if not source_system or not source_batch:
        return {"ok": False, "message": "来源系统与来源批次不能为空"}
    merge = store.find("golden_merge", int(merge_task_id))
    if merge is None:
        return {"ok": False, "message": f"合并任务 {merge_task_id} 不存在，来源关系必须挂到中间合并关系"}
    golden = golden_id or str(merge.get("合并结果", ""))
    key = (publish_id, source_system, source_batch, int(merge_task_id), golden)
    for row in evidence_rows(publish_id):
        if relation_key(row) == key and row.get("关系状态") == REL_VALID:
            row["登记次数"] = int(row.get("登记次数", 1)) + 1
            row["最近送达时间"] = _now()
            return {"ok": True, "dedup": True, "证据ID": row.get("id"),
                    "message": "重复送来的来源关系已并入现有证据，待排查记录数不变"}
    rows = store.rows(EVIDENCE_TABLE)
    row = {
        "id": _next_id(rows),
        "发布批次ID": publish_id,
        "发布批次": batch.get("发布批次", ""),
        "来源系统": source_system,
        "来源批次": source_batch,
        "合并任务ID": int(merge_task_id),
        "合并任务": merge.get("合并任务", ""),
        "金记录": golden,
        "登记方式": register_kind,
        "复核状态": REVIEW_PENDING if register_kind == "补登" else REVIEW_CONFIRMED,
        "复核人": "",
        "复核时间": "",
        "关系状态": REL_VALID,
        "撤回原因": "",
        "撤回时间": "",
        "领用状态": CLAIM_NONE,
        "领用单号": "",
        "登记次数": 1,
        "登记时间": _now(),
        "最近送达时间": _now(),
        "登记人": operator,
    }
    rows.append(row)
    if register_kind == "补登":
        return {"ok": True, "dedup": False, "证据ID": row["id"], "证据版": current_version(publish_id),
                "message": "源关系已补登，需复核确认补证后才发出包含新增路径的排查资格"}
    version = _bump_version(publish_id)
    return {"ok": True, "dedup": False, "证据ID": row["id"], "证据版": version,
            "message": f"来源关系已登记并纳入证据版 v{version}"}


def review_relation(publish_id: int, evidence_id: int, decision: str, reviewer: str = "审核员") -> dict[str, Any]:
    """复核补证：确认后证据版 +1 并开放领用；驳回则不纳入排查范围。"""
    row = next((r for r in evidence_rows(publish_id) if int(r.get("id", 0)) == evidence_id), None)
    if row is None:
        return {"ok": False, "message": f"证据关系 {evidence_id} 不存在于发布批次 {publish_id}"}
    if row.get("复核状态") != REVIEW_PENDING:
        return {"ok": False, "message": "仅待复核的补证需要复核"}
    row["复核人"] = reviewer
    row["复核时间"] = _now()
    if decision == "确认":
        row["复核状态"] = REVIEW_CONFIRMED
        version = _bump_version(publish_id)
        return {"ok": True, "证据版": version,
                "message": f"补证已复核确认，证据版升至 v{version}，可领用排查"}
    row["复核状态"] = REVIEW_REJECTED
    return {"ok": True, "message": "补证已驳回，不纳入排查范围"}


def withdraw_relation(publish_id: int, evidence_id: int, reason: str, operator: str = "") -> dict[str, Any]:
    """撤回关系：写明原因，不再用于新排查；已发出的排查单快照不受影响。"""
    row = next((r for r in evidence_rows(publish_id) if int(r.get("id", 0)) == evidence_id), None)
    if row is None:
        return {"ok": False, "message": f"证据关系 {evidence_id} 不存在于发布批次 {publish_id}"}
    if row.get("关系状态") != REL_VALID:
        return {"ok": False, "message": "仅有效关系可撤回"}
    row["关系状态"] = REL_WITHDRAWN
    row["撤回原因"] = reason or "未填写撤回原因"
    row["撤回时间"] = _now()
    row["撤回人"] = operator
    version = _bump_version(publish_id)
    claimed_by = str(row.get("领用单号", ""))
    note = f"；已发出的排查单 {claimed_by} 快照照常可查" if claimed_by else ""
    return {"ok": True, "证据版": version,
            "message": f"关系已撤回（{row['撤回原因']}），不再用于新排查{note}"}


def create_investigation(
    publish_id: int,
    *,
    operator: str = "调查员",
    source_system: str | None = None,
    merge_task_id: int | None = None,
    links: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """领用证据生成排查单（血缘证据单）：写入证据版与实际范围，范围生成后不可改。"""
    batch = store.find("golden_publish", publish_id)
    if batch is None:
        return {"ok": False, "message": f"发布批次 {publish_id} 不存在或已归档"}
    if batch.get("status") != "已发布":
        return {"ok": False, "message": "发布批次未确认发布，不能发起排查"}
    candidates = [
        r for r in evidence_rows(publish_id)
        if _claimable(r)
        and (source_system is None or r.get("来源系统") == source_system)
        and (merge_task_id is None or int(r.get("合并任务ID", 0)) == int(merge_task_id))
    ]
    if not candidates:
        return {"ok": False, "message": "没有可领用的有效证据关系（需已确认、有效且未领用）"}
    version = current_version(publish_id)
    order_no = _next_order_no(publish_id, str(batch.get("发布批次", "")))
    scope = [_snapshot(r) for r in candidates]
    orders = store.rows(ORDER_TABLE)
    order = {
        "id": _next_id(orders),
        "单号": order_no,
        "发布批次ID": publish_id,
        "发布批次": batch.get("发布批次", ""),
        "证据版": version,
        "实际范围": scope,
        "状态": ORDER_FLOW[0],
        "创建人": operator,
        "创建时间": _now(),
        "关联信息": links or {},
    }
    orders.append(order)
    for row in candidates:
        row["领用状态"] = CLAIM_DONE
        row["领用单号"] = order_no
    return {"ok": True, "order": order,
            "message": f"排查单 {order_no}（血缘证据单）已生成：证据版 v{version}，实际范围 {len(scope)} 条"}


def list_investigations(publish_id: int) -> dict[str, Any]:
    batch = store.find("golden_publish", publish_id)
    if batch is None:
        return {"ok": False, "message": f"发布批次 {publish_id} 不存在或已归档"}
    orders = sorted(_orders(publish_id), key=lambda o: int(o.get("id", 0)))
    return {"ok": True, "发布批次": batch.get("发布批次", ""),
            "排查单": [order_summary(o) for o in orders]}


def get_investigation(publish_id: int, order_id: int) -> dict[str, Any]:
    """查询排查单当时结果：返回冻结快照；之后撤回的边附原因说明。"""
    order = next((o for o in _orders(publish_id) if int(o.get("id", 0)) == order_id), None)
    if order is None:
        return {"ok": False, "message": f"排查单 {order_id} 不存在于发布批次 {publish_id}"}
    withdrawn_notes = []
    for snap in order.get("实际范围", []):
        current = next(
            (r for r in evidence_rows(publish_id) if int(r.get("id", 0)) == int(snap.get("证据ID", 0))),
            None,
        )
        if current is not None and current.get("关系状态") == REL_WITHDRAWN:
            withdrawn_notes.append({
                "关系": _relation_label(current),
                "撤回原因": current.get("撤回原因", ""),
                "说明": "该边已撤回，不再用于新排查；本单保留当时结果",
            })
    return {"ok": True, "order": order, "summary": order_summary(order), "撤回说明": withdrawn_notes}


def advance_investigation(publish_id: int, order_id: int) -> dict[str, Any]:
    """推进排查单状态：待执行 → 排查中 → 已完成。"""
    order = next((o for o in _orders(publish_id) if int(o.get("id", 0)) == order_id), None)
    if order is None:
        return {"ok": False, "message": f"排查单 {order_id} 不存在于发布批次 {publish_id}"}
    index = ORDER_FLOW.index(order.get("状态", ORDER_FLOW[0])) if order.get("状态") in ORDER_FLOW else 0
    if index >= len(ORDER_FLOW) - 1:
        return {"ok": False, "message": "排查单已完成，无需推进"}
    order["状态"] = ORDER_FLOW[index + 1]
    return {"ok": True, "状态": order["状态"],
            "message": f"排查单 {order['单号']} 已推进到「{order['状态']}」"}


def build_publish_lineage(publish_id: int) -> dict[str, Any]:
    """发布血缘展示：列全来源及中间合并关系，给出实际受理范围概览。

    已受理只统计排查单真正领用的关系；迟到的补证即使已确认，
    在未领用前也只算「待领用」，不能算成已排查。
    """
    batch = store.find("golden_publish", publish_id)
    if batch is None:
        return {"ok": False, "message": f"发布批次 {publish_id} 不存在或已归档"}
    if batch.get("status") != "已发布":
        return {"ok": False, "message": "发布批次未确认发布，暂无发布血缘"}
    batch_name = str(batch.get("发布批次", ""))
    relations = distinct_relations(publish_id)
    nodes: dict[str, dict[str, Any]] = {batch_name: {"id": batch_name, "类型": "发布批次"}}
    edges: list[dict[str, Any]] = []
    merge_names: set[str] = set()
    for rel in relations:
        src_node = f"{rel.get('来源系统', '')}/{rel.get('来源批次', '')}"
        merge_node = str(rel.get("合并任务", ""))
        merge_names.add(merge_node)
        nodes.setdefault(src_node, {"id": src_node, "类型": "来源"})
        nodes.setdefault(merge_node, {"id": merge_node, "类型": "合并任务"})
        edges.append({
            "上游": src_node,
            "下游": merge_node,
            "关系状态": rel.get("关系状态", ""),
            "复核状态": rel.get("复核状态", ""),
            "领用状态": rel.get("领用状态", ""),
            "领用单号": rel.get("领用单号", ""),
            "撤回原因": rel.get("撤回原因", ""),
        })
    for merge_node in sorted(merge_names):
        edges.append({"上游": merge_node, "下游": batch_name, "关系状态": REL_VALID,
                      "复核状态": "", "领用状态": "", "领用单号": "", "撤回原因": ""})
    scope_nodes = {batch_name, *merge_names}
    registered = [
        {"血缘边标识": e.get("血缘边标识", ""), "上游节点": e.get("上游节点", ""),
         "下游节点": e.get("下游节点", ""), "status": e.get("status", "")}
        for e in store.rows("lineage_graph")
        if e.get("下游节点") in scope_nodes or e.get("上游节点") in scope_nodes
    ]
    orders = sorted(_orders(publish_id), key=lambda o: int(o.get("id", 0)))
    accepted = [
        {"单号": o.get("单号", ""), "状态": o.get("状态", ""), "证据版": o.get("证据版", 0),
         "关系": [_relation_label(s) for s in o.get("实际范围", [])]}
        for o in orders
    ]
    pending_claim = [_relation_label(r) for r in relations if _claimable(r)]
    return {
        "ok": True,
        "发布批次ID": publish_id,
        "发布批次": batch_name,
        "证据版": current_version(publish_id),
        "节点": list(nodes.values()),
        "边": edges,
        "登记血缘边": registered,
        "实际受理范围": {
            "已受理": accepted,
            "待领用": pending_claim,
            "待复核补证": [_relation_label(r) for r in relations if r.get("复核状态") == REVIEW_PENDING],
            "已撤回": [{"关系": _relation_label(r), "撤回原因": r.get("撤回原因", "")}
                      for r in relations if r.get("关系状态") == REL_WITHDRAWN],
        },
        "血缘证据单预览": {
            "下一单号": _next_order_no(publish_id, batch_name),
            "可领用关系数": len(pending_claim),
            "可领用关系": pending_claim,
        },
    }
