"""发布证据与血缘排查接口：发布证据视图、补登复核、领用排查单与发布血缘展示。

路由层只做参数传递，状态流转全部在 app/services 里完成。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.schemas import ActionResult
from app.services import service_for
from app.services.golden_merge import GoldenMergeService
from app.services.golden_publish import GoldenPublishService
from app.services.lineage_graph import LineageGraphService

router = APIRouter(prefix="/api", tags=["发布证据与血缘排查"])


class EvidenceRegisterPayload(BaseModel):
    来源系统: str
    来源批次: str
    合并任务ID: int
    金记录: str = ""
    登记方式: str = "补登"
    操作人: str = ""


class EvidenceReviewPayload(BaseModel):
    结论: str = "确认"
    复核人: str = "审核员"


class EvidenceWithdrawPayload(BaseModel):
    原因: str = ""
    操作人: str = ""


class ClaimPayload(BaseModel):
    来源系统: str | None = None
    操作人: str = "调查员"


class MergeClaimPayload(BaseModel):
    发布批次ID: int | None = None
    操作人: str = "调查员"


def _publish_service() -> GoldenPublishService:
    service = service_for("golden_publish")
    assert isinstance(service, GoldenPublishService)
    return service


def _merge_service() -> GoldenMergeService:
    service = service_for("golden_merge")
    assert isinstance(service, GoldenMergeService)
    return service


def _lineage_service() -> LineageGraphService:
    service = service_for("lineage_graph")
    assert isinstance(service, LineageGraphService)
    return service


def _result(payload: dict[str, Any]) -> ActionResult:
    return ActionResult(ok=bool(payload.get("ok")), message=str(payload.get("message", "")), entry=payload)


@router.get("/golden_publish/{entry_id}/evidence")
def publish_evidence_view(entry_id: int) -> dict[str, Any]:
    """发布证据视图：按来源展示审核结果，已领用与未领用的关系同时列出。"""
    return _publish_service().publish_evidence_view(entry_id)


@router.post("/golden_publish/{entry_id}/evidence/register", response_model=ActionResult)
def register_evidence(entry_id: int, payload: EvidenceRegisterPayload) -> ActionResult:
    """补登源关系：重复送达不增加待排查记录数；补证需复核后才发排查资格。"""
    return _result(_publish_service().register_evidence(
        entry_id,
        source_system=payload.来源系统.strip(),
        source_batch=payload.来源批次.strip(),
        merge_task_id=payload.合并任务ID,
        golden_id=payload.金记录.strip(),
        register_kind=payload.登记方式.strip() or "补登",
        operator=payload.操作人.strip(),
    ))


@router.post("/golden_publish/{entry_id}/evidence/{evidence_id}/review", response_model=ActionResult)
def review_evidence(entry_id: int, evidence_id: int, payload: EvidenceReviewPayload) -> ActionResult:
    """复核补证：确认后证据版 +1，开放包含新增路径的排查资格。"""
    return _result(_publish_service().review_evidence(
        entry_id, evidence_id, payload.结论.strip(), payload.复核人.strip() or "审核员"))


@router.post("/golden_publish/{entry_id}/evidence/{evidence_id}/withdraw", response_model=ActionResult)
def withdraw_evidence(entry_id: int, evidence_id: int, payload: EvidenceWithdrawPayload) -> ActionResult:
    """撤回证据关系：写明原因，不再用于新排查，已发出的凭据照常可查。"""
    return _result(_publish_service().withdraw_evidence(
        entry_id, evidence_id, payload.原因.strip(), payload.操作人.strip()))


@router.post("/golden_publish/{entry_id}/evidence/claim", response_model=ActionResult)
def claim_evidence(entry_id: int, payload: ClaimPayload) -> ActionResult:
    """调查员领用证据生成排查单：写入证据版和实际范围。"""
    return _result(_publish_service().claim_investigation(
        entry_id, payload.来源系统, payload.操作人.strip() or "调查员"))


@router.get("/golden_publish/{entry_id}/lineage")
def publish_lineage(entry_id: int) -> dict[str, Any]:
    """发布血缘展示：列全来源及中间合并关系，形成血缘证据单预览。"""
    return _lineage_service().build_publish_evidence_order(entry_id)


@router.get("/golden_publish/{entry_id}/investigations")
def list_investigations(entry_id: int) -> dict[str, Any]:
    """本批次的排查单列表（含范围冲突提示）。"""
    return _publish_service().list_investigations(entry_id)


@router.get("/golden_publish/{entry_id}/investigations/{order_id}")
def get_investigation(entry_id: int, order_id: int) -> dict[str, Any]:
    """查询排查单当时结果；后来撤回的边附原因说明。"""
    return _publish_service().get_investigation(entry_id, order_id)


@router.post("/golden_publish/{entry_id}/investigations/{order_id}/advance", response_model=ActionResult)
def advance_investigation(entry_id: int, order_id: int) -> ActionResult:
    """推进排查单状态：待执行 → 排查中 → 已完成。"""
    return _result(_publish_service().advance_investigation(entry_id, order_id))


@router.post("/golden_merge/{entry_id}/claim-investigation", response_model=ActionResult)
def merge_claim_investigation(entry_id: int, payload: MergeClaimPayload) -> ActionResult:
    """合并模块从证据领用的排查操作：关联来源登记与读取结果。"""
    return _result(_merge_service().claim_investigation_from_evidence(
        entry_id, publish_id=payload.发布批次ID, operator=payload.操作人.strip() or "调查员"))
