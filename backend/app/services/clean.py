"""清洗记录领域服务：复核通过后把产线交还成运行中，并记下这次清洗单号。

开始清洗要求产线确实处在停机清洗；复核必须由清洗人之外的人完成，
复核结果会被灌装开工时回查，所以产线上的最近清洗单号必须跟着更新。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class CleanService(BaseModuleService):
    MODULE = "clean"
    ENTITY = "清洗记录"
    LIST_FIELDS = ["清洗编号", "产线编号", "清洗方式", "清洗时长", "操作人", "备注"]
    DETAIL_FIELDS = ["复核人", "完成时间"]
    REQUIRED_FIELDS = ["清洗编号", "产线编号", "清洗方式", "清洗时长", "操作人"]
    INT_FIELDS = ["清洗时长"]
    STATUS_ORDER = ["待清洗", "清洗中", "已完成", "已复核"]
    ACTION_RULES = {"开始清洗": "清洗中", "完成清洗": "已完成", "提交复核": "已复核"}
    TRANSITIONS = {
        "开始清洗": ["待清洗"],
        "完成清洗": ["清洗中"],
        "提交复核": ["已完成"],
    }
    CLOSED_STATUSES = ["已复核"]
    LINKS = [{"label": "生产线", "module": "line", "field": "产线编号"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "清洗编号")
        if store.find_by("clean", "清洗编号", code) is not None:
            reject(f"清洗编号 {code} 已经存在，不能重复登记")
        if store.find_by("line", "产线编号", text_of(record, "产线编号")) is None:
            reject(f"产线 {text_of(record, '产线编号')} 不存在，清洗编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("复核人", ""), ("完成时间", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "清洗编号")
        line_code = text_of(entry, "产线编号")
        if action == "开始清洗":
            line = store.find_by("line", "产线编号", line_code)
            if line is None:
                reject(f"产线 {line_code} 不存在，清洗编号 {code} 无法开始")
            if line["status"] != "停机清洗":
                reject(
                    f"产线 {line_code} 当前是「{line['status']}」，只有停机清洗的产线才能开始清洗"
                )
        elif action == "完成清洗":
            if as_int(entry.get("清洗时长")) <= 0:
                reject(f"清洗编号 {code} 的清洗时长必须大于 0")
            entry["完成时间"] = str(values.get("完成时间") or entry.get("完成时间") or "").strip()
        elif action == "提交复核":
            if not operator:
                reject(f"清洗编号 {code} 提交复核时必须带上复核人")
            if operator == text_of(entry, "操作人"):
                reject(
                    f"清洗编号 {code} 的操作人是 {text_of(entry, '操作人')}，"
                    f"{operator} 不能复核自己洗的线"
                )
            entry["复核人"] = operator

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "提交复核":
            return
        line = store.find_by("line", "产线编号", text_of(entry, "产线编号"))
        if line is None:
            return
        line["status"] = "运行中"
        line["pending"] = False
        line["启用状态"] = "已启用"
        line["最近清洗单"] = text_of(entry, "清洗编号")
        line["version"] = int(line.get("version", 1)) + 1

    def related(self, entry) -> list[dict[str, Any]]:
        line = store.find_by("line", "产线编号", text_of(entry, "产线编号"))
        if line is None:
            return []
        return [{
            "module": "line",
            "label": f"生产线 {line['产线编号']}",
            "id": line["id"],
            "status": line["status"],
            "summary": f"最近清洗单 {line.get('最近清洗单') or '无'}",
        }]
