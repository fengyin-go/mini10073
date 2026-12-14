"""跨模块业务链路测试：每条用例都从一次用户操作追到下游单据的实际变化。

测试用独立的临时数据库，每个用例开始前重新灌一次示例数据，
这样断言看到的一定是本次操作产生的结果，而不是上一条用例的残留。
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

TMP_DIR = tempfile.mkdtemp(prefix="food-batch-tests-")
os.environ["WORKBENCH_DB"] = str(Path(TMP_DIR) / "workbench.sqlite3")

from app.routers.resource import create_entry, related_entries, run_action  # noqa: E402
from app.schemas import ActionPayload, EntryPayload  # noqa: E402
from app.services import service_for  # noqa: E402
from app.store import ConflictError, store  # noqa: E402


class FlowTestCase(unittest.TestCase):
    DB_PATH = Path(TMP_DIR) / "workbench.sqlite3"

    def setUp(self) -> None:
        # 每次都删库重灌，保证断言只看到本条用例产生的变化。
        if self.DB_PATH.exists():
            self.DB_PATH.unlink()
        store.__init__(str(self.DB_PATH))

    def act(self, module: str, entry_id: int, action: str, **kwargs):
        payload = ActionPayload(action=action, **kwargs)
        return run_action(module, entry_id, payload)

    def ok(self, module: str, entry_id: int, action: str, **kwargs):
        result = self.act(module, entry_id, action, **kwargs)
        self.assertTrue(result.ok, f"{module}/{entry_id}/{action} 应成功：{result.message}")
        return result

    def refused(self, module: str, entry_id: int, action: str, **kwargs):
        try:
            result = self.act(module, entry_id, action, **kwargs)
        except ConflictError as exc:
            return str(exc)
        self.assertFalse(result.ok, f"{module}/{entry_id}/{action} 应被拒绝")
        return result.message

    def create(self, module: str, values: dict, **kwargs):
        return create_entry(module, EntryPayload(values=values, **kwargs))

    def service(self, module: str):
        return service_for(module)

    def row(self, module: str, entry_id: int) -> dict:
        entry = self.service(module).get_entry(entry_id)
        self.assertIsNotNone(entry, f"{module}/{entry_id} 应存在")
        return entry


class SupplierMaterialFeedFlow(FlowTestCase):
    def test_material_refuses_supplier_not_admitted(self):
        result = self.create("material", {
            "原料批号": "MAT-2026-09", "原料名称": "铝箔膜", "供应商名称": "晨光包材",
            "到货数量": 300, "检验状态": "待检", "备注": "复检批次",
        })
        self.assertFalse(result.ok)
        self.assertIn("已准入", result.message)

    def test_material_refuses_unknown_supplier(self):
        result = self.create("material", {
            "原料批号": "MAT-2026-09", "原料名称": "脱脂奶粉", "供应商名称": "海川乳业",
            "到货数量": 300, "检验状态": "待检", "备注": "新供应商",
        })
        self.assertFalse(result.ok)
        self.assertIn("没有登记", result.message)

    def test_feed_confirm_deducts_material_and_adds_to_batch(self):
        feed = self.create("feed", {
            "投料编号": "FEED-0007", "批次编号": "BATC-2026-01", "原料批号": "MAT-2026-01",
            "投料数量": 300, "操作人": "孙鹏", "备注": "补料",
        }, operator="孙鹏").entry
        self.ok("feed", feed["id"], "确认投料", operator="孙鹏")
        self.assertEqual(self.row("material", 1)["可用数量"], 700)
        self.assertEqual(self.row("batch", 1)["已投料数量"], 1080)

    def test_feed_refuses_more_than_available(self):
        feed = self.create("feed", {
            "投料编号": "FEED-0007", "批次编号": "BATC-2026-01", "原料批号": "MAT-2026-01",
            "投料数量": 5000, "操作人": "孙鹏", "备注": "超量",
        }, operator="孙鹏").entry
        message = self.refused("feed", feed["id"], "确认投料", operator="孙鹏")
        self.assertIn("只剩", message)

    def test_feed_refuses_uninspected_material(self):
        feed = self.create("feed", {
            "投料编号": "FEED-0007", "批次编号": "BATC-2026-01", "原料批号": "MAT-2026-03",
            "投料数量": 100, "操作人": "孙鹏", "备注": "未检料",
        }, operator="孙鹏").entry
        message = self.refused("feed", feed["id"], "确认投料", operator="孙鹏")
        self.assertIn("已检验", message)

    def test_feed_review_rejects_same_person(self):
        message = self.refused("feed", 2, "提交复核", operator="孙鹏")
        self.assertIn("不能复核自己", message)

    def test_feed_withdraw_restores_material_and_batch(self):
        self.ok("feed", 2, "撤回投料", operator="孙鹏", values={"撤回原因": "称量有误"})
        self.assertEqual(self.row("material", 2)["可用数量"], 1300)
        self.assertEqual(self.row("batch", 1)["已投料数量"], 600)

    def test_supplier_cannot_suspend_with_pending_material(self):
        self.ok("supplier", 4, "准入供应商", operator="沈涛")
        message = self.refused("supplier", 4, "暂停供应商", operator="沈涛",
                               values={"暂停原因": "现场审核未通过"})
        self.assertIn("待检验", message)

    def test_supplier_clearance_returns_rejected_material(self):
        self.ok("supplier", 3, "清退供应商", operator="罗敏")
        self.assertEqual(self.row("material", 4)["status"], "已退货")
        self.assertEqual(self.row("material", 4)["可用数量"], 0)


class LineCleanFillFlow(FlowTestCase):
    def test_line_cannot_enable_without_reviewed_clean(self):
        message = self.refused("line", 3, "启用产线", operator="何斌")
        self.assertIn("已复核", message)

    def test_line_clean_fill_chain_updates_batch(self):
        self.ok("line", 2, "转入清洗", operator="马超")
        self.ok("clean", 5, "开始清洗", operator="钱伟")
        self.ok("clean", 5, "完成清洗", operator="钱伟", values={"完成时间": "2026-09-03T08:00"})
        self.ok("clean", 5, "提交复核", operator="马超")
        line = self.row("line", 2)
        self.assertEqual(line["status"], "运行中")
        self.assertEqual(line["最近清洗单"], "CLEN-0005")
        fill = self.create("fill", {
            "灌装编号": "FILL-0005", "批次编号": "BATC-2026-01", "灌装线号": "LINE-A2",
            "灌装数量": 100, "操作人": "陈晨", "备注": "换线补灌",
        }, operator="陈晨").entry
        self.ok("fill", fill["id"], "开始灌装", operator="陈晨")
        self.assertEqual(self.row("fill", fill["id"])["清洗单号"], "CLEN-0005")
        self.ok("fill", fill["id"], "完成灌装", operator="陈晨",
                values={"完成时间": "2026-09-03T11:00"})
        self.assertEqual(self.row("batch", 1)["已灌装数量"], 2900)

    def test_fill_refuses_line_not_running(self):
        message = self.refused("fill", 3, "开始灌装", operator="陈晨")
        self.assertIn("运行中", message)

    def test_fill_refuses_more_than_plan(self):
        fill = self.create("fill", {
            "灌装编号": "FILL-0006", "批次编号": "BATC-2026-01", "灌装线号": "LINE-A1",
            "灌装数量": 500, "操作人": "陈晨", "备注": "超量灌装",
        }, operator="陈晨").entry
        self.ok("fill", fill["id"], "开始灌装", operator="陈晨")
        message = self.refused("fill", fill["id"], "完成灌装", operator="陈晨")
        self.assertIn("计划产量", message)

    def test_clean_cannot_start_on_running_line(self):
        order = self.create("clean", {
            "清洗编号": "CLEN-0006", "产线编号": "LINE-A1", "清洗方式": "碱洗",
            "清洗时长": 40, "操作人": "钱伟", "备注": "班中清洗",
        }, operator="钱伟").entry
        message = self.refused("clean", order["id"], "开始清洗", operator="钱伟")
        self.assertIn("停机清洗", message)

    def test_clean_review_rejects_same_person(self):
        message = self.refused("clean", 3, "提交复核", operator="钱伟")
        self.assertIn("不能复核自己", message)


class KillBatchFlow(FlowTestCase):
    def test_kill_refuses_temperature_out_of_range(self):
        order = self.create("kill", {
            "杀菌编号": "KILL-0005", "批次编号": "BATC-2026-01", "杀菌方式": "巴氏杀菌",
            "杀菌温度": 40, "操作人": "吴磊", "备注": "参数错误",
        }, operator="吴磊").entry
        message = self.refused("kill", order["id"], "开始杀菌", operator="吴磊")
        self.assertIn("不在", message)

    def test_kill_void_rolls_back_batch_flag(self):
        self.ok("batch", 3, "开始投料", operator="王芳")
        order = self.create("kill", {
            "杀菌编号": "KILL-0005", "批次编号": "BATC-2026-03", "杀菌方式": "巴氏杀菌",
            "杀菌温度": 90, "操作人": "吴磊", "备注": "试产杀菌",
        }, operator="吴磊").entry
        self.ok("kill", order["id"], "开始杀菌", operator="吴磊")
        self.ok("kill", order["id"], "完成杀菌", operator="吴磊",
                values={"完成时间": "2026-09-03T10:00"})
        self.assertTrue(self.row("batch", 3)["杀菌完成"])
        self.ok("kill", order["id"], "作废杀菌", operator="吴磊",
                values={"作废原因": "温度记录仪故障"})
        self.assertFalse(self.row("batch", 3)["杀菌完成"])

    def test_kill_cannot_be_voided_after_filling(self):
        message = self.refused("kill", 1, "作废杀菌", operator="吴磊",
                               values={"作废原因": "补录错误"})
        self.assertIn("灌装", message)

    def test_batch_cannot_enter_pending_release_without_feed(self):
        self.ok("batch", 3, "开始投料", operator="王芳")
        message = self.refused("batch", 3, "转入待放行", operator="王芳")
        self.assertIn("投料", message)


class RetainInspectFlow(FlowTestCase):
    def test_retain_requires_filled_batch(self):
        message = self.refused("retain", 4, "登记留样", operator="郑楠")
        self.assertIn("灌装", message)

    def test_retain_refuses_abnormal_room(self):
        sample = self.create("retain", {
            "留样编号": "RETA-0005", "批次编号": "BATC-2026-01", "留样数量": 6,
            "留样位置": "冷藏三号库", "留样人": "郑楠", "备注": "换库留样",
        }, operator="郑楠").entry
        message = self.refused("retain", sample["id"], "登记留样", operator="郑楠")
        self.assertIn("运行中", message)

    def test_inspect_requires_sample(self):
        order = self.create("inspect", {
            "检验单号": "INSP-0005", "批次编号": "BATC-2026-03", "检验项目": "菌落总数",
            "检验人": "郑楠", "备注": "试产检验",
        }, operator="郑楠").entry
        message = self.refused("inspect", order["id"], "登记检验", operator="郑楠",
                               values={"检验结论": "合格"})
        self.assertIn("留样", message)

    def test_inspect_failure_opens_deviation(self):
        self.ok("inspect", 4, "判定不合格", operator="郑楠",
                values={"检验结论": "不合格"})
        entry = self.row("inspect", 4)
        self.assertTrue(entry["关联偏差"])
        created = store.where("deviation", 偏差单号=entry["关联偏差"])
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["批次编号"], "BATC-2026-01")
        self.assertTrue(self.row("batch", 1)["质量挂起"])

    def test_inspect_recheck_creates_quality_order(self):
        self.ok("inspect", 3, "发起复检", operator="冯雪")
        code = self.row("inspect", 3)["复检单号"]
        created = store.where("quality", 抽检单号=code)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["复检检验单"], "INSP-0003")


class DeviationReleaseFlow(FlowTestCase):
    def test_release_refuses_open_deviation(self):
        message = self.refused("release", 2, "批准放行", operator="李明",
                               values={"放行时间": "2026-09-03T09:00"})
        self.assertIn("偏差单", message)

    def test_release_after_deviation_closed(self):
        self.ok("deviation", 3, "启动调查", operator="李明")
        self.ok("deviation", 3, "给出结论", operator="李明",
                values={"结论内容": "灌装头磨损，已更换"})
        self.ok("deviation", 3, "关闭偏差", operator="王芳")
        self.assertFalse(self.row("batch", 2)["质量挂起"])
        self.ok("release", 2, "批准放行", operator="李明",
                values={"放行时间": "2026-09-03T09:00"})
        self.assertEqual(self.row("batch", 2)["已放行数量"], 2200)
        self.assertEqual(self.row("release", 2)["检验依据"], "INSP-0002")

    def test_deviation_close_rejects_owner(self):
        self.ok("deviation", 3, "启动调查", operator="李明")
        self.ok("deviation", 3, "给出结论", operator="李明",
                values={"结论内容": "灌装头磨损，已更换"})
        message = self.refused("deviation", 3, "关闭偏差", operator="李明")
        self.assertIn("不能自己关闭", message)

    def test_release_withdraw_blocked_by_shipment(self):
        message = self.refused("release", 1, "撤回放行", operator="赵强",
                               values={"撤回原因": "客户改单"})
        self.assertIn("发货单", message)

    def test_held_release_blocks_shipment(self):
        self.ok("release", 1, "扣留批次", operator="赵强",
                values={"扣留原因": "酸度复检未出"})
        order = self.create("ship", {
            "发货单号": "SHIP-0005", "批次编号": "BATC-2026-04", "收货单位": "餐饮渠道",
            "发货数量": 100, "发货人": "郭涛", "备注": "补发",
        }, operator="郭涛").entry
        message = self.refused("ship", order["id"], "确认发货", operator="郭涛")
        self.assertIn("扣留", message)

    def test_batch_release_requires_approved_release_order(self):
        message = self.refused("batch", 2, "批准放行", operator="李明")
        self.assertIn("放行单", message)


class ShipTraceFlow(FlowTestCase):
    def test_sign_generates_trace_per_fed_material(self):
        order = self.create("ship", {
            "发货单号": "SHIP-0004", "批次编号": "BATC-2026-04", "收货单位": "餐饮渠道",
            "发货数量": 300, "发货人": "郭涛", "备注": "冷链零担",
        }, operator="郭涛").entry
        self.ok("ship", order["id"], "确认发货", operator="郭涛")
        self.assertEqual(self.row("batch", 4)["已发货数量"], 1700)
        self.ok("ship", order["id"], "登记签收", operator="餐饮收货组")
        created = store.where("trace", 来源发货单="SHIP-0004")
        self.assertEqual({row["原料批号"] for row in created}, {"MAT-2026-01", "MAT-2026-02"})
        self.assertEqual(self.row("ship", order["id"])["追溯编号"], "、".join(
            row["追溯编号"] for row in created))

    def test_sign_rejects_shipper(self):
        message = self.refused("ship", 2, "登记签收", operator="郭涛")
        self.assertIn("不能自己签收", message)

    def test_return_voids_trace_and_restores_quantity(self):
        order = self.create("ship", {
            "发货单号": "SHIP-0004", "批次编号": "BATC-2026-04", "收货单位": "餐饮渠道",
            "发货数量": 300, "发货人": "郭涛", "备注": "冷链零担",
        }, operator="郭涛").entry
        self.ok("ship", order["id"], "确认发货", operator="郭涛")
        self.ok("ship", order["id"], "登记签收", operator="餐饮收货组")
        self.ok("ship", order["id"], "退回发货", operator="郭涛",
                values={"退回原因": "冷链断链"})
        self.assertEqual(self.row("batch", 4)["已发货数量"], 1400)
        self.assertTrue(all(row["status"] == "已作废"
                            for row in store.where("trace", 来源发货单="SHIP-0004")))

    def test_trace_refuses_material_not_fed(self):
        result = self.create("trace", {
            "追溯编号": "TRAC-0009", "批次编号": "BATC-2026-01", "原料批号": "MAT-2026-03",
            "扫码次数": 0, "备注": "误挂",
        }, operator="唐敏")
        self.assertFalse(result.ok)
        self.assertIn("没有投过", result.message)

    def test_trace_requires_signed_shipment(self):
        message = self.refused("trace", 3, "生成追溯", operator="唐敏",
                               values={"生成时间": "2026-09-03T12:00"})
        self.assertIn("已签收", message)


class RecallFlow(FlowTestCase):
    def test_recall_pulls_back_shipments_and_freezes_trace(self):
        self.ok("recall", 1, "发起召回", operator="赵强")
        self.assertEqual(self.row("ship", 1)["status"], "已退回")
        self.assertEqual(self.row("ship", 2)["status"], "已退回")
        self.assertEqual(self.row("trace", 1)["status"], "已冻结")
        self.assertEqual(self.row("release", 1)["status"], "已扣留")
        batch = self.row("batch", 4)
        self.assertTrue(batch["召回标记"])
        self.assertEqual(batch["已发货数量"], 0)

    def test_recall_complete_and_close(self):
        self.ok("recall", 1, "发起召回", operator="赵强")
        self.ok("recall", 1, "完成召回", operator="赵强")
        self.assertEqual(self.row("recall", 1)["追回数量"], 1400)
        self.ok("recall", 1, "关闭召回", operator="赵强",
                values={"关闭说明": "全部追回并销毁"})

    def test_recall_refuses_batch_without_shipment(self):
        order = self.create("recall", {
            "召回单号": "RECA-0009", "批次编号": "BATC-2026-02", "召回原因": "标签错印",
            "召回数量": 100, "发起人": "李明", "备注": "尚未出厂",
        }, operator="李明").entry
        message = self.refused("recall", order["id"], "发起召回", operator="李明")
        self.assertIn("已出厂", message)


class ShiftReportAuditFlow(FlowTestCase):
    def test_handover_lists_open_items(self):
        self.ok("shift", 1, "提交交接", operator="张建国")
        self.assertIn("DEVI-0002", self.row("shift", 1)["遗留事项清单"])

    def test_confirm_transfers_ownership(self):
        self.ok("shift", 1, "提交交接", operator="张建国")
        self.ok("shift", 1, "确认接班", operator="李明")
        self.assertEqual(self.row("deviation", 2)["责任人"], "李明")

    def test_confirm_requires_successor(self):
        message = self.refused("shift", 2, "确认接班", operator="李明")
        self.assertIn("不能代确认", message)

    def test_report_approval_creates_audit_record(self):
        self.ok("report", 1, "审核通过", operator="赵强",
                values={"审核意见": "数据齐全", "审核时间": "2026-09-03T15:00"})
        created = store.where("audit", 操作对象="报告 REPT-0001")
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["操作时间"], "2026-09-03T15:00")

    def test_report_approval_rejects_author(self):
        message = self.refused("report", 1, "审核通过", operator="郑楠",
                               values={"审核意见": "自审", "审核时间": "2026-09-03T15:00"})
        self.assertIn("不能审核自己", message)

    def test_audit_archive_records_archivist(self):
        self.ok("audit", 2, "归档记录", operator="唐敏")
        self.assertEqual(self.row("audit", 2)["归档人"], "唐敏")

    def test_audit_void_requires_reason(self):
        message = self.refused("audit", 2, "作废记录", operator="唐敏")
        self.assertIn("作废原因", message)


class ColdroomFlow(FlowTestCase):
    def test_abnormal_room_opens_deviation_for_stored_batches(self):
        self.ok("coldroom", 2, "标记异常", operator="林涛",
                values={"异常原因": "压缩机告警，当前温度高出设定 3.5 度"})
        created = [row for row in store.rows("deviation")
                   if "冷藏库 ROOM-02" in str(row.get("备注"))]
        self.assertEqual({row["批次编号"] for row in created},
                         {"BATC-2026-03", "BATC-2026-04"})

    def test_normal_room_cannot_be_marked_abnormal(self):
        message = self.refused("coldroom", 1, "标记异常", operator="林涛",
                               values={"异常原因": "例行检查"})
        self.assertIn("没有超过", message)

    def test_room_cannot_stop_with_stored_samples(self):
        message = self.refused("coldroom", 1, "停用库房", operator="林涛",
                               values={"停用原因": "库体检修"})
        self.assertIn("在架留样", message)

    def test_room_cannot_enable_with_drift(self):
        room = self.create("coldroom", {
            "库房编号": "ROOM-05", "库房名称": "冷藏五号库", "设定温度": 4,
            "当前温度": 9, "责任人": "林涛", "备注": "新库",
        }, operator="林涛").entry
        message = self.refused("coldroom", room["id"], "启用库房", operator="林涛")
        self.assertIn("偏离", message)


class IdempotencyAndConflict(FlowTestCase):
    def test_same_request_key_applies_once(self):
        first = self.ok("clean", 3, "提交复核", operator="马超", request_key="REQ-1")
        second = self.ok("clean", 3, "提交复核", operator="马超", request_key="REQ-1")
        self.assertEqual(first.version, second.version)
        self.assertIn("重复请求", second.message)
        self.assertEqual(self.row("clean", 3)["version"], 2)

    def test_stale_version_is_refused(self):
        self.ok("clean", 3, "提交复核", operator="马超")
        message = self.refused("clean", 3, "提交复核", operator="马超", expected_version=1)
        self.assertIn("已被他人更新", message)

    def test_receipt_records_the_action(self):
        self.ok("clean", 3, "提交复核", operator="马超", request_key="REQ-2")
        receipts = self.service("clean").receipts(3)
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["action"], "提交复核")

    def test_create_entry_is_idempotent_by_request_key(self):
        values = {"留样编号": "RETA-0006", "批次编号": "BATC-2026-01", "留样数量": 4,
                  "留样位置": "冷藏一号库", "留样人": "郑楠", "备注": "补留"}
        first = self.create("retain", values, operator="郑楠", request_key="NEW-1")
        second = self.create("retain", values, operator="郑楠", request_key="NEW-1")
        self.assertTrue(first.ok and second.ok)
        self.assertEqual(first.entry["id"], second.entry["id"])
        self.assertIn("重复请求", second.message)

    def test_create_entry_reports_missing_fields(self):
        result = self.create("batch", {"产品名称": "草莓酸奶"})
        self.assertFalse(result.ok)
        self.assertIn("缺少必填字段", result.message)

    def test_related_endpoint_returns_cross_module_rows(self):
        rows = related_entries("batch", 4)
        modules = {row["module"] for row in rows}
        self.assertIn("ship", modules)
        self.assertIn("trace", modules)

    def test_duplicate_code_is_refused(self):
        result = self.create("batch", {
            "批次编号": "BATC-2026-01", "产品名称": "草莓酸奶", "计划产量": 100,
            "生产日期": "2026-09-10", "责任人": "张建国", "备注": "重复登记",
        })
        self.assertFalse(result.ok)
        self.assertIn("已经存在", result.message)


class SeedConsistency(FlowTestCase):
    def test_seed_cross_references_resolve(self):
        for module in store.module_names():
            for row in store.rows(module):
                self.assertGreaterEqual(int(row["version"]), 1, f"{module} 记录缺少版本号")
        batch_codes = {row["批次编号"] for row in store.rows("batch")}
        for module in ("feed", "kill", "fill", "retain", "inspect", "release", "ship"):
            for row in store.rows(module):
                self.assertIn(row["批次编号"], batch_codes, f"{module} 指向不存在的批次")
        material_codes = {row["原料批号"] for row in store.rows("material")}
        for row in store.rows("feed"):
            self.assertIn(row["原料批号"], material_codes)
        line_codes = {row["产线编号"] for row in store.rows("line")}
        for row in store.rows("clean"):
            self.assertIn(row["产线编号"], line_codes)
        for row in store.rows("fill"):
            self.assertIn(row["灌装线号"], line_codes)

    def test_batch_quantities_match_downstream_orders(self):
        for batch in store.rows("batch"):
            code = batch["批次编号"]
            fed = sum(int(row["投料数量"]) for row in store.where("feed", 批次编号=code)
                      if row["status"] in ("已投料", "已复核"))
            self.assertEqual(fed, int(batch["已投料数量"]), f"{code} 的已投料数量对不上")
            filled = sum(int(row["灌装数量"]) for row in store.where("fill", 批次编号=code)
                         if row["status"] == "已完成")
            self.assertEqual(filled, int(batch["已灌装数量"]), f"{code} 的已灌装数量对不上")
            shipped = sum(int(row["发货数量"]) for row in store.where("ship", 批次编号=code)
                          if row["status"] in ("已发货", "已签收"))
            self.assertEqual(shipped, int(batch["已发货数量"]), f"{code} 的已发货数量对不上")

    def test_material_available_matches_arrival_minus_feed(self):
        for material in store.rows("material"):
            code = material["原料批号"]
            used = sum(int(row["投料数量"]) for row in store.where("feed", 原料批号=code)
                       if row["status"] in ("已投料", "已复核"))
            if material["status"] in ("不合格", "已退货"):
                self.assertEqual(int(material["可用数量"]), 0)
            else:
                self.assertEqual(int(material["可用数量"]),
                                 int(material["到货数量"]) - used, f"{code} 的可用数量对不上")

    def test_overview_counts_every_module(self):
        overview = store.overview()
        self.assertEqual(overview["cards"][0]["value"], 20)
        self.assertEqual(len(overview["modules"]), 20)


if __name__ == "__main__":
    unittest.main()
