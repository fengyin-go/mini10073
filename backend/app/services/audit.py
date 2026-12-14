"""审计记录领域服务：归档是放行和召回时的留存依据，作废只能发生在还没归档之前。

归档必须留下归档人；已经归档的记录不能再作废，
否则事后回查时会发现一条声称归档过、实际已经被作废的凭据。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审计记录"
    LIST_FIELDS = ["审计编号", "操作对象", "操作类型", "操作人", "操作时间", "备注"]
    DETAIL_FIELDS = ["归档人", "作废原因"]
    REQUIRED_FIELDS = ["审计编号", "操作对象", "操作类型", "操作人", "操作时间"]
    STATUS_ORDER = ["待归档", "已归档", "已作废"]
    ACTION_RULES = {"归档记录": "已归档", "作废记录": "已作废"}
    TRANSITIONS = {"归档记录": ["待归档"], "作废记录": ["待归档"]}
    NEGATIVE_ACTIONS = ["作废记录"]
    CLOSED_STATUSES = ["已归档", "已作废"]
    LINKS: list[dict[str, str]] = []

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "审计编号")
        if store.find_by("audit", "审计编号", code) is not None:
            reject(f"审计编号 {code} 已经存在，不能重复登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("归档人", ""), ("作废原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "审计编号")
        if action == "归档记录":
            if not operator:
                reject(f"审计编号 {code} 归档时必须带上归档人")
            if not text_of(entry, "操作时间"):
                reject(f"审计编号 {code} 没有操作时间，不能归档")
            entry["归档人"] = operator
        elif action == "作废记录":
            reason = str(values.get("作废原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"审计编号 {code} 作废时必须写明作废原因")
            entry["作废原因"] = reason

    def related(self, entry) -> list[dict[str, Any]]:
        target = text_of(entry, "操作对象")
        result: list[dict[str, Any]] = []
        for module, field, prefix in (
            ("report", "报告编号", "报告"),
            ("release", "放行单号", "放行单"),
            ("inspect", "检验单号", "检验单"),
            ("fill", "灌装编号", "灌装记录"),
        ):
            if not target.startswith(prefix):
                continue
            row = store.find_by(module, field, target[len(prefix):].strip())
            if row is not None:
                result.append({
                    "module": module,
                    "label": target,
                    "id": row["id"],
                    "status": row["status"],
                    "summary": row.get("备注", ""),
                })
        return result
