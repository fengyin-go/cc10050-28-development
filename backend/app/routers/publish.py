"""发布对账单接口：指标发布的登记、核对、确认、复验与口径比对。

与通用资源路由并存：通用路由提供列表/导出/登记骨架，这里承载发布工作流，
业务判断全部落在 app/services/publish_receipt.py。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ConfirmPayload, PageResult, PublishPayload, SupplementPayload
from app.services import service_for
from app.services.publish_receipt import PublishReceiptService

router = APIRouter(prefix="/api/audit-publish", tags=["发布对账单"])


def require_service() -> PublishReceiptService:
    service = service_for("publish_receipt")
    if service is None or not isinstance(service, PublishReceiptService):
        raise HTTPException(status_code=404, detail="发布对账单模块未注册")
    return service


@router.post("/publish", response_model=dict)
def publish(payload: PublishPayload) -> dict[str, Any]:
    """登记一次指标发布：同一发布凭据幂等，同窗口新样本记为修订冲突。"""
    return require_service().publish(payload.model_dump())


@router.get("/receipts", response_model=PageResult[dict])
def list_receipts(
    发布凭据: str | None = Query(default=None),
    审计窗口: str | None = Query(default=None),
    站点名称: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service()
    filters = {
        key: value.strip()
        for key, value in (("发布凭据", 发布凭据), ("审计窗口", 审计窗口), ("站点名称", 站点名称))
        if value and value.strip()
    }
    items, total = service.list_entries(
        filters=filters, status=status, page=page, size=size
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/receipts/{entry_id}", response_model=dict)
def receipt_detail(
    entry_id: int,
    sample_page: int = Query(default=1, ge=1),
    sample_size: int = Query(default=5, ge=1, le=100),
) -> dict[str, Any]:
    detail = require_service().receipt_detail(entry_id, sample_page, sample_size)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"对账单 {entry_id} 不存在或已归档")
    return detail


@router.post("/receipts/{entry_id}/confirm", response_model=dict)
def confirm_receipt(entry_id: int, payload: ConfirmPayload | None = None) -> dict[str, Any]:
    version_no = payload.版本 if payload is not None else None
    return require_service().confirm(entry_id, version_no)


@router.post("/receipts/{entry_id}/supplement", response_model=dict)
def supplement_receipt(entry_id: int, payload: SupplementPayload) -> dict[str, Any]:
    return require_service().supplement(entry_id, payload.model_dump())


@router.get("/receipts/{entry_id}/verify", response_model=dict)
def verify_receipt(entry_id: int) -> dict[str, Any]:
    return require_service().verify(entry_id)


@router.get("/receipts/{entry_id}/diff", response_model=dict)
def diff_receipt(entry_id: int) -> dict[str, Any]:
    return require_service().diff(entry_id)
