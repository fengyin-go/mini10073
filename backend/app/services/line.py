"""生产线领域服务：启用产线要看到一张已复核的清洗记录，停机清洗和停用都不能压着在灌的活。

产线状态直接决定灌装能不能开工，所以这里的每一条校验都指向灌装记录的实际状态，
而不是只看产线自己的字段。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class LineService(BaseModuleService):
    MODULE = "line"
    ENTITY = "生产线"
    LIST_FIELDS = ["产线编号", "产线名称", "设计产能", "负责人", "启用状态", "备注"]
    DETAIL_FIELDS = ["最近清洗单", "停用原因"]
    REQUIRED_FIELDS = ["产线编号", "产线名称", "设计产能", "负责人"]
    INT_FIELDS = ["设计产能"]
    STATUS_ORDER = ["待启用", "运行中", "停机清洗", "已停用"]
    ACTION_RULES = {"启用产线": "运行中", "转入清洗": "停机清洗", "停用产线": "已停用"}
    TRANSITIONS = {
        "启用产线": ["待启用", "停机清洗"],
        "转入清洗": ["运行中"],
        "停用产线": ["运行中", "停机清洗"],
    }
    NEGATIVE_ACTIONS = ["停用产线"]
    CLOSED_STATUSES = ["已停用"]
    LINKS = [
        {"label": "本产线清洗记录", "module": "clean", "field": "产线编号"},
        {"label": "本产线灌装记录", "module": "fill", "field": "灌装线号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "产线编号")
        if store.find_by("line", "产线编号", code) is not None:
            reject(f"产线编号 {code} 已经存在，不能重复登记")
        if as_int(record.get("设计产能")) <= 0:
            reject(f"产线编号 {code} 的设计产能必须大于 0")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("最近清洗单", ""), ("停用原因", "")):
            entry.setdefault(field, default)

    def running_fills(self, code: str) -> list[dict[str, Any]]:
        return [row for row in store.where("fill", 灌装线号=code) if row["status"] == "灌装中"]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "产线编号")
        if action == "启用产线":
            reviewed = [row for row in store.where("clean", 产线编号=code)
                        if row["status"] == "已复核"]
            if not reviewed:
                reject(f"产线 {code} 还没有已复核的清洗记录，不能启用")
            entry["最近清洗单"] = reviewed[-1]["清洗编号"]
            entry["停用原因"] = ""
        elif action == "转入清洗":
            running = self.running_fills(code)
            if running:
                reject(
                    f"产线 {code} 还有 {len(running)} 张灌装中的记录"
                    f"（{'、'.join(row['灌装编号'] for row in running[:3])}），不能转入清洗"
                )
        elif action == "停用产线":
            reason = str(values.get("停用原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"产线 {code} 停用时必须写明停用原因")
            running = self.running_fills(code)
            if running:
                reject(
                    f"产线 {code} 还有 {len(running)} 张灌装中的记录"
                    f"（{'、'.join(row['灌装编号'] for row in running[:3])}），不能停用"
                )
            entry["停用原因"] = reason

    def related(self, entry) -> list[dict[str, Any]]:
        code = text_of(entry, "产线编号")
        result: list[dict[str, Any]] = []
        for row in store.where("clean", 产线编号=code):
            result.append({
                "module": "clean",
                "label": f"清洗记录 {row['清洗编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('清洗方式')} {row.get('清洗时长')} 分钟",
            })
        for row in store.where("fill", 灌装线号=code):
            result.append({
                "module": "fill",
                "label": f"灌装记录 {row['灌装编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"批次 {row.get('批次编号')}，数量 {row.get('灌装数量')}",
            })
        return result
