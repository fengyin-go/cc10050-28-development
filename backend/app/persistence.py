"""对账单持久化：发布对账单是审核依据，必须落盘留存。

服务重启后同一发布身份重投不得叠加计数，因此对账单表在每次变更后写入
JSON 文件，启动时优先从文件恢复。写入采用临时文件 + 原子替换，避免
进程中断留下半截文件。
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any


class ReceiptRepository:
    """发布对账单的 JSON 文件仓库：load 返回 None 表示还没有持久化文件。"""

    def __init__(self, path: str) -> None:
        self._path = path
        self._lock = threading.Lock()

    @property
    def path(self) -> str:
        return self._path

    def load(self) -> list[dict[str, Any]] | None:
        with self._lock:
            if not os.path.exists(self._path):
                return None
            with open(self._path, encoding="utf-8") as fh:
                data = json.load(fh)
        if isinstance(data, list):
            return data
        rows = data.get("rows") if isinstance(data, dict) else None
        return rows if isinstance(rows, list) else None

    def save(self, rows: list[dict[str, Any]]) -> None:
        with self._lock:
            directory = os.path.dirname(self._path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            tmp_path = f"{self._path}.tmp"
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(rows, fh, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self._path)
