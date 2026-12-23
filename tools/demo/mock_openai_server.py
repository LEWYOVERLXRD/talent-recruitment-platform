import json
import os
import pathlib
import re
import tempfile
import time
from fastapi import FastAPI, Request
import uvicorn

app = FastAPI(title="Thesis Demo Local OpenAI-Compatible Test Server")

PORT = int(os.getenv("MOCK_OPENAI_PORT", "18888"))
LOG_PATH = os.getenv("MOCK_OPENAI_LOG")
REQUESTS = []


def detect_task_kind(system_prompt: str) -> str:
    if "技能抽取" in system_prompt:
        return "skill_extract"
    if "结构化的面试题组" in system_prompt or "面试题" in system_prompt:
        return "interview_questions"
    return "match_analysis"


def extract_evidence_from_prompt(user_prompt: str, keyword: str) -> str:
    text = user_prompt
    try:
        parsed = json.loads(user_prompt)
        if isinstance(parsed, dict):
            for k in ("resume_text", "parsed_text", "text", "content"):
                if isinstance(parsed.get(k), str) and keyword.lower() in parsed[k].lower():
                    text = parsed[k]
                    break
    except Exception:
        pass
    m = re.search(rf"[^\"\n\r]{{0,25}}{re.escape(keyword)}[^\"\n\r]{{0,25}}", text, re.IGNORECASE)
    if m:
        return m.group(0).strip()
    return keyword


def build_response_content(task_kind: str, model: str, user_prompt: str = "") -> str:
    if task_kind == "skill_extract":
        skills = []
        for name, cat in [
            ("Python", "编程语言"),
            ("FastAPI", "后端框架"),
            ("MySQL", "数据库"),
            ("Redis", "缓存中间件"),
        ]:
            ev = extract_evidence_from_prompt(user_prompt, name)
            if ev:
                skills.append({"name": name, "category": cat, "evidence": ev})
        return json.dumps({"skills": skills}, ensure_ascii=False)

    if task_kind == "interview_questions":
        return json.dumps(
            {
                "questions": [
                    {
                        "question": f"[{model}] 请结合简历中的招聘平台项目，说明 FastAPI 异步接口如何避免阻塞事件循环并保证 MySQL 事务一致性？",
                        "purpose": "考察 Python 异步后端架构与事务边界控制能力",
                        "key_points": [
                            "区分同步阻塞 IO 与 async 协程调度，避免在事件循环中执行耗时阻塞操作",
                            "明确行锁/乐观锁粒度，并在调用外部大模型接口前释放数据库长事务",
                        ],
                    },
                    {
                        "question": f"[{model}] 在 MySQL 8.0 存量业务库接入 Alembic 时，如何保证表结构演进的幂等性与线上零停机？",
                        "purpose": "考察数据库基线治理、版本登记与增量迁移工程经验",
                        "key_points": [
                            "先核对存量库物理 DDL 与基线脚本完全一致，备份后再 stamp 基线版本并 upgrade",
                            "优先采用向后兼容的加列、先扩后缩策略，避免长表锁阻塞线上读写",
                        ],
                    },
                    {
                        "question": f"[{model}] 如何利用 Redis 缓解高并发查询压力，并处理缓存穿透、击穿与数据一致性问题？",
                        "purpose": "考察缓存架构设计与线上容错能力",
                        "key_points": [
                            "结合布隆过滤器或空值缓存防穿透，使用互斥锁或逻辑过期防热点击穿",
                            "通过先更新库再删缓存及延迟双删策略降低最终不一致窗口",
                        ],
                    },
                ]
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "match_score": 91 if "primary" in model else 88,
            "match_points": [
                "候选人具备 Python、FastAPI、MySQL 与 Redis 全栈后端经验，与岗位核心要求高度吻合",
                "拥有 Alembic 迁移治理及高并发系统优化实战经历",
            ],
            "mismatch_points": [
                "需在技术面中进一步核实大规模集群压测与故障演练细节",
            ],
            "extracted_skills": ["Python", "FastAPI", "MySQL", "Redis"],
            "questions_to_ask": [
                "请结合过往项目介绍如何排查 FastAPI 异步接口中的隐性同步阻塞？",
                "如何确保存量数据库纳入 Alembic 迁移管理时不引发历史表冲突？",
            ],
            "summary": f"候选人与资深 Python 后端架构师岗位核心技术栈匹配度高（由本地测试服务 {model} 评估）。",
        },
        ensure_ascii=False,
    )


@app.get("/health")
async def health():
    return {"status": "ok", "service": "mock-openai-server", "port": PORT}


@app.get("/__control/requests")
async def get_requests():
    return {"count": len(REQUESTS), "requests": REQUESTS}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    model = body.get("model", "mock-primary-qwen")
    messages = body.get("messages", [])
    sys_prompt = messages[0].get("content", "") if messages else ""
    user_prompt = messages[1].get("content", "") if len(messages) > 1 else ""
    task_kind = detect_task_kind(sys_prompt)

    REQUESTS.append(
        {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "task_kind": task_kind,
            "model": model,
            "user_prompt_length": len(user_prompt),
            "contains_synthetic_phone": "13800001234" in user_prompt or "138-0000-1234" in user_prompt,
            "contains_synthetic_email": "synth_candidate@example.invalid" in user_prompt,
        }
    )
    if LOG_PATH:
        pathlib.Path(LOG_PATH).write_text(
            json.dumps(REQUESTS, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    else:
        default_log = pathlib.Path(tempfile.gettempdir()) / "thesis_mock_openai_requests.json"
        default_log.write_text(json.dumps(REQUESTS, ensure_ascii=False, indent=2), encoding="utf-8")

    content = build_response_content(task_kind, model, user_prompt)
    return {
        "id": f"chatcmpl-{task_kind}-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT)
