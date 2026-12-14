# 食品加工批次追溯台

食品车间围绕生产批次安排投料、杀菌与灌装，出厂放行要凭确认过的检验记录交接。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8100/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5273/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8100`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 生产批次 | `batch` | 生产批次 | 批次编号、产品名称、计划产量 |
| 原料批次 | `material` | 原料批次 | 原料批号、原料名称、供应商名称 |
| 投料记录 | `feed` | 投料记录 | 投料编号、批次编号、原料批号 |
| 杀菌记录 | `kill` | 杀菌记录 | 杀菌编号、批次编号、杀菌方式 |
| 灌装记录 | `fill` | 灌装记录 | 灌装编号、批次编号、灌装线号 |
| 留样记录 | `retain` | 留样 | 留样编号、批次编号、留样数量 |
| 检验记录 | `inspect` | 检验单 | 检验单号、批次编号、检验项目 |
| 出厂放行 | `release` | 放行单 | 放行单号、批次编号、放行数量 |
| 发货交接 | `ship` | 发货单 | 发货单号、批次编号、收货单位 |
| 生产线 | `line` | 生产线 | 产线编号、产线名称、设计产能 |
| 清洗记录 | `clean` | 清洗记录 | 清洗编号、产线编号、清洗方式 |
| 偏差处理 | `deviation` | 偏差单 | 偏差单号、批次编号、偏差描述 |
| 供应商 | `supplier` | 供应商 | 供应商编号、供应商名称、供货品类 |
| 班次交接 | `shift` | 班次交接单 | 交接单号、班次名称、交班人 |
| 质量抽检 | `quality` | 抽检单 | 抽检单号、批次编号、抽检项目 |
| 批次报告 | `report` | 报告 | 报告编号、批次编号、报告类型 |
| 审计记录 | `audit` | 审计记录 | 审计编号、操作对象、操作类型 |
| 批次追溯 | `trace` | 追溯记录 | 追溯编号、批次编号、原料批号 |
| 召回单 | `recall` | 召回单 | 召回单号、批次编号、召回原因 |
| 冷藏库 | `coldroom` | 冷藏库 | 库房编号、库房名称、设定温度 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
