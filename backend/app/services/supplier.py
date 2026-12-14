"""供应商领域服务：准入决定原料能不能收，暂停与清退会直接改写下游原料批次的去向。

准入前必须留下联系人；暂停必须写明原因并且不能压着待检验的原料；
清退时该供应商名下已经判定不合格的原料批次会被一并办理退货，
不允许留着一条指向已清退供应商的不合格原料。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store


class SupplierService(BaseModuleService):
    MODULE = "supplier"
    ENTITY = "供应商"
    LIST_FIELDS = ["供应商编号", "供应商名称", "供货品类", "资质状态", "联系人", "备注"]
    DETAIL_FIELDS = ["准入日期", "暂停原因"]
    REQUIRED_FIELDS = ["供应商编号", "供应商名称", "供货品类", "联系人"]
    STATUS_ORDER = ["待审核", "已准入", "已暂停", "已清退"]
    ACTION_RULES = {"准入供应商": "已准入", "暂停供应商": "已暂停", "清退供应商": "已清退"}
    TRANSITIONS = {
        "准入供应商": ["待审核", "已暂停"],
        "暂停供应商": ["已准入"],
        "清退供应商": ["已准入", "已暂停"],
    }
    NEGATIVE_ACTIONS = ["暂停供应商", "清退供应商"]
    CLOSED_STATUSES = ["已清退"]
    LINKS = [{"label": "该供应商的原料批次", "module": "material", "field": "供应商名称"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "供应商编号")
        if store.find_by("supplier", "供应商编号", code) is not None:
            reject(f"供应商编号 {code} 已经存在，不能重复登记")
        if text_of(record, "资质状态") in ("", "待现场审核"):
            reject(f"供应商 {code} 的资质状态还没核完，不能登记为可准入的供应商")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("准入日期", ""), ("暂停原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        name = text_of(entry, "供应商名称")
        if action == "准入供应商":
            if not operator:
                reject(f"供应商 {name} 准入时必须带上准入人")
            entry["准入日期"] = str(values.get("准入日期") or entry.get("准入日期") or "").strip()
            entry["暂停原因"] = ""
        elif action == "暂停供应商":
            reason = str(values.get("暂停原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"供应商 {name} 暂停时必须写明暂停原因")
            waiting = [row for row in store.where("material", 供应商名称=name)
                       if row["status"] == "待检验"]
            if waiting:
                reject(
                    f"供应商 {name} 还有 {len(waiting)} 批待检验原料"
                    f"（{'、'.join(row['原料批号'] for row in waiting[:3])}），先出检验结论再暂停"
                )
            entry["暂停原因"] = reason
        elif action == "清退供应商":
            usable = [row for row in store.where("material", 供应商名称=name)
                      if row["status"] in ("待检验", "已检验")]
            if usable:
                reject(
                    f"供应商 {name} 还有 {len(usable)} 批待检或可用原料"
                    f"（{'、'.join(row['原料批号'] for row in usable[:3])}），不能直接清退"
                )
            entry["暂停原因"] = str(values.get("暂停原因") or entry.get("暂停原因") or "").strip()

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "清退供应商":
            return
        name = text_of(entry, "供应商名称")
        for row in store.where("material", 供应商名称=name):
            if row["status"] != "不合格":
                continue
            row["status"] = "已退货"
            row["pending"] = False
            row["abnormal"] = True
            row["可用数量"] = 0
            row["version"] = int(row.get("version", 1)) + 1
            row["备注"] = f"供应商 {name} 清退，随之办理退货"

    def related(self, entry) -> list[dict[str, Any]]:
        name = text_of(entry, "供应商名称")
        return [
            {
                "module": "material",
                "label": f"原料批次 {row['原料批号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"到货 {row.get('到货数量')}，可用 {row.get('可用数量')}",
            }
            for row in store.where("material", 供应商名称=name)
        ]
