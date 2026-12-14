"""批次追溯领域服务：追溯记录只能挂在真实投过料的原料批号上，生成要本批次已经签收。

作废追溯要求这条追溯还没有被冻结；冻结追溯必须写明原因，
冻结后的追溯记录不能再作废，它是召回期间对外回查的唯一入口。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class TraceService(BaseModuleService):
    MODULE = "trace"
    ENTITY = "追溯记录"
    LIST_FIELDS = ["追溯编号", "批次编号", "原料批号", "生成时间", "扫码次数", "备注"]
    DETAIL_FIELDS = ["冻结原因", "来源发货单"]
    REQUIRED_FIELDS = ["追溯编号", "批次编号", "原料批号"]
    INT_FIELDS = ["扫码次数"]
    STATUS_ORDER = ["待生成", "已生成", "已作废", "已冻结"]
    ACTION_RULES = {"生成追溯": "已生成", "作废追溯": "已作废", "冻结追溯": "已冻结"}
    TRANSITIONS = {
        "生成追溯": ["待生成"],
        "作废追溯": ["已生成"],
        "冻结追溯": ["已生成"],
    }
    NEGATIVE_ACTIONS = ["作废追溯", "冻结追溯"]
    CLOSED_STATUSES = ["已作废", "已冻结"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "原料批次", "module": "material", "field": "原料批号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "追溯编号")
        if store.find_by("trace", "追溯编号", code) is not None:
            reject(f"追溯编号 {code} 已经存在，不能重复登记")
        batch_code = text_of(record, "批次编号")
        material_code = text_of(record, "原料批号")
        if store.find_by("batch", "批次编号", batch_code) is None:
            reject(f"批次 {batch_code} 不存在，追溯编号 {code} 无法登记")
        fed = [row for row in store.where("feed", 批次编号=batch_code)
               if text_of(row, "原料批号") == material_code
               and row["status"] in ("已投料", "已复核")]
        if not fed:
            reject(
                f"批次 {batch_code} 没有投过原料批号 {material_code}，追溯编号 {code} 不能挂在这批料上"
            )

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("冻结原因", ""), ("来源发货单", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "追溯编号")
        batch_code = text_of(entry, "批次编号")
        if action == "生成追溯":
            signed = [row for row in store.where("ship", 批次编号=batch_code)
                      if row["status"] == "已签收"]
            if not signed:
                reject(f"批次 {batch_code} 还没有已签收的发货单，追溯编号 {code} 不能生成")
            generated = str(values.get("生成时间") or entry.get("生成时间") or "").strip()
            if not generated:
                reject(f"追溯编号 {code} 生成追溯时必须写明生成时间")
            if as_int(entry.get("扫码次数")) < 0:
                reject(f"追溯编号 {code} 的扫码次数不能是负数")
            entry["生成时间"] = generated
        elif action == "作废追溯":
            if text_of(entry, "冻结原因"):
                reject(f"追溯编号 {code} 已经冻结，不能再作废")
        elif action == "冻结追溯":
            reason = str(values.get("冻结原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"追溯编号 {code} 冻结时必须写明冻结原因")
            entry["冻结原因"] = reason

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", text_of(entry, "批次编号"))
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch['批次编号']}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"召回标记：{'是' if batch.get('召回标记') else '否'}",
            })
        material = store.find_by("material", "原料批号", text_of(entry, "原料批号"))
        if material is not None:
            result.append({
                "module": "material",
                "label": f"原料批次 {material['原料批号']}",
                "id": material["id"],
                "status": material["status"],
                "summary": f"{material.get('供应商名称')} {material.get('原料名称')}",
            })
        return result
