"""运行配置：端口、跨域、运行环境。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    app_name: str = "商品价格监控采集平台"
    env: str = "local"
    port: int = 8020
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            "http://127.0.0.1:5200",
            "http://localhost:5200",
        ]
    )
    page_size_default: int = 20
    page_size_max: int = 200
    # 发布对账单是审核依据，必须落盘留存；重启后按发布凭据去重，不叠加计数。
    receipts_path: str = field(
        default_factory=lambda: os.environ.get(
            "PUBLISH_RECEIPT_PATH",
            str(_BACKEND_ROOT / "data" / "publish_receipts.json"),
        )
    )


settings = Settings()
