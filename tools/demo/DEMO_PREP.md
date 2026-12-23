# 《智能招聘平台》离线三角色演示准备说明

> 套件目录：`tools/demo/`（位于仓库根目录内，不依赖个人桌面目录）

---

## 一、演示材料清单

| 文件 | 用途 |
| --- | --- |
| `tools/demo/start_mock_openai.ps1` | 启动本地 OpenAI 兼容测试服务（默认 `http://127.0.0.1:18888`）；自动探测已激活虚拟环境/`backend/.venv`，也支持 `-PythonExe <路径>` 或 `$env:PYTHON_EXE` |
| `tools/demo/mock_openai_server.py` | 支持**技能抽取**（自动截取简历原文切片）、**人岗匹配分析**与**结构化面试题生成**的三合一本地测试服务 |
| `tools/demo/synthetic_resume.txt` | 合成简历材料（含合成联系方式与 Python/FastAPI/MySQL/Redis 技能经历） |

> `launch_local_demo.ps1` / `stop_local_demo.ps1` 的持久化目录默认取仓库根目录下 `.local\thesis_demo_persistent`，也可通过 `-PersistDir` 参数或环境变量 `THESIS_DEMO_PERSIST_DIR` 覆盖；Python 解释器默认取已激活虚拟环境、`$env:THESIS_DEMO_PYTHON_EXE`、仓库内 `.venv`/`backend\.venv` 或 PATH 中的 `python`，也可通过 `-PythonExe` 指定。

---

## 二、数据库迁移与启动顺序

1. **创建空库**：在 MySQL 8.0.46 中创建空库，确保 `backend/.env` 中 `DB_NAME` 与实际库名一致。
2. **Alembic 迁移**：
   - **全新空库**：在 `backend` 目录执行：
     ```powershell
     python -m alembic upgrade head
     python -m alembic current
     ```
     预期输出 `0002 (head)`，生成 **21 张业务表**（连同 `alembic_version` 共 22 张表）。
   - **未登记存量库**：仅限**已核对物理结构与 `0001` 完全一致**的存量库，**先全量备份**，再依次执行：
     ```powershell
     python -m alembic stamp 0001
     python -m alembic upgrade head
     python -m alembic current
     ```
3. **启动顺序**：
   - 启动本地测试模型服务（仓库根目录）：
     ```powershell
     .\tools\demo\start_mock_openai.ps1
     # 或显式指定解释器：.\tools\demo\start_mock_openai.ps1 -PythonExe <虚拟环境python.exe>
     ```
   - 在 `backend` 目录启动 FastAPI：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`；
   - 在 `frontend` 目录执行 `npm ci` 后启动 Vue：`npm run dev`。

---

## 三、AI 演示配置（`backend/.env`）

```ini
LLM_API_KEY=mock-key-for-demo
LLM_BASE_URL=http://127.0.0.1:18888/v1
LLM_MODEL=mock-primary-qwen
LLM_FALLBACK_MODEL=mock-fallback-qwen
```

---

## 四、三角色演示操作顺序（重要前置顺序）

> **前置约束**：**猎头账号须先在注册页完成注册，企业建岗后才能在定向邀请列表中选中该猎头。**

1. **先注册独立猎头**：访问 `/register` 选择「猎头」注册账号。
2. **企业主管注册并建岗邀请**：
   - 访问 `/register` 选择企业端并点击「**创建新企业**」注册主管账号（天然拥有主管权限）；
   - 进入 `/jobs` 创建岗位，进入 `/jobs/<job_id>` 点击**确认需求**并**定向邀请**已注册猎头。
3. **猎头承接**：
   - 猎头登录进入 `/assignments` → `/assignments/<assignment_id>` 点击**接受**（状态变为「已承接·授权有效」）。
4. **求职者上传合成简历并投递**：
   - 访问 `/register` 注册求职者账号，进入 `/jobseeker/resume` 完善基础档案并上传 `tools/demo/synthetic_resume.txt`；
   - 进入 `/jobs/<job_id>` 向负责猎头发起投递，在 `/applications` 核实投递记录状态为「已投递」。
5. **猎头从该笔投递转推荐、抽取技能、同岗位匹配并交付**：
   - 从这笔投递转为推荐草稿（`recommendation.application_id` 对应本轮投递 ID）；
   - 在候选人工作区 `/candidates/<candidate_id>` 完成正文解析、**AI 技能抽取**（技能核对 Tab）、**同岗位人岗匹配**（匹配记录 Tab）并追加沟通记录；
   - 进入 `/recommendations/<rec_id>` 关联沟通依据并提交交付快照，推荐状态变为「**已推荐**」（对应状态码 `recommended`）。
6. **企业端接收、面试题回看与终态推进**：
   - 企业主管进入 `/recommendations/<rec_id>` 提交推荐反馈「接收」（`accepted`）；
   - 点击「**生成面试题**」生成题组，**硬刷新页面**确认刷新前后题组 ID 一致且内容可完整回看；
   - 提交面试反馈依次推进至「面试中（`interviewing`）」→「已通过（`passed`）」。
