"""出厂放行领域服务：放行是整条链的闸门，必须凭已确认的检验记录和已留样才能过。

批准放行会扣减批次可放行数量并记下检验依据；扣留批次会立刻让发货走不下去；
撤回放行要求这批货还没有任何一张已发货或已签收的发货单，否则撤回会留下一批已经出厂的货。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store

OPEN_DEVIATION = ("待调查", "调查中", "已结论")


class ReleaseService(BaseModuleService):
    MODULE = "release"
    ENTITY = "放行单"
    LIST_FIELDS = ["放行单号", "批次编号", "放行数量", "放行人", "放行时间", "备注"]
    DETAIL_FIELDS = ["扣留原因", "撤回原因", "检验依据"]
    REQUIRED_FIELDS = ["放行单号", "批次编号", "放行人"]
    INT_FIELDS = ["放行数量"]
    STATUS_ORDER = ["待放行", "已放行", "已扣留", "已撤回"]
    ACTION_RULES = {"批准放行": "已放行", "扣留批次": "已扣留", "撤回放行": "已撤回"}
    TRANSITIONS = {
        "批准放行": ["待放行"],
        "扣留批次": ["待放行", "已放行"],
        "撤回放行": ["已放行"],
    }
    NEGATIVE_ACTIONS = ["扣留批次", "撤回放行"]
    CLOSED_STATUSES = ["已扣留", "已撤回"]
    LINKS = [
        {"label": "生产批次", "module": "batch", "field": "批次编号"},
        {"label": "本批次检验单", "module": "inspect", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "放行单号")
        if store.find_by("release", "放行单号", code) is not None:
            reject(f"放行单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，放行单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("扣留原因", ""), ("撤回原因", ""), ("检验依据", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "放行单号")
        batch_code = text_of(entry, "批次编号")
        quantity = as_int(entry.get("放行数量"))
        if action == "批准放行":
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is None:
                reject(f"批次 {batch_code} 不存在，放行单号 {code} 无法批准")
            if batch["status"] != "待放行":
                reject(
                    f"批次 {batch_code} 当前是「{batch['status']}」，只有待放行的批次才能批准放行"
                )
            open_cases = [row for row in store.where("deviation", 批次编号=batch_code)
                          if row["status"] in OPEN_DEVIATION]
            if open_cases:
                reject(
                    f"批次 {batch_code} 还有 {len(open_cases)} 张未关闭的偏差单"
                    f"（{'、'.join(row['偏差单号'] for row in open_cases[:3])}），不能批准放行"
                )
            inspections = store.where("inspect", 批次编号=batch_code)
            if not inspections:
                reject(f"批次 {batch_code} 还没有任何检验单，放行单号 {code} 不能批准")
            undecided = [row for row in inspections if row["status"] in ("待检验", "不合格")]
            if undecided:
                reject(
                    f"批次 {batch_code} 还有 {len(undecided)} 张检验单没有确认结论"
                    f"（{'、'.join(row['检验单号'] for row in undecided[:3])}），不能批准放行"
                )
            samples = [row for row in store.where("retain", 批次编号=batch_code)
                       if row["status"] in ("已留样", "已到期")]
            if not samples:
                reject(f"批次 {batch_code} 还没有登记留样，放行单号 {code} 不能批准")
            if quantity <= 0:
                reject(f"放行单号 {code} 的放行数量必须大于 0")
            allowance = as_int(batch.get("已灌装数量")) - as_int(batch.get("已放行数量"))
            if quantity > allowance:
                reject(
                    f"放行单号 {code} 要放行 {quantity}，批次 {batch_code} 只剩 "
                    f"{max(0, allowance)} 可放行"
                )
            if not text_of(entry, "放行时间") and not str(values.get("放行时间") or "").strip():
                reject(f"放行单号 {code} 批准放行时必须写明放行时间")
            entry["放行时间"] = str(values.get("放行时间") or entry.get("放行时间") or "").strip()
            entry["检验依据"] = "、".join(
                row["检验单号"] for row in inspections if row["status"] in ("已检验", "已复检")
            )
            batch["已放行数量"] = as_int(batch.get("已放行数量")) + quantity
            batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "扣留批次":
            reason = str(values.get("扣留原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"放行单号 {code} 扣留批次时必须写明扣留原因")
            entry["扣留原因"] = reason
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None:
                batch["质量挂起"] = True
                batch["version"] = int(batch.get("version", 1)) + 1
        elif action == "撤回放行":
            reason = str(values.get("撤回原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"放行单号 {code} 撤回放行时必须写明撤回原因")
            shipped = [row for row in store.where("ship", 批次编号=batch_code)
                       if row["status"] in ("已发货", "已签收")]
            if shipped:
                reject(
                    f"批次 {batch_code} 已经有 {len(shipped)} 张发货单出厂"
                    f"（{'、'.join(row['发货单号'] for row in shipped[:3])}），不能撤回放行"
                )
            entry["撤回原因"] = reason
            batch = store.find_by("batch", "批次编号", batch_code)
            if batch is not None:
                batch["已放行数量"] = max(0, as_int(batch.get("已放行数量")) - quantity)
                batch["version"] = int(batch.get("version", 1)) + 1

    def related(self, entry) -> list[dict[str, Any]]:
        batch_code = text_of(entry, "批次编号")
        result: list[dict[str, Any]] = []
        batch = store.find_by("batch", "批次编号", batch_code)
        if batch is not None:
            result.append({
                "module": "batch",
                "label": f"生产批次 {batch_code}",
                "id": batch["id"],
                "status": batch["status"],
                "summary": f"已放行 {batch.get('已放行数量')}，已发货 {batch.get('已发货数量')}",
            })
        for row in store.where("inspect", 批次编号=batch_code):
            result.append({
                "module": "inspect",
                "label": f"检验单 {row['检验单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('检验项目')}：{row.get('检验结论') or '待出'}",
            })
        for row in store.where("ship", 批次编号=batch_code):
            result.append({
                "module": "ship",
                "label": f"发货单 {row['发货单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('收货单位')} {row.get('发货数量')}",
            })
        return result
