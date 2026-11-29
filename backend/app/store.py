"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。
"""
from __future__ import annotations

import copy
from typing import Any

from app.seed import SEED_ROWS, SEED_WORKFLOW

# 销项流程表不参与 18 个业务模块的统计与通用资源路由。
WORKFLOW_TABLES = ("material_pack", "closeout_review", "shift_handover")


class Store:
    def __init__(self) -> None:
        self._tables: dict[str, list[dict[str, Any]]] = {
            name: [copy.deepcopy(row) for row in rows]
            for name, rows in SEED_ROWS.items()
        }
        # 材料包内含嵌套的版本快照，必须深拷贝，避免测试 reload 后污染种子。
        self._workflow: dict[str, list[dict[str, Any]]] = {
            name: [copy.deepcopy(row) for row in rows]
            for name, rows in SEED_WORKFLOW.items()
        }

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def workflow_rows(self, name: str) -> list[dict[str, Any]]:
        return self._workflow.setdefault(name, [])

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def find_workflow(self, name: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.workflow_rows(name):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def next_id(self, name: str, *, workflow: bool = False) -> int:
        table = self.workflow_rows(name) if workflow else self.rows(name)
        return max((int(row.get("id", 0)) for row in table), default=0) + 1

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
