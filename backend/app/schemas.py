"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class PublishPayload(BaseModel):
    """指标发布请求：发布凭据是幂等身份，命中样本是接收方回查的依据。"""

    发布凭据: str
    审计窗口: str
    站点名称: str
    解析模板: str = ""
    命中样本: list[str] = Field(default_factory=list)
    证据说明: str = ""


class SupplementPayload(BaseModel):
    """补报同窗口样本：必须附原因，作为修订的独立证据。"""

    命中样本: list[str] = Field(default_factory=list)
    证据说明: str = ""


class ConfirmPayload(BaseModel):
    """确认发布：默认确认最新版本，也可指定核对过的历史版本。"""

    版本: int | None = None
