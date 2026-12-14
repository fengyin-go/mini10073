"""质量抽检领域服务：抽检要本批次已经灌装完成，判定不合格同样会开出偏差单。

发起复检会为本批次开一张检验单，让复检结论落在检验记录里，
抽检单只记下复检检验单号，两条链互相能回查。
"""
from __future__ import annotations

from typing import Any

from app.services.base import (
    BaseModuleService,
    new_code,
    open_deviation,
    reject,
    text_of,
)
from app.store import store


class QualityService(BaseModuleService):
    MODULE = "quality"
    ENTITY = "抽检单"
    LIST_FIELDS = ["抽检单号", "批次编号", "抽检项目", "抽检结论", "抽检人", "备注"]
    DETAIL_FIELDS = ["复检检验单", "关联偏差"]
    REQUIRED_FIELDS = ["抽检单号", "批次编号", "抽检项目", "抽检人"]
    STATUS_ORDER = ["待抽检", "已抽检", "不合格", "已复检"]
    ACTION_RULES = {"登记抽检": "已抽检", "判定不合格": "不合格", "发起复检": "已复检"}
    TRANSITIONS = {
        "登记抽检": ["待抽检"],
        "判定不合格": ["待抽检", "已抽检"],
        "发起复检": ["不合格"],
    }
    NEGATIVE_ACTIONS = ["判定不合格"]
    CLOSED_STATUSES = ["已抽检", "已复检"]
    LINKS = [{"label": "生产批次", "module": "batch", "field": "批次编号"}]

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        code = text_of(record, "抽检单号")
        if store.find_by("quality", "抽检单号", code) is not None:
            reject(f"抽检单号 {code} 已经存在，不能重复登记")
        if store.find_by("batch", "批次编号", text_of(record, "批次编号")) is None:
            reject(f"批次 {text_of(record, '批次编号')} 不存在，抽检单号 {code} 无法登记")

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        for field, default in (("复检检验单", ""), ("关联偏差", "")):
            entry.setdefault(field, default)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "抽检单号")
        batch_code = text_of(entry, "批次编号")
        if action == "登记抽检":
            filled = [row for row in store.where("fill", 批次编号=batch_code)
                      if row["status"] == "已完成"]
            if not filled:
                reject(f"批次 {batch_code} 还没有完成的灌装记录，抽检单号 {code} 不能登记抽检")
            verdict = str(values.get("抽检结论") or entry.get("抽检结论") or "").strip()
            if verdict != "合格":
                reject(
                    f"抽检单号 {code} 的抽检结论是「{verdict or '空'}」，"
                    "登记抽检只接受合格结论，不合格请走判定不合格"
                )
            entry["抽检结论"] = verdict
        elif action == "判定不合格":
            verdict = str(values.get("抽检结论") or entry.get("抽检结论") or "").strip()
            if verdict != "不合格":
                reject(
                    f"抽检单号 {code} 的抽检结论是「{verdict or '空'}」，判定不合格必须写明不合格结论"
                )
            if not operator:
                reject(f"抽检单号 {code} 判定不合格时必须带上抽检人")
            entry["抽检结论"] = verdict
            case = open_deviation(
                batch_code,
                f"{text_of(entry, '抽检项目')}抽检不合格",
                "抽检样本",
                operator,
                f"抽检单 {code}",
            )
            entry["关联偏差"] = case["偏差单号"]
        elif action == "发起复检":
            if not operator:
                reject(f"抽检单号 {code} 发起复检时必须带上复检人")
            recheck = store.append("inspect", {
                "status": "待检验",
                "pending": True,
                "abnormal": False,
                "检验单号": new_code("INSP", "inspect"),
                "批次编号": batch_code,
                "检验项目": text_of(entry, "抽检项目"),
                "检验结论": "",
                "检验人": operator,
                "备注": f"由抽检单 {code} 发起复检",
                "复检单号": "",
                "关联偏差": text_of(entry, "关联偏差"),
            })
            entry["复检检验单"] = recheck["检验单号"]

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
                "summary": f"质量挂起：{'是' if batch.get('质量挂起') else '否'}",
            })
        for row in store.where("inspect", 批次编号=batch_code):
            result.append({
                "module": "inspect",
                "label": f"检验单 {row['检验单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('检验项目')}：{row.get('检验结论') or '待出'}",
            })
        for row in store.where("deviation", 批次编号=batch_code):
            result.append({
                "module": "deviation",
                "label": f"偏差单 {row['偏差单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": row.get("偏差描述", ""),
            })
        return result
