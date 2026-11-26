"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。
发布对账单属于审核依据，在内存表之外叠加 JSON 文件持久化：启动时优先从
文件恢复，变更后由领域服务调用 persist 落盘。
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.persistence import ReceiptRepository
from app.seed import SEED_ROWS


class Store:
    # 需要落盘留存的模块表：重启后按文件内容恢复，保证同一发布身份不叠加。
    PERSISTENT_MODULES = {"publish_receipt"}

    def __init__(self) -> None:
        self._tables: dict[str, list[dict[str, Any]]] = {
            name: [dict(row) for row in rows] for name, rows in SEED_ROWS.items()
        }
        self._receipts_repo = ReceiptRepository(settings.receipts_path)
        # 记录哪些模块是从持久化文件恢复的，供启动时回挂已确认发布。
        self.restored_modules: set[str] = set()
        persisted = self._receipts_repo.load()
        if persisted is not None:
            self._tables["publish_receipt"] = persisted
            self.restored_modules.add("publish_receipt")

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def persist(self, module: str) -> None:
        """把需要留存的模块表写盘；普通模块仍是纯内存表。"""
        if module in self.PERSISTENT_MODULES:
            self._receipts_repo.save(self.rows(module))

    def overview(self) -> dict[str, object]:
        modules: list[dict[str, object]] = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append({
                "name": name,
                "created": len(rows),
                "pending": sum(1 for row in rows if row.get("pending")),
                "abnormal": sum(1 for row in rows if row.get("abnormal")),
            })
        cards = [
            {"label": "业务模块", "value": len(modules)},
            {"label": "今日新增", "value": sum(int(item["created"]) for item in modules)},
            {"label": "待处理", "value": sum(int(item["pending"]) for item in modules)},
            {"label": "异常量", "value": sum(int(item["abnormal"]) for item in modules)},
        ]
        return {"cards": cards, "modules": modules}


store = Store()
