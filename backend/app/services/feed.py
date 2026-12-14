"""投料记录领域服务：确认投料同时扣减原料可用数量、累加批次已投料数量。

确认投料要求批次正在生产、原料已经检验合格、供应商没有被暂停或清退；
提交复核必须由投料人之外的人完成；撤回投料会把扣掉的原料和批次数量一起还回去。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class FeedService(BaseModuleService):
    MODULE = "feed"
    ENTITY = "投料记录"
    LIST_FIELDS = ["投料编号", "批次编号", "原料批号", "投料数量", "操作人", "备注"]
    DETAIL_FIELDS = ["复核人", "撤回原因"]
    REQUIRED_FIELDS = ["投料编号", "批次编号", "原料批号", "投料数量", "操作人"]
    INT_FIELDS = ["投料数量"]
    STATUS_ORDER = ["待投料", "已投料", "已复核", "已撤回"]
    ACTION_RULES = {"确认投料": "已投料", "提交复核": "已复核", "撤回投料": "已撤回"}
    TRANSITIONS = {
        "确认投料": ["待投料"],
        "提交复核": ["已投料"],
        "撤回投料": ["待投料", "已投料"],
    }
    NEGATIVE_ACTIONS = ["撤回投料"]
    CLOSED_STATUSES = ["已复核", "已撤回"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "原料批次", "module": "material", "field": "原料批号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "投料编号")
        if store.find_by("feed", "投料编号", code) is not None:
            reject(f"投料编号 {code} 已经存在，不能重复登记")
        if as_int(record.get("投料数量")) <= 0:
            reject(f"投料编号 {code} 的投料数量必须大于 0")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，投料编号 {code} 无法登记")
        if store.find_by("material", "原料批号", text_of(record, "原料批号")) is None:
            reject(f"原料批号 {text_of(record, '原料批号')} 不存在，投料编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("复核人", ""), ("撤回原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "投料编号")
        batch_code = text_of(entry, "批次编号")
        material_code = text_of(entry, "原料批号")
        quantity = as_int(entry.get("投料数量"))
        if action == "确认投料":
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，投料编号 {code} 无法确认")
            if batch["status"] != "生产中":
                reject(
                    f"批次 {batch_code} 当前是「{batch['status']}」，只有生产中的批次才能投料"
                )
            material = store.find_by("material", "原料批号", material_code)
            if material is None:
                reject(f"原料批号 {material_code} 不存在，投料编号 {code} 无法确认")
            if material["status"] != "已检验":
                reject(
                    f"原料批号 {material_code} 当前是「{material['status']}」，"
                    "只有已检验的原料才能投料"
                )
            supplier = store.find_by("supplier", "供应商名称", text_of(material, "供应商名称"))
            if supplier is not None and supplier["status"] in ("已暂停", "已清退"):
                reject(
                    f"原料批号 {material_code} 的供应商 {supplier['供应商名称']} 当前是"
                    f"「{supplier['status']}」，其原料不能投料"
                )
            available = as_int(material.get("可用数量"))
            if quantity > available:
                reject(
                    f"投料编号 {code} 要投 {quantity}，原料批号 {material_code} 只剩 {available} 可用"
                )
            material["可用数量"] = available - quantity
            material["version"] = int(material.get("version", 1)) + 1
            batch["已投料数量"] = as_int(batch.get("已投料数量")) + quantity
            batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "提交复核":
            if not operator:
                reject(f"投料编号 {code} 提交复核时必须带上复核人")
            if operator == text_of(entry, "操作人"):
                reject(
                    f"投料编号 {code} 的操作人是 {text_of(entry, '操作人')}，"
                    f"{operator} 不能复核自己投的料"
                )
            entry["复核人"] = operator
        elif action == "撤回投料":
            reason = str(values.get("撤回原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"投料编号 {code} 撤回时必须写明撤回原因")
            entry["撤回原因"] = reason
            if entry["status"] != "已投料":
                return
            material = store.find_by("material", "原料批号", material_code)
            if material is not None:
                material["可用数量"] = as_int(material.get("可用数量")) + quantity
                material["version"] = int(material.get("version", 1)) + 1
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None:
                batch["已投料数量"] = max(0, as_int(batch.get("已投料数量")) - quantity)
                batch["version"] = int(batch.get("version", 1)) + 1

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", text_of(entry, "批次编号"))
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch['批次编号']}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"已投料 {batch.get('已投料数量')}",
            })
        material = store.find_by("material", "原料批号", text_of(entry, "原料批号"))
        if material is not None:
            result.append({
                "module": "material",
                "label": f"原料批次 {material['原料批号']}",
                "id": material["id"],
                "status": material["status"],
                "summary": f"可用 {material.get('可用数量')}",
            })
        return result
