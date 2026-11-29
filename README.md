# 剪云戏班·皮影关节铆接返调

根据关节的试摆和手感台读数分流松铆、紧铆与返测。

## 业务背景

剪云皮影戏班工坊，4 名修造员、2 名排练助理，维护巡演角色的活动关节。

排练助理先观察回摆，再送台记录启动扭矩与侧隙，修造员逐件判断是否压紧、放松或保留。

- 单看启动扭矩容易漏掉低回摆且高侧隙的混合状况。
- 不同长度的摇臂不宜直接比较施力读数。
- 相互冲突的读数缺少独立复测清单，可能造成返调方向错误。

- 上游输入为台架输出启动测力、着力点到轴心距离、侧隙、回摆角，以及历史师傅返调标签。
- 下游交付为按放松铆钉、压紧铆钉、保持现状和台架复测四条路线交给修造员。

## 算法与数据口径

**浅层决策树 AdaBoost（SAMME）**

按测力 × 摇臂力臂换算启动扭矩。训练 60 棵深度最多为两层的树，由 SAMME 加重错判关节的权重。取权重归一后的最高类别票占比；票占比低于门槛、出现同票或特征越出训练范围时改派台架复测。独立留出报告三类混淆矩阵和宏平均 F1，票占比不当作校准概率。

种子文件名为 `剪云_皮影关节试摆_2026-11-25.csv`。CSV 按下表顺序提供字段，最多 5,000 行。样本编号在同一数据版本内唯一。服务用规范化行内容的 SHA-256 对导入去重并保留实际计算所用的输入版本。

| 列 | 用途 | 类型 | 范围或选项 |
|---|---|---|---|
| `sample_id` | 关节样件 | text | 见业务口径 |
| `split` | 样件分组 | text | `训练`、`留出`、`待调` |
| `figure` | 角色与关节部位 | text | 见业务口径 |
| `force_cn` | 启动测力 厘牛 | number | 1 至 900 |
| `lever_mm` | 测力臂 毫米 | number | 5 至 150 |
| `play_mm` | 侧隙 毫米 | number | 0 至 3 |
| `return_deg` | 回摆角 度 | number | 0 至 80 |
| `target` | 师傅复核结论 | text | `放松铆钉`、`压紧铆钉`、`保持现状` |

计算参数为 **直派工位最低票占比**，取值 0.35 至 0.95，默认 0.55。在 `POST /api/runs` 的 JSON 中使用 `parameter` 字段传入。

## 一次当班交接

1. 08:30 台架助理交出剪云_皮影关节试摆_2026-11-25.csv。
2. 08:45 对照 144 条历史训练、36 条独立留出与 8 条待调关节。
3. 09:00 以 0.55 加权票占比作为直接返调门槛。
4. 09:20 JY-P01 进入放松工位，JY-P02 进入压紧工位。
5. 09:25 JY-P03 保留，超历史扭矩的 JY-P04 进入复测。
6. 09:40 复核员按三类混淆矩阵检查方向错判。
7. 10:15 修造员按工位清单接收关节并将实修结果回填到下一批底稿。
8. 收班后对已签发的松铆与紧铆件分层抽检，按各件抽中机会估算各工位错派比例。

## 快速启动

在本项目根目录执行。复制示例环境前先检查是否已有 `.env`。示例中的连接口令供本机演示，部署时为每个项目设置独立的 JWT 密钥和数据库口令。

```sh
test -e .env || cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:19455/healthz
```

API 使用 `http://127.0.0.1:19455`，接口定义为 `/openapi.json`。数据库端口为 `127.0.0.1:17955`。Nginx 网关、FastAPI、Python worker、MySQL 8.0 和 Redis 组成完整服务。数据库、队列缓存和 CSV 文件使用各自的命名卷。

| 演示账号 | 权限 |
|---|---|
| `analyst@demo.local` | 读取，导入 CSV，提交计算 |
| `reviewer@demo.local` | 读取，签发或暂缓交接 |
| `viewer@demo.local` | 只读，下载结果和已签发的交接单 |

演示账号共用密码 `Yangfan-demo-2026`。关闭自动初始化可设 `SEED_DEMO=false`，也可以执行上述 seed 命令手动初始化。已有数据和账号保留原有内容。

## API 流程

| 操作 | 接口 | 要点 |
|---|---|---|
| 获取 JWT | `POST /api/auth/login` | JSON 包含 `email` 和 `password`。后续请求传 `Authorization: Bearer <token>` |
| 查看数据 | `GET /api/datasets` | 返回数据版本与校验和。附加 `/{dataset_id}/csv` 下载有效 CSV 样板 |
| 导入数据 | `POST /api/datasets` | JSON 包含 `name` 与完整 CSV 字符串 `csv` |
| 创建计算 | `POST /api/runs` | JSON 包含 `dataset_id`、`label`、`parameter`，返回计算 ID |
| 取结果 | `GET /api/runs/{run_id}` | 等待 `succeeded` 或 `failed`，完成后附加 `/csv` 下载结果 |
| 查业务交接建议 | `GET /api/domain/joint-benches/{run_id}` | 返回项目专用的工位、样本或处置摘要 |
| 签审 | `POST /api/runs/{run_id}/review` | JSON 包含 `decision`、`samples`、`note` |
| 下载交接单 | `GET /api/runs/{run_id}/handoff.csv` | 签发后可下载，包含选中样本与交接记录 |
| 发起抽检 | `POST /api/domain/cross-checks/{run_id}` | JSON 包含 `quota`。签发后按固定名额生成样件，重复提交返回原设计 |
| 取盲检清单 | `GET /api/domain/cross-checks/{run_id}/samples` | 打乱的样件编号与部位，不暴露原派方向、工位和票占比分组 |
| 回填复核 | `POST /api/domain/cross-checks/{run_id}/findings` | JSON 包含 `sample_id`、`verdict`、`note`。仅复核员可回填，同件晚到记录覆盖旧结论 |
| 估算错派率 | `GET /api/domain/cross-checks/{run_id}/estimate` | 按各件抽中机会估算各工位错派率；缺复核结果时给出上下界估计范围 |
| 查审计 | `GET /api/audit` | 最近 100 条业务变更 |

**收班抽检**

签发交接单后可发起收班抽检。总体是已签发交接件中派往「放松铆钉」「压紧铆钉」的样件，按「工位 × 加权票占比高低」分成若干组。整班名额固定（`quota`，默认 2）：名额足够每组一件时每组至少抽一件；名额不足每组一件时随机挑选分组，每个非空组都有抽中机会。每件记录其一阶抽中概率。

复核员在交卷前只拿到打乱的样件编号与部位，看不到原派方向、工位或票占比分组。直到抽中样件全部回填，抽检概况才公开分组与抽中概率。抽签中断后再次提交同一计算单与名额，沿用已保存的样件；重复提交不会重复发单，名额一经确定不可更改。

估算按每件抽中概率取逆概率权重，逐工位估算总体错派率。尚未回填的抽样件在其误差上取两端：下界视为全部正确、上界视为全部错派，得到估计范围。晚到的复核记录回填后范围收紧，抽中样件全部回填时范围收缩为点估计。

可用 Python 标准库解析登录返回的 JWT：

```sh
API=http://127.0.0.1:19455
TOKEN=$(curl -fsS "$API/api/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$API/api/datasets" -H "Authorization: Bearer $TOKEN"
```

## 开发与运行

- `backend/src/business` 实现本项目的输入、算法和业务交接，主要模块为 `algorithm.py`, `benches.py`, `booster.py`, `demo.py`, `inspection.py`, `measurements.py`, `profile.py`, `routes.py`。
- `backend/src/routes`、`controllers`、`services` 处理 HTTP、数据版本、异步执行、签审、导出和审计。
- `backend/src/models`、`schemas` 定义持久化和接口数据。角色 `analyst/reviewer/viewer`、任务状态 `queued/running/succeeded/failed`、决定 `approve/hold` 定义在 `backend/src/constants/workflow.py`，被路由、worker、请求模型和数据模型使用。
- `backend/migrations/bootstrap.py` 初始化数据库表。修改代码后可执行 `docker compose up -d --build --wait` 重新装载。
- 本地开发可以先用 Compose 单独启动 `db` 和 `redis`，再在 `backend` 中按 `requirements.txt` 安装 Python 3.11 依赖。通过 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`JWT_ISSUER` 和可写的 `ARTIFACTS_DIR` 配置进程，运行 `uvicorn src.main:app --port 8000` 与 `python -m src.worker`。开发机的 Redis 可使用本地实例或为容器配置临时回环端口。
- `docker compose down` 停止本项目服务并保留数据卷。需要清空模拟数据时手动执行 `docker compose down -v --remove-orphans`。
- 业务示例均为模拟数据。模型输出供交接与现场复核。项目授权沿用工作区及交付方约定。

[验收记录](../../test-artifacts/yangfan-16-shadow-joint/TESTING.md)
