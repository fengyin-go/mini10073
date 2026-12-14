"""原料批次领域服务：登记要看到已准入的供应商，检验结论决定这批料能不能投进生产线。

登记检验只接受合格结论；判定不合格会把这批料的可用数量清零；
办理退货前必须确认没有投料记录还压着这批料，否则线上会留下一条指向已退货原料的投料单。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class MaterialService(BaseModuleService):
    MODULE = "material"
    ENTITY = "原料批次"
    LIST_FIELDS = ["原料批号", "原料名称", "供应商名称", "到货数量", "检验状态", "备注"]
    DETAIL_FIELDS = ["可用数量", "判定人"]
    REQUIRED_FIELDS = ["原料批号", "原料名称", "供应商名称", "到货数量"]
    INT_FIELDS = ["到货数量"]
    STATUS_ORDER = ["待检验", "已检验", "不合格", "已退货"]
    ACTION_RULES = {"登记检验": "已检验", "判定不合格": "不合格", "办理退货": "已退货"}
    TRANSITIONS = {
        "登记检验": ["待检验"],
        "判定不合格": ["待检验", "已检验"],
        "办理退货": ["不合格"],
    }
    NEGATIVE_ACTIONS = ["判定不合格", "办理退货"]
    CLOSED_STATUSES = ["已退货"]
    LINKS = [
        {"label": "供应商", "module": "supplier", "field": "供应商名称"},
        {"label": "用掉这批料的投料记录", "module": "feed", "field": "原料批号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "原料批号")
        if store.find_by("material", "原料批号", code) is not None:
            reject(f"原料批号 {code} 已经存在，不能重复登记")
        if as_int(record.get("到货数量")) <= 0:
            reject(f"原料批号 {code} 的到货数量必须大于 0")
        name = text_of(record, "供应商名称")
        supplier = store.find_by("supplier", "供应商名称", name)
        if supplier is None:
            reject(f"供应商 {name} 没有登记，原料批号 {code} 无法收货")
        if supplier["status"] != "已准入":
            reject(
                f"供应商 {name} 当前是「{supplier['status']}」，只有已准入的供应商才能收货"
            )

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        entry.setdefault("判定人", "")
        entry["可用数量"] = as_int(entry.get("到货数量"))

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "原料批号")
        if action == "登记检验":
            verdict = str(values.get("检验状态") or entry.get("检验状态") or "").strip()
            if verdict != "合格":
                reject(
                    f"原料批号 {code} 的检验状态是「{verdict or '空'}」，"
                    "登记检验只接受合格结论，不合格请走判定不合格"
                )
            if not operator:
                reject(f"原料批号 {code} 登记检验时必须带上判定人")
            entry["检验状态"] = verdict
            entry["判定人"] = operator
            entry["可用数量"] = as_int(entry.get("到货数量"))
        elif action == "判定不合格":
            if not operator:
                reject(f"原料批号 {code} 判定不合格时必须带上判定人")
            entry["检验状态"] = str(values.get("检验状态") or "不合格").strip()
            entry["判定人"] = operator
            entry["可用数量"] = 0
        elif action == "办理退货":
            used = [row for row in store.where("feed", 原料批号=code)
                    if row["status"] in ("已投料", "已复核")]
            if used:
                reject(
                    f"原料批号 {code} 还有 {len(used)} 张投料记录压在产线上"
                    f"（{'、'.join(row['投料编号'] for row in used[:3])}），先撤回投料再退货"
                )
            entry["可用数量"] = 0

    def related(self, entry) -> list[dict[str, Any]]:
        code = text_of(entry, "原料批号")
        name = text_of(entry, "供应商名称")
        result: list[dict[str, Any]] = []
        supplier = store.find_by("supplier", "供应商名称", name)
        if supplier is not None:
            result.append({
                "module": "supplier",
                "label": f"供应商 {name}",
                "id": supplier["id"],
                "status": supplier["status"],
                "summary": supplier.get("供货品类", ""),
            })
        for row in store.where("feed", 原料批号=code):
            result.append({
                "module": "feed",
                "label": f"投料记录 {row['投料编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"批次 {row.get('批次编号')}，投料 {row.get('投料数量')}",
            })
        return result
