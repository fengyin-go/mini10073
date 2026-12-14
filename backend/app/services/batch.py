"""生产批次领域服务：批次是整条追溯链的骨架，四个数量字段由下游单据真实写入。

开始投料要看到还有可用的已检验原料；转入待放行要本批次已经投料、杀菌完成并灌装过；
批准放行要本批次有一张已经批准的放行单、一份已留样，并且没有未关闭的偏差单。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_int, reject, text_of
from app.store import store

OPEN_DEVIATION = ("待调查", "调查中", "已结论")


class BatchService(BaseModuleService):
    MODULE = "batch"
    ENTITY = "生产批次"
    LIST_FIELDS = ["批次编号", "产品名称", "计划产量", "生产日期", "责任人", "备注"]
    DETAIL_FIELDS = ["已投料数量", "已灌装数量", "已放行数量", "已发货数量",
                     "杀菌完成", "质量挂起", "召回标记"]
    REQUIRED_FIELDS = ["批次编号", "产品名称", "计划产量", "生产日期", "责任人"]
    INT_FIELDS = ["计划产量"]
    STATUS_ORDER = ["待投料", "生产中", "待放行", "已放行"]
    ACTION_RULES = {"开始投料": "生产中", "转入待放行": "待放行", "批准放行": "已放行"}
    TRANSITIONS = {
        "开始投料": ["待投料"],
        "转入待放行": ["生产中"],
        "批准放行": ["待放行"],
    }
    CLOSED_STATUSES = ["已放行"]
    LINKS = [
        {"label": "本批次投料记录", "module": "feed", "field": "批次编号"},
        {"label": "本批次杀菌记录", "module": "kill", "field": "批次编号"},
        {"label": "本批次灌装记录", "module": "fill", "field": "批次编号"},
        {"label": "本批次检验单", "module": "inspect", "field": "批次编号"},
    ]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "批次编号")
        if store.find_by("batch", "批次编号", code) is not None:
            reject(f"批次编号 {code} 已经存在，不能重复登记")
        if as_int(record.get("计划产量")) <= 0:
            reject(f"批次编号 {code} 的计划产量必须大于 0")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (
            ("已投料数量", 0), ("已灌装数量", 0), ("已放行数量", 0), ("已发货数量", 0),
            ("杀菌完成", False), ("质量挂起", False), ("召回标记", False),
        ):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "批次编号")
        if action == "开始投料":
            if entry.get("召回标记"):
                reject(f"批次 {code} 正在召回，不能重新开始投料")
            usable = [row for row in store.rows("material")
                      if row["status"] == "已检验" and as_int(row.get("可用数量")) > 0]
            if not usable:
                reject(f"批次 {code} 开始投料时没有任何可用的已检验原料")
        elif action == "转入待放行":
            if as_int(entry.get("已投料数量")) <= 0:
                reject(f"批次 {code} 还没有任何已确认的投料，不能转入待放行")
            if not entry.get("杀菌完成"):
                reject(f"批次 {code} 还没有完成的杀菌记录，不能转入待放行")
            if as_int(entry.get("已灌装数量")) <= 0:
                reject(f"批次 {code} 还没有完成的灌装记录，不能转入待放行")
        elif action == "批准放行":
            approved = [row for row in store.where("release", 批次编号=code)
                        if row["status"] == "已放行"]
            if not approved:
                reject(f"批次 {code} 还没有已批准的放行单，不能在批次上批准放行")
            samples = [row for row in store.where("retain", 批次编号=code)
                       if row["status"] in ("已留样", "已到期")]
            if not samples:
                reject(f"批次 {code} 还没有登记留样，不能批准放行")
            open_cases = [row for row in store.where("deviation", 批次编号=code)
                          if row["status"] in OPEN_DEVIATION]
            if open_cases:
                reject(
                    f"批次 {code} 还有 {len(open_cases)} 张未关闭的偏差单"
                    f"（{'、'.join(row['偏差单号'] for row in open_cases[:3])}），不能批准放行"
                )
            entry["质量挂起"] = False

    def related(self, entry) -> list[dict[str, Any]]:
        code = text_of(entry, "批次编号")
        result: list[dict[str, Any]] = []
        for module, field, label in (
            ("feed", "批次编号", "投料记录"),
            ("kill", "批次编号", "杀菌记录"),
            ("fill", "批次编号", "灌装记录"),
            ("retain", "批次编号", "留样"),
            ("inspect", "批次编号", "检验单"),
            ("quality", "批次编号", "抽检单"),
            ("deviation", "批次编号", "偏差单"),
            ("release", "批次编号", "放行单"),
            ("ship", "批次编号", "发货单"),
            ("trace", "批次编号", "追溯记录"),
            ("recall", "批次编号", "召回单"),
            ("report", "批次编号", "报告"),
        ):
            for row in store.where(module, **{field: code}):
                result.append({
                    "module": module,
                    "label": f"{label} {row.get(field) or row['id']}",
                    "id": row["id"],
                    "status": row["status"],
                    "summary": row.get("备注", ""),
                })
        return result
