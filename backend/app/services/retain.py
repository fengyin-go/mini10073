"""留样记录领域服务：留样要本批次已经灌装完成，并且留样位置是一间运行中的冷藏库。

登记留样会占用冷藏库的实际位置，所以冷藏库一旦标记异常或停用，新留样就落不进去；
召回中的批次留样不能销毁，它是后续复检和责任认定的唯一实物。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store


class RetainService(BaseModuleService):
    MODULE = "retain"
    ENTITY = "留样"
    LIST_FIELDS = ["留样编号", "批次编号", "留样数量", "留样位置", "留样人", "备注"]
    DETAIL_FIELDS = ["到期日期", "销毁原因"]
    REQUIRED_FIELDS = ["留样编号", "批次编号", "留样位置", "留样人"]
    INT_FIELDS = ["留样数量"]
    STATUS_ORDER = ["待留样", "已留样", "已到期", "已销毁"]
    ACTION_RULES = {"登记留样": "已留样", "标记到期": "已到期", "销毁留样": "已销毁"}
    TRANSITIONS = {
        "登记留样": ["待留样"],
        "标记到期": ["已留样"],
        "销毁留样": ["已到期"],
    }
    NEGATIVE_ACTIONS = ["销毁留样"]
    CLOSED_STATUSES = ["已销毁"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "冷藏库", "module": "coldroom", "field": "库房名称"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "留样编号")
        if store.find_by("retain", "留样编号", code) is not None:
            reject(f"留样编号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，留样编号 {code} 无法登记")
        if store.find_by("coldroom", "库房名称", text_of(record, "留样位置")) is None:
            reject(f"冷藏库 {text_of(record, '留样位置')} 不存在，留样编号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("到期日期", ""), ("销毁原因", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "留样编号")
        batch_code = text_of(entry, "批次编号")
        if action == "登记留样":
            filled = [row for row in store.where("fill", 批次编号=batch_code)
                      if row["status"] == "已完成"]
            if not filled:
                reject(f"批次 {batch_code} 还没有完成的灌装记录，留样编号 {code} 不能登记留样")
            room = store.find_by("coldroom", "库房名称", text_of(entry, "留样位置"))
            if room is None:
                reject(f"冷藏库 {text_of(entry, '留样位置')} 不存在，留样编号 {code} 不能登记留样")
            if room["status"] != "运行中":
                reject(
                    f"冷藏库 {room['库房名称']} 当前是「{room['status']}」，"
                    "只有运行中的冷藏库才能收留样"
                )
            quantity = as_int(entry.get("留样数量"))
            batch = store.find_by("batch", "批次编号", batch_code)
            if quantity <= 0:
                reject(f"留样编号 {code} 的留样数量必须大于 0")
            if batch is not None and quantity > as_int(batch.get("已灌装数量")):
                reject(
                    f"留样编号 {code} 要留 {quantity}，批次 {batch_code} 只灌了 "
                    f"{as_int(batch.get('已灌装数量'))}"
                )
        elif action == "标记到期":
            due = str(values.get("到期日期") or entry.get("到期日期") or "").strip()
            if not due:
                reject(f"留样编号 {code} 标记到期时必须写明到期日期")
            entry["到期日期"] = due
        elif action == "销毁留样":
            reason = str(values.get("销毁原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"留样编号 {code} 销毁时必须写明销毁原因")
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None and batch.get("召回标记"):
                reject(f"批次 {batch_code} 正在召回，留样编号 {code} 不能销毁")
            entry["销毁原因"] = reason

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", text_of(entry, "批次编号"))
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch['批次编号']}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"已灌装 {batch.get('已灌装数量')}",
            })
        room = store.find_by("coldroom", "库房名称", text_of(entry, "留样位置"))
        if room is not None:
            result.append({
                "module": "coldroom",
                "label": f"冷藏库 {room['库房名称']}",
                "id": room["id"],
                "status": room["status"],
                "summary": f"设定 {room.get('设定温度')} 度，当前 {room.get('当前温度')} 度",
            })
        for row in store.where("inspect", 批次编号=text_of(entry, "批次编号")):
            result.append({
                "module": "inspect",
                "label": f"检验单 {row['检验单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('检验项目')}：{row.get('检验结论') or '待出'}",
            })
        return result
