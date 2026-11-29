"""督办销项路由：销项缺件看板、材料补正、跨班结转、复核回执与补正签发。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.closeout import CloseoutError, closeout_service

router = APIRouter(prefix="/api/closeout", tags=["督办销项"])


class CorrectionPayload(BaseModel):
    rectify_order_id: int
    restore_check_id: int
    water_quality_id: int


class HandoverPayload(BaseModel):
    pack_id: int
    applicant: str = Field(min_length=1)
    next_shift: str = Field(min_length=1)
    reason: str = ""


class ReviewPayload(BaseModel):
    pack_id: int
    applicant: str = Field(min_length=1)
    material_version: str | None = None
    remark: str = ""


class IssuePayload(BaseModel):
    pack_id: int
    review_id: int
    operator: str = Field(min_length=1)


def _run(call):
    try:
        return call()
    except CloseoutError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/board")
def closeout_board() -> dict[str, Any]:
    """按督办单列出材料签发进度的销项缺件看板。"""
    return closeout_service.board()


@router.post("/corrections")
def submit_correction(payload: CorrectionPayload) -> dict[str, Any]:
    """实验室/修复验收提交补正，按版本收件进入材料包。"""
    return _run(lambda: closeout_service.submit_correction(
        payload.rectify_order_id,
        payload.restore_check_id,
        payload.water_quality_id,
        datetime.now(),
    ))


@router.post("/handovers")
def request_handover(payload: HandoverPayload) -> dict[str, Any]:
    """专员在报告签发前申请当日结转，下一班接续在途材料。"""
    return _run(lambda: closeout_service.request_handover(
        payload.pack_id,
        payload.applicant,
        payload.next_shift,
        payload.reason,
        datetime.now(),
    ))


@router.get("/handovers")
def list_handovers(only_open: bool = False) -> dict[str, Any]:
    rows = closeout_service.list_handovers(only_open=only_open)
    return {"items": rows, "total": len(rows)}


@router.post("/reviews")
def apply_review(payload: ReviewPayload) -> dict[str, Any]:
    """从缺件直接发起销项复核，返回带材料快照的销项复核回执。"""
    return _run(lambda: closeout_service.apply_review(
        payload.pack_id,
        payload.applicant,
        payload.material_version,
        payload.remark,
        datetime.now(),
    ))


@router.get("/reviews")
def list_reviews() -> dict[str, Any]:
    rows = closeout_service.list_reviews()
    return {"items": rows, "total": len(rows)}


@router.get("/reviews/{review_id}")
def get_review(review_id: int) -> dict[str, Any]:
    """按当时的材料和办理时点回查已签发的销项复核回执。"""
    return _run(lambda: closeout_service.get_review(review_id))


@router.post("/issues")
def issue_correction(payload: IssuePayload) -> dict[str, Any]:
    """修复验收凭销项复核回执继续签发本次补正，结论交回督办整改。"""
    return _run(lambda: closeout_service.issue_correction(
        payload.pack_id,
        payload.review_id,
        payload.operator,
        datetime.now(),
    ))


@router.get("/workbench/{workbench}")
def workbench_todos(workbench: str) -> dict[str, Any]:
    """修复验收/水质检测两处工作台的在途材料待办。"""
    return _run(lambda: closeout_service.workbench_todos(workbench))
