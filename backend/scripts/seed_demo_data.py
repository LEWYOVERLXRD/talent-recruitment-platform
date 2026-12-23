# -*- coding: utf-8 -*-
"""合成演示数据初始化脚本（仅用于本地开发与公开演示环境）。

安全声明：本脚本写入的所有人员、联系方式、企业、机构、岗位、简历正文、
沟通记录与授权说明均为 100% 合成脱敏数据，不包含任何真实个人信息、真实密码
或真实 API Key。统一演示密码 DemoPass2026! 仅用于本地演示，禁止用于生产环境。

幂等说明：所有记录都先通过 username、企业/机构名称、合成邮箱与手机号、
候选人+版本、岗位+承接主体等唯一标识查询，不存在才创建；重复执行不会报错，
也不会产生重复记录。
"""
import hashlib
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

# 允许在 backend 目录外（如容器 /app）以 `python scripts/seed_demo_data.py` 方式执行
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Agency,
    AgencyMember,
    Application,
    ApplicationRecordKind,
    ApplicationSource,
    ApplicationStatus,
    AssignmentEvent,
    Candidate,
    CandidateSource,
    CommResult,
    CommType,
    Communication,
    Company,
    CompanyRole,
    Job,
    JobAssignment,
    JobProfile,
    JobSource,
    JobStatus,
    ParseStatus,
    Recommendation,
    RecommendationFeedback,
    RecommendationStatus,
    Resume,
    ResumeSkill,
    SecurityQuestion,
    ServiceProvider,
    Skill,
    User,
    UserRole,
    UserSecurityAnswer,
)
from app.utils.security import hash_password, normalize_answer  # noqa: E402

DEMO_PASSWORD = "DemoPass2026!"

COMPANY_NAME = "星河智聘科技有限公司"
AGENCY_NAME = "启航猎聘"

# ---------------------------------------------------------------------------
# 合成简历正文（全部为虚构内容，联系方式均为演示预留示例号段 / example.com）
# ---------------------------------------------------------------------------
ZHANGWEI_RESUME_TEXT = """张伟 | 高级 Python 后端开发工程师
手机：13800001001（合成演示）    邮箱：zhangwei.demo@example.com（合成演示）
求职意向：高级 Python 后端架构师 / 北京 / 40-55K

个人概述
8 年互联网后端研发经验，曾任职于云帆数据科技有限公司，主导高并发交易与数据服务平台架构设计，
擅长 Python、FastAPI、MySQL、Redis、Kafka 与 Kubernetes 服务化治理。

核心技能
- 精通 Python，熟悉 FastAPI、SQLAlchemy 与异步编程，具备大型后端服务重构经验。
- 精通 MySQL 索引优化与分库分表演进，熟悉 Redis 缓存设计与 Kafka 消息队列。
- 熟悉 Docker 容器化交付，掌握 Kubernetes 部署、滚动升级与可观测性建设。
- 了解 Go 语言与 gRPC，能够参与跨语言服务接口设计。
- 熟悉高可用架构设计，主导过核心链路限流、熔断与降级方案落地。

工作经历
云帆数据科技有限公司 | 高级后端开发工程师 | 2019.03 - 至今
负责平台核心交易系统架构演进，服务峰值 QPS 超过 8000。
智澜软件有限公司 | 后端开发工程师 | 2016.07 - 2019.02
参与企业级 SaaS 平台接口开发与数据同步任务。

教育背景
北京信息科技大学 | 计算机科学与技术 | 硕士 | 2013.09 - 2016.06"""

ZHAOMING_RESUME_TEXT = """赵明 | AI 应用开发工程师
手机：13800001002（合成演示）    邮箱：zhaoming.demo@example.com（合成演示）
求职意向：AI 应用开发工程师 / 上海 / 35-50K

个人概述
6 年软件研发经验，专注大模型应用落地与知识库检索增强，曾任职于智澜智能科技有限公司，
熟悉 Python、TypeScript、FastAPI、LangChain、向量数据库与 RAG 系统调优。

核心技能
- 熟练掌握 Python 与 TypeScript，能够独立完成前后端一体化应用开发。
- 熟悉 FastAPI 服务开发与 Pydantic 数据建模。
- 熟悉 LangChain 应用编排与 RAG 检索增强流程，具备提示词工程与评测经验。
- 熟悉 PostgreSQL 与向量数据库 Milvus，能够设计混合检索与重排策略。
- 熟悉 Docker 与 Git 协作流程，了解模型微调与 LoRA 部署。
- 了解 React 与 Vue 前端框架，可配合完成管理后台联调。

工作经历
智澜智能科技有限公司 | AI 应用开发工程师 | 2020.06 - 至今
负责企业知识库问答与智能客服应用研发，支撑多业务线检索增强场景。
星桥网络科技有限公司 | 全栈开发工程师 | 2018.07 - 2020.05
参与内部运营系统与数据看板开发。

教育背景
华东理工大学 | 软件工程 | 本科 | 2014.09 - 2018.06"""

LIMING_RESUME_TEXT = """李明 | 全栈开发工程师
手机：13800001003（合成演示）    邮箱：liming.demo@example.com（合成演示）
求职意向：Python 后端 / 前端工程化 / 杭州

个人概述
5 年 Web 全栈研发经验，熟悉 Python、FastAPI、Vue3、TypeScript 与 MySQL，
具备招聘业务系统、管理后台与数据看板开发经验。

核心技能
- 熟悉 Python 与 FastAPI 接口开发。
- 熟悉 Vue3、Element Plus 与 TypeScript 前端工程化。
- 熟悉 MySQL 与 Redis 基础运维。

教育背景
浙江工业大学 | 软件工程 | 本科 | 2015.09 - 2019.06"""

# (技能名, 分类, 核对状态, 证据原文——必须逐字出现在对应简历正文中)
ZHANGWEI_SKILLS = [
    ("Python", "编程语言", "confirmed", "精通 Python，熟悉 FastAPI、SQLAlchemy 与异步编程"),
    ("FastAPI", "后端框架", "confirmed", "熟悉 FastAPI、SQLAlchemy 与异步编程"),
    ("MySQL", "数据库", "confirmed", "精通 MySQL 索引优化与分库分表演进"),
    ("Redis", "缓存", "confirmed", "熟悉 Redis 缓存设计与 Kafka 消息队列"),
    ("Kafka", "消息队列", "unreviewed", "熟悉 Redis 缓存设计与 Kafka 消息队列"),
    ("Kubernetes", "云原生", "unreviewed", "掌握 Kubernetes 部署、滚动升级与可观测性建设"),
    ("Go", "编程语言", "unreviewed", "了解 Go 语言与 gRPC"),
]

ZHAOMING_SKILLS = [
    ("Python", "编程语言", "confirmed", "熟练掌握 Python 与 TypeScript"),
    ("TypeScript", "编程语言", "confirmed", "熟练掌握 Python 与 TypeScript"),
    ("FastAPI", "后端框架", "confirmed", "熟悉 FastAPI 服务开发与 Pydantic 数据建模"),
    ("LangChain", "AI 应用", "confirmed", "熟悉 LangChain 应用编排与 RAG 检索增强流程"),
    ("PostgreSQL", "数据库", "confirmed", "熟悉 PostgreSQL 与向量数据库 Milvus"),
    ("RAG", "AI 应用", "unreviewed", "RAG 检索增强流程"),
    ("Milvus", "向量数据库", "unreviewed", "熟悉 PostgreSQL 与向量数据库 Milvus"),
    ("Docker", "云原生", "unreviewed", "熟悉 Docker 与 Git 协作流程"),
]

CANDIDATE_SPECS = {
    "zhangwei": {
        "name": "张伟",
        "gender": "男",
        "phone": "13800001001",
        "email": "zhangwei.demo@example.com",
        "current_company": "云帆数据科技有限公司",
        "current_position": "高级后端开发工程师",
        "years_of_experience": 8,
        "education": "硕士",
        "expected_salary": "40-55K",
        "expected_location": "北京",
        "resume_text": ZHANGWEI_RESUME_TEXT,
        "resume_file": "demo-resume-zhangwei.txt",
        "resume_original_name": "张伟-合成简历.txt",
        "skills": ZHANGWEI_SKILLS,
    },
    "zhaoming": {
        "name": "赵明",
        "gender": "男",
        "phone": "13800001002",
        "email": "zhaoming.demo@example.com",
        "current_company": "智澜智能科技有限公司",
        "current_position": "AI 应用开发工程师",
        "years_of_experience": 6,
        "education": "本科",
        "expected_salary": "35-50K",
        "expected_location": "上海",
        "resume_text": ZHAOMING_RESUME_TEXT,
        "resume_file": "demo-resume-zhaoming.txt",
        "resume_original_name": "赵明-合成简历.txt",
        "skills": ZHAOMING_SKILLS,
    },
}

JOB_SPECS = [
    {
        "key": "python_architect",
        "title": "高级 Python 后端架构师",
        "department": "平台核心研发部",
        "location": "北京",
        "salary_min": 35,
        "salary_max": 55,
        "hiring_count": 2,
        "priority": "high",
        "contact_person": "王总",
        "contact_info": "wang.demo@example.com（合成演示）",
        "description": (
            "1. 负责招聘平台核心交易与数据服务架构设计，保障高并发场景下的稳定性与可扩展性；\n"
            "2. 主导 Python 后端服务分层、接口规范与异步任务体系演进；\n"
            "3. 负责 MySQL、Redis、Kafka 等中间件的容量规划、性能调优与故障治理；\n"
            "4. 推动容器化交付、灰度发布与全链路可观测性建设；\n"
            "5. 带领后端小组完成技术评审、代码评审与核心难点攻关。"
        ),
        "requirements": (
            "1. 本科及以上学历，计算机相关专业，8 年以上后端研发经验；\n"
            "2. 精通 Python，熟悉 FastAPI、SQLAlchemy 与异步编程，具备大型服务重构经验；\n"
            "3. 精通 MySQL 索引优化与分库分表方案，熟悉 Redis、Kafka 等中间件；\n"
            "4. 熟悉 Docker、Kubernetes 与微服务治理，有高可用架构落地经验；\n"
            "5. 具备良好的跨团队沟通能力与技术方案推动能力。"
        ),
    },
    {
        "key": "ai_engineer",
        "title": "AI 应用开发工程师",
        "department": "智能平台组",
        "location": "上海",
        "salary_min": 30,
        "salary_max": 50,
        "hiring_count": 2,
        "priority": "high",
        "contact_person": "王总",
        "contact_info": "wang.demo@example.com（合成演示）",
        "description": (
            "1. 负责大模型应用平台与智能问答产品的研发与交付；\n"
            "2. 搭建 RAG 检索增强链路，包括文档切分、向量检索、重排与评测；\n"
            "3. 设计并实现提示词管理、模型路由与调用可观测性能力；\n"
            "4. 与产品、算法团队协作，持续优化回答质量与响应时延。"
        ),
        "requirements": (
            "1. 本科及以上学历，3 年以上 Python 应用开发经验；\n"
            "2. 熟悉 FastAPI、Pydantic 与异步编程，具备良好工程化习惯；\n"
            "3. 熟悉 LangChain 或同类编排框架，理解 RAG 检索增强原理；\n"
            "4. 熟悉 PostgreSQL、向量数据库 Milvus 等存储组件；\n"
            "5. 有大模型应用上线经验者优先。"
        ),
    },
    {
        "key": "frontend_expert",
        "title": "前端技术专家",
        "department": "体验工程部",
        "location": "杭州",
        "salary_min": 28,
        "salary_max": 45,
        "hiring_count": 1,
        "priority": "normal",
        "contact_person": "王总",
        "contact_info": "wang.demo@example.com（合成演示）",
        "description": (
            "1. 负责招聘业务中后台与求职者端的前端架构设计与体验优化；\n"
            "2. 主导 Vue3、TypeScript 工程化体系建设与组件库沉淀；\n"
            "3. 负责性能优化、可访问性与跨端适配方案落地；\n"
            "4. 参与前端技术规范制定与团队技术分享。"
        ),
        "requirements": (
            "1. 本科及以上学历，6 年以上前端开发经验；\n"
            "2. 精通 Vue3、TypeScript、Vite 与 Element Plus；\n"
            "3. 具备大型中后台系统架构与性能优化经验；\n"
            "4. 熟悉前端工程化、自动化测试与持续交付流程；\n"
            "5. 具备良好的产品意识与跨团队协作能力。"
        ),
    },
]


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------
def normalize_skill_name(name: str) -> str:
    """与 app.services.skill_service.normalize 保持一致的技能归一化规则。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name)).casefold()


def role_security_answers():
    """合成密保答案（仅用于演示账号完整性，同样不包含任何真实信息）。"""
    return [
        (SecurityQuestion.primary_school.value, "demo-primary-school"),
        (SecurityQuestion.mother_name.value, "demo-mother-name"),
        (SecurityQuestion.birth_city.value, "demo-birth-city"),
    ]


def ensure_security_answers(db, user):
    for question_code, answer in role_security_answers():
        exists = db.query(UserSecurityAnswer.id).filter_by(
            user_id=user.id, question_code=question_code
        ).first()
        if exists:
            continue
        db.add(
            UserSecurityAnswer(
                user_id=user.id,
                question_code=question_code,
                answer_hash=hash_password(normalize_answer(answer)),
            )
        )
    db.flush()


def get_or_create_user(
    db,
    *,
    username,
    real_name,
    role,
    email,
    phone,
    company_id=None,
    company_role=None,
):
    user = db.query(User).filter(User.username == username).first()
    if user is not None:
        return user
    user = User(
        username=username,
        password_hash=hash_password(DEMO_PASSWORD),
        real_name=real_name,
        email=email,
        phone=phone,
        role=role,
        company_id=company_id,
        company_role=company_role,
        enabled=True,
    )
    db.add(user)
    db.flush()
    ensure_security_answers(db, user)
    return user


def get_or_create_company(db, name):
    company = db.query(Company).filter(Company.name == name).first()
    if company is None:
        company = Company(name=name)
        db.add(company)
        db.flush()
    return company


def get_or_create_agency(db, name, creator_id):
    agency = db.query(Agency).filter(Agency.name == name).order_by(Agency.id).first()
    if agency is None:
        agency = Agency(name=name, status="active", created_by=creator_id)
        db.add(agency)
        db.flush()
    return agency


def get_or_create_agency_provider(db, agency):
    provider = db.query(ServiceProvider).filter(
        ServiceProvider.kind == "agency", ServiceProvider.agency_id == agency.id
    ).first()
    if provider is None:
        provider = ServiceProvider(kind="agency", agency_id=agency.id)
        db.add(provider)
        db.flush()
    return provider


def ensure_active_agency_member(db, *, agency, hunter, inviter_id, now):
    member = db.query(AgencyMember).filter(
        AgencyMember.agency_id == agency.id,
        AgencyMember.user_id == hunter.id,
        AgencyMember.status == "active",
    ).first()
    if member is not None:
        return member
    member = AgencyMember(
        agency_id=agency.id,
        user_id=hunter.id,
        role="manager",
        status="active",
        invited_by=inviter_id,
        joined_at=now,
    )
    db.add(member)
    db.flush()
    return member


def job_snapshot(job):
    return {
        "version": job.version,
        "title": job.title,
        "department": job.department,
        "description": job.description,
        "requirements": job.requirements,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "location": job.location,
        "hiring_count": job.hiring_count,
    }


def get_or_create_job(db, *, spec, company, recruiter, now):
    job = db.query(Job).filter(
        Job.client_company_id == company.id, Job.title == spec["title"]
    ).order_by(Job.id).first()
    if job is not None:
        return job
    raw_content = "\n".join(
        filter(None, [spec["title"], spec["department"], spec["description"], spec["requirements"]])
    )
    profile = JobProfile(
        raw_content=raw_content,
        source_type="client_provided",
        version=1,
        submitted_by=recruiter.id,
        submitted_at=now,
    )
    db.add(profile)
    db.flush()
    job = Job(
        title=spec["title"],
        department=spec["department"],
        description=spec["description"],
        requirements=spec["requirements"],
        salary_min=spec["salary_min"],
        salary_max=spec["salary_max"],
        location=spec["location"],
        status=JobStatus.open,
        source=JobSource.client_published,
        client_company_id=company.id,
        contact_person=spec["contact_person"],
        contact_info=spec["contact_info"],
        hiring_count=spec["hiring_count"],
        priority=spec["priority"],
        created_by=recruiter.id,
        job_profile_id=profile.id,
        version=1,
        confirmed_by=recruiter.id,
        confirmed_at=now,
        ever_confirmed_at=now,
    )
    db.add(job)
    db.flush()
    return job


def ensure_active_assignment(db, *, job, provider, recruiter, hunter, now):
    assignment = db.query(JobAssignment).filter_by(
        job_id=job.id, provider_id=provider.id
    ).first()
    if assignment is None:
        assignment = JobAssignment(
            job_id=job.id,
            provider_id=provider.id,
            status="active",
            job_version=job.version,
            round_no=1,
            job_snapshot=job_snapshot(job),
            owner_user_id=hunter.id,
            invited_by=recruiter.id,
            invited_at=now,
            accepted_by=hunter.id,
            accepted_at=now,
        )
        db.add(assignment)
        db.flush()
    if not db.query(AssignmentEvent.id).filter_by(
        assignment_id=assignment.id, event_type="invited"
    ).first():
        db.add(AssignmentEvent(
            assignment_id=assignment.id,
            actor_id=recruiter.id,
            event_type="invited",
            from_status=None,
            to_status="invited",
            job_version=assignment.job_version,
            payload={"round": assignment.round_no},
        ))
    if not db.query(AssignmentEvent.id).filter_by(
        assignment_id=assignment.id, event_type="accepted"
    ).first():
        db.add(AssignmentEvent(
            assignment_id=assignment.id,
            actor_id=hunter.id,
            event_type="accepted",
            from_status="invited",
            to_status="active",
            job_version=assignment.job_version,
            payload={"round": assignment.round_no, "owner_user_id": hunter.id},
        ))
    db.flush()
    return assignment


def get_or_create_candidate(db, *, spec, provider, hunter):
    candidate = db.query(Candidate).filter(
        Candidate.provider_id == provider.id,
        Candidate.email == spec["email"],
        Candidate.phone == spec["phone"],
    ).first()
    if candidate is not None:
        return candidate
    candidate = Candidate(
        name=spec["name"],
        gender=spec["gender"],
        phone=spec["phone"],
        email=spec["email"],
        current_company=spec["current_company"],
        current_position=spec["current_position"],
        years_of_experience=spec["years_of_experience"],
        education=spec["education"],
        expected_salary=spec["expected_salary"],
        expected_location=spec["expected_location"],
        source=CandidateSource.manual,
        created_by=hunter.id,
        provider_id=provider.id,
        owner_user_id=hunter.id,
    )
    db.add(candidate)
    db.flush()
    return candidate


def ensure_resume(db, *, candidate, text, stored_name, original_name, uploader_id, now):
    """确保候选人版本 1 的合成 txt 简历与磁盘文件存在且内容一致。"""
    root = Path(settings.RESUME_STORAGE_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    content = normalized_text.encode("utf-8")
    digest = hashlib.sha256(content).hexdigest()

    resume = db.query(Resume).filter_by(candidate_id=candidate.id, version=1).first()
    if resume is None:
        destination = root / stored_name
        destination.write_bytes(content)
        resume = Resume(
            candidate_id=candidate.id,
            file_path=stored_name,
            original_name=original_name,
            file_type="txt",
            parsed_text=normalized_text,
            parse_status=ParseStatus.success,
            is_primary=True,
            version=1,
            uploaded_by=uploader_id,
            file_size=len(content),
            file_sha256=digest,
            parsed_at=now,
            extraction_status="success",
            extracted_at=now,
            skill_revision=0,
        )
        db.add(resume)
        db.flush()
        return resume

    # 已有记录保持不变；若磁盘文件丢失且摘要匹配当前合成内容，则补写文件便于下载。
    destination = root / resume.file_path
    if not destination.is_file() and resume.file_sha256 == digest:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    return resume


def get_or_create_skill(db, name, category):
    key = normalize_skill_name(name)
    skill = db.query(Skill).filter(Skill.normalized_name == key).first()
    if skill is not None:
        return skill
    skill = Skill(name=name.strip(), normalized_name=key, category=category)
    db.add(skill)
    db.flush()
    return skill


def ensure_resume_skills(db, *, resume, skill_specs, hunter, now):
    parsed_text = resume.parsed_text or ""
    added = 0
    for name, category, review_status, evidence in skill_specs:
        if evidence.replace("\r\n", "\n") not in parsed_text.replace("\r\n", "\n"):
            raise RuntimeError(f"合成技能证据未在简历正文中找到：{name} -> {evidence}")
        skill = get_or_create_skill(db, name, category)
        link = db.query(ResumeSkill).filter_by(
            resume_id=resume.id, skill_id=skill.id
        ).first()
        if link is None:
            link = ResumeSkill(
                resume_id=resume.id,
                skill_id=skill.id,
                evidence=evidence,
                model_used="demo_seed_synthetic",
                extracted_at=now,
                review_status=review_status,
                reviewed_by=hunter.id if review_status == "confirmed" else None,
                reviewed_at=now if review_status == "confirmed" else None,
            )
            db.add(link)
            db.flush()
            added += 1
    total = db.query(ResumeSkill.id).filter_by(resume_id=resume.id).count()
    if resume.skill_revision < total:
        resume.skill_revision = total
    db.flush()
    return added


def skill_links_for_resume(db, resume_id):
    rows = db.query(ResumeSkill, Skill).join(
        Skill, Skill.id == ResumeSkill.skill_id
    ).filter(ResumeSkill.resume_id == resume_id).order_by(ResumeSkill.id).all()
    return [
        {
            "id": link.id,
            "skill_id": skill.id,
            "name": skill.name,
            "category": skill.category,
            "evidence": link.evidence,
            "review_status": link.review_status,
        }
        for link, skill in rows
    ]


def ensure_jobseeker_profile(db, *, seeker, spec, now):
    candidate = db.query(Candidate).filter(Candidate.candidate_user_id == seeker.id).first()
    if candidate is not None:
        return candidate
    candidate = Candidate(
        name=seeker.real_name or seeker.username,
        gender=spec["gender"],
        phone=seeker.phone,
        email=seeker.email,
        current_company=spec["current_company"],
        current_position=spec["current_position"],
        years_of_experience=spec["years_of_experience"],
        education=spec["education"],
        expected_salary=spec["expected_salary"],
        expected_location=spec["expected_location"],
        source=CandidateSource.self_apply,
        created_by=None,
        provider_id=None,
        owner_user_id=None,
        candidate_user_id=seeker.id,
    )
    db.add(candidate)
    db.flush()
    return candidate


def ensure_seeker_application(
    db, *, job, assignment, hunter, seeker, profile_candidate, profile_resume, submitted_at
):
    application = db.query(Application).filter(
        Application.job_id == job.id,
        Application.candidate_id == profile_candidate.id,
        Application.publisher_user_id == hunter.id,
    ).first()
    if application is not None:
        return application

    working_candidate = Candidate(
        name=profile_candidate.name,
        gender=profile_candidate.gender,
        phone=profile_candidate.phone,
        email=profile_candidate.email,
        current_company=profile_candidate.current_company,
        current_position=profile_candidate.current_position,
        years_of_experience=profile_candidate.years_of_experience,
        education=profile_candidate.education,
        expected_salary=profile_candidate.expected_salary,
        expected_location=profile_candidate.expected_location,
        source=CandidateSource.self_apply,
        created_by=hunter.id,
        provider_id=assignment.provider_id,
        owner_user_id=hunter.id,
    )
    db.add(working_candidate)
    db.flush()
    working_resume = Resume(
        candidate_id=working_candidate.id,
        file_path=profile_resume.file_path,
        original_name=profile_resume.original_name,
        file_type=profile_resume.file_type,
        parsed_text=profile_resume.parsed_text,
        parse_status=profile_resume.parse_status,
        is_primary=True,
        version=1,
        uploaded_by=hunter.id,
        file_size=profile_resume.file_size,
        file_sha256=profile_resume.file_sha256,
        parse_error=profile_resume.parse_error,
        parsed_at=profile_resume.parsed_at,
        extraction_status="pending",
        skill_revision=0,
    )
    db.add(working_resume)
    db.flush()
    application = Application(
        job_id=job.id,
        candidate_id=profile_candidate.id,
        resume_id=profile_resume.id,
        applicant_user_id=seeker.id,
        publisher_user_id=hunter.id,
        assignment_id=assignment.id,
        working_candidate_id=working_candidate.id,
        working_resume_id=working_resume.id,
        source=ApplicationSource.self_apply,
        status=ApplicationStatus.submitted,
        record_kind=ApplicationRecordKind.primary,
        submitted_at=submitted_at,
        status_updated_at=submitted_at,
    )
    db.add(application)
    db.flush()
    application.canonical_application_id = application.id
    db.flush()
    return application


def ensure_communication(
    db, *, candidate, job, hunter, content, comm_type, result, communicated_at
):
    query = db.query(Communication).filter(
        Communication.candidate_id == candidate.id,
        Communication.created_by == hunter.id,
        Communication.content == content,
    )
    if job is None:
        query = query.filter(Communication.job_id.is_(None))
    else:
        query = query.filter(Communication.job_id == job.id)
    row = query.first()
    if row is not None:
        return row
    row = Communication(
        candidate_id=candidate.id,
        job_id=job.id if job is not None else None,
        comm_type=comm_type,
        content=content,
        result=result,
        communicated_at=communicated_at,
        created_by=hunter.id,
    )
    db.add(row)
    db.flush()
    return row


def build_delivery_snapshot(
    db, *, job, company, provider, agency, assignment, candidate, resume, recommendation_note, submitted_at
):
    """与 delivery_service.submit_recommendation 的固定交付快照结构保持一致。"""
    return {
        "schema_version": 1,
        "job": {
            "id": job.id,
            "version": job.version,
            "title": job.title,
            "department": job.department,
            "description": job.description,
            "requirements": job.requirements,
            "salary_min": job.salary_min,
            "salary_max": job.salary_max,
            "location": job.location,
            "company_id": company.id,
            "company_name": company.name,
        },
        "provider": {"id": provider.id, "kind": provider.kind, "name": agency.name},
        "assignment": {"id": assignment.id, "round": assignment.round_no},
        "recommendation": {"note": recommendation_note.strip(), "submitted_at": submitted_at.isoformat()},
        "candidate": {
            "id": candidate.id,
            "name": candidate.name,
            "phone": candidate.phone,
            "email": candidate.email,
            "current_company": candidate.current_company,
            "current_position": candidate.current_position,
            "years_of_experience": candidate.years_of_experience,
            "education": candidate.education,
            "expected_salary": candidate.expected_salary,
            "expected_location": candidate.expected_location,
        },
        "resume": {
            "id": resume.id,
            "version": resume.version,
            "file_name": resume.original_name,
            "file_type": resume.file_type,
            "file_size": resume.file_size,
            "sha256": resume.file_sha256,
            "parsed_text": resume.parsed_text,
        },
        "skills": skill_links_for_resume(db, resume.id),
        "sharing_basis_recorded": True,
    }


def ensure_recommendation(
    db,
    *,
    candidate,
    job,
    assignment,
    resume,
    hunter,
    recruiter,
    company,
    provider,
    agency,
    communication,
    status,
    version,
    recommendation_note,
    share_basis=None,
    share_confirmed_at=None,
    recommended_at=None,
    feedbacks=(),
):
    """确保一条推荐记录及其反馈流水存在；已存在时直接复用（幂等）。"""
    row = db.query(Recommendation).filter_by(
        assignment_id=assignment.id, candidate_id=candidate.id
    ).first()
    if row is not None:
        return row

    is_delivered = status != RecommendationStatus.pending_recommend
    snapshot = None
    if is_delivered:
        snapshot = build_delivery_snapshot(
            db,
            job=job,
            company=company,
            provider=provider,
            agency=agency,
            assignment=assignment,
            candidate=candidate,
            resume=resume,
            recommendation_note=recommendation_note,
            submitted_at=recommended_at,
        )

    row = Recommendation(
        job_id=job.id,
        candidate_id=candidate.id,
        assignment_id=assignment.id,
        assignment_round=assignment.round_no,
        created_by=hunter.id,
        preparation_communication_id=communication.id,
        resume_id=resume.id,
        job_version=job.version,
        version=version,
        recommendation_note=recommendation_note,
        status=status,
    )
    if is_delivered:
        row.delivery_snapshot = snapshot
        row.share_basis = share_basis
        row.share_confirmed_at = share_confirmed_at
        row.share_recorded_by = hunter.id
        row.recommended_by = hunter.id
        row.recommended_at = recommended_at
        if feedbacks:
            feedback_type, conclusion, content, _from_status, _to_status, _feedback_version = feedbacks[-1]
            row.client_feedback = content
            if feedback_type == "interview":
                row.interview_feedback = content
            if conclusion == "rejected":
                row.reject_reason = content
    db.add(row)
    db.flush()

    for feedback_type, conclusion, content, from_status, to_status, feedback_version in feedbacks:
        db.add(RecommendationFeedback(
            recommendation_id=row.id,
            actor_id=recruiter.id,
            feedback_type=feedback_type,
            conclusion=conclusion,
            content=content,
            from_status=from_status,
            to_status=to_status,
            recommendation_version=feedback_version,
        ))
    db.flush()
    return row


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def seed():
    now = datetime.now()
    db = SessionLocal()
    created = {
        "users": 0,
        "company": 0,
        "agency": 0,
        "jobs": 0,
        "candidates": 0,
        "resumes": 0,
        "skills": 0,
        "assignments": 0,
        "communications": 0,
        "recommendations": 0,
        "applications": 0,
    }
    try:
        # 1. 企业与招聘方主管
        company = get_or_create_company(db, COMPANY_NAME)
        if company.created_at is None:
            created["company"] += 1
        recruiter = get_or_create_user(
            db,
            username="demo_recruiter",
            real_name="王总",
            role=UserRole.recruiter,
            email="wang.demo@example.com",
            phone="13800001004",
            company_id=company.id,
            company_role=CompanyRole.manager,
        )
        if recruiter.company_id is None:
            recruiter.company_id = company.id
            recruiter.company_role = CompanyRole.manager

        # 2. 猎头、机构与机构承接主体
        hunter = get_or_create_user(
            db,
            username="demo_hunter",
            real_name="陈明",
            role=UserRole.headhunter,
            email="chenming.demo@example.com",
            phone="13800001005",
        )
        admin = db.query(User).filter(User.role == UserRole.admin).order_by(User.id).first()
        agency_creator = admin or hunter
        agency = get_or_create_agency(db, AGENCY_NAME, agency_creator.id)
        provider = get_or_create_agency_provider(db, agency)
        ensure_active_agency_member(
            db, agency=agency, hunter=hunter, inviter_id=agency_creator.id, now=now
        )

        # 3. 求职者账号、自助档案、简历与投递
        seeker = get_or_create_user(
            db,
            username="demo_seeker",
            real_name="李明",
            role=UserRole.jobseeker,
            email="liming.demo@example.com",
            phone="13800001003",
        )
        seeker_spec = {
            "gender": "男",
            "current_company": "杭城云科技有限公司",
            "current_position": "全栈开发工程师",
            "years_of_experience": 5,
            "education": "本科",
            "expected_salary": "25-35K",
            "expected_location": "杭州",
        }
        seeker_candidate = ensure_jobseeker_profile(db, seeker=seeker, spec=seeker_spec, now=now)
        seeker_resume = ensure_resume(
            db,
            candidate=seeker_candidate,
            text=LIMING_RESUME_TEXT,
            stored_name="demo-resume-liming.txt",
            original_name="李明-合成简历.txt",
            uploader_id=seeker.id,
            now=now,
        )

        # 4. 三个在招岗位（已确认开放）及企业->机构有效合作指派
        jobs = {}
        assignments = {}
        for spec in JOB_SPECS:
            existing_job = db.query(Job.id).filter(
                Job.client_company_id == company.id, Job.title == spec["title"]
            ).first()
            job = get_or_create_job(db, spec=spec, company=company, recruiter=recruiter, now=now)
            if existing_job is None:
                created["jobs"] += 1
            jobs[spec["key"]] = job
            existing_assignment = db.query(JobAssignment.id).filter_by(
                job_id=job.id, provider_id=provider.id
            ).first()
            assignment = ensure_active_assignment(
                db, job=job, provider=provider, recruiter=recruiter, hunter=hunter, now=now
            )
            if existing_assignment is None:
                created["assignments"] += 1
            assignments[spec["key"]] = assignment

        # 5. 两位合成脱敏候选人（归属机构与 demo_hunter），含简历与技能核对记录
        candidates = {}
        resumes = {}
        for key, spec in CANDIDATE_SPECS.items():
            existing_candidate = db.query(Candidate.id).filter(
                Candidate.provider_id == provider.id,
                Candidate.email == spec["email"],
                Candidate.phone == spec["phone"],
            ).first()
            candidate = get_or_create_candidate(
                db, spec=spec, provider=provider, hunter=hunter
            )
            if existing_candidate is None:
                created["candidates"] += 1
            existing_resume = db.query(Resume.id).filter_by(
                candidate_id=candidate.id, version=1
            ).first()
            resume = ensure_resume(
                db,
                candidate=candidate,
                text=spec["resume_text"],
                stored_name=spec["resume_file"],
                original_name=spec["resume_original_name"],
                uploader_id=hunter.id,
                now=now,
            )
            if existing_resume is None:
                created["resumes"] += 1
            created["skills"] += ensure_resume_skills(
                db, resume=resume, skill_specs=spec["skills"], hunter=hunter, now=now
            )
            candidates[key] = candidate
            resumes[key] = resume

        # 6. 求职者投递（用于招聘看板“新投递”列与求职广场闭环）
        for job_key, days_ago in (("python_architect", 1), ("frontend_expert", 2)):
            job = jobs[job_key]
            assignment = assignments[job_key]
            existing_application = db.query(Application.id).filter(
                Application.job_id == job.id,
                Application.candidate_id == seeker_candidate.id,
                Application.publisher_user_id == hunter.id,
            ).first()
            ensure_seeker_application(
                db,
                job=job,
                assignment=assignment,
                hunter=hunter,
                seeker=seeker,
                profile_candidate=seeker_candidate,
                profile_resume=seeker_resume,
                submitted_at=now - timedelta(days=days_ago),
            )
            if existing_application is None:
                created["applications"] += 1

        # 7. 沟通记录
        existing_comm_count = db.query(Communication.id).count()
        zhangwei = candidates["zhangwei"]
        zhaoming = candidates["zhaoming"]

        comm_zhang_job1 = ensure_communication(
            db,
            candidate=zhangwei,
            job=jobs["python_architect"],
            hunter=hunter,
            content="已与候选人电话沟通岗位职责与团队情况，候选人对平台核心研发岗位意向明确，同意进入推荐流程。",
            comm_type=CommType.call,
            result=CommResult.considering,
            communicated_at=now - timedelta(days=5),
        )
        comm_zhao_job1 = ensure_communication(
            db,
            candidate=zhaoming,
            job=jobs["python_architect"],
            hunter=hunter,
            content="已沟通高级 Python 后端架构师岗位，候选人正在比较机会，简历与沟通依据已整理，待确认后提交推荐。",
            comm_type=CommType.wechat,
            result=CommResult.considering,
            communicated_at=now - timedelta(days=3),
        )
        comm_zhang_job2 = ensure_communication(
            db,
            candidate=zhangwei,
            job=jobs["ai_engineer"],
            hunter=hunter,
            content="已与候选人确认 AI 应用开发工程师岗位方向，候选人愿意尝试大模型应用与工程化结合的机会。",
            comm_type=CommType.wechat,
            result=CommResult.considering,
            communicated_at=now - timedelta(days=10),
        )
        comm_zhao_job3 = ensure_communication(
            db,
            candidate=zhaoming,
            job=jobs["frontend_expert"],
            hunter=hunter,
            content="已沟通前端技术专家岗位，候选人有 Vue 与 TypeScript 项目经验，同意参与该岗位推荐流程。",
            comm_type=CommType.call,
            result=CommResult.considering,
            communicated_at=now - timedelta(days=12),
        )
        comm_zhang_job3 = ensure_communication(
            db,
            candidate=zhangwei,
            job=jobs["frontend_expert"],
            hunter=hunter,
            content="候选人了解前端技术专家岗位后表示当前方向偏后端，仍同意先提交简历供企业评估。",
            comm_type=CommType.wechat,
            result=CommResult.considering,
            communicated_at=now - timedelta(days=9),
        )
        created["communications"] = db.query(Communication.id).count() - existing_comm_count

        # 8. 推荐记录：
        #    - 张伟 -> 高级 Python 后端架构师：已交付推荐（已推荐）
        #    - 赵明 -> 高级 Python 后端架构师：草稿推荐（待发送）
        #    - 其余交付记录补齐 4 列招聘看板（面试中 / 已通过 / 不合适）的演示数据
        existing_rec_count = db.query(Recommendation.id).count()
        share_basis_zhang = "候选人已通过电话口头授权，同意将合成演示简历与技能核对结果用于本次岗位推荐。"
        share_basis_common = "候选人已通过微信确认授权，同意将合成演示简历与技能核对结果用于本次岗位推荐。"

        ensure_recommendation(
            db,
            candidate=zhangwei,
            job=jobs["python_architect"],
            assignment=assignments["python_architect"],
            resume=resumes["zhangwei"],
            hunter=hunter,
            recruiter=recruiter,
            company=company,
            provider=provider,
            agency=agency,
            communication=comm_zhang_job1,
            status=RecommendationStatus.recommended,
            version=2,
            recommendation_note="8 年后端研发经验，精通 Python、FastAPI、MySQL 与高可用架构，与平台核心研发部岗位要求高度匹配。",
            share_basis=share_basis_zhang,
            share_confirmed_at=now - timedelta(days=4),
            recommended_at=now - timedelta(days=4),
            feedbacks=(),
        )
        ensure_recommendation(
            db,
            candidate=zhaoming,
            job=jobs["python_architect"],
            assignment=assignments["python_architect"],
            resume=resumes["zhaoming"],
            hunter=hunter,
            recruiter=recruiter,
            company=company,
            provider=provider,
            agency=agency,
            communication=comm_zhao_job1,
            status=RecommendationStatus.pending_recommend,
            version=2,
            recommendation_note="Python 与 FastAPI 工程能力扎实，具备 AI 应用与检索增强经验，待候选人确认后提交交付。",
        )
        ensure_recommendation(
            db,
            candidate=zhangwei,
            job=jobs["ai_engineer"],
            assignment=assignments["ai_engineer"],
            resume=resumes["zhangwei"],
            hunter=hunter,
            recruiter=recruiter,
            company=company,
            provider=provider,
            agency=agency,
            communication=comm_zhang_job2,
            status=RecommendationStatus.interviewing,
            version=4,
            recommendation_note="后端架构与高并发经验突出，具备服务化与工程化治理能力，可快速承担 AI 应用后端平台建设。",
            share_basis=share_basis_common,
            share_confirmed_at=now - timedelta(days=9),
            recommended_at=now - timedelta(days=9),
            feedbacks=(
                ("recommendation", "accepted", "简历与岗位要求匹配，同意进入面试流程。", "recommended", "accepted", 3),
                ("interview", "interviewing", "已安排技术面试，面试官初步反馈良好。", "accepted", "interviewing", 4),
            ),
        )
        ensure_recommendation(
            db,
            candidate=zhaoming,
            job=jobs["frontend_expert"],
            assignment=assignments["frontend_expert"],
            resume=resumes["zhaoming"],
            hunter=hunter,
            recruiter=recruiter,
            company=company,
            provider=provider,
            agency=agency,
            communication=comm_zhao_job3,
            status=RecommendationStatus.passed,
            version=5,
            recommendation_note="具备 Vue 与 TypeScript 全栈协作经验，沟通表达清晰，符合体验工程部前端技术专家要求。",
            share_basis=share_basis_common,
            share_confirmed_at=now - timedelta(days=11),
            recommended_at=now - timedelta(days=11),
            feedbacks=(
                ("recommendation", "accepted", "候选人与前端技术专家岗位匹配，同意进入面试流程。", "recommended", "accepted", 3),
                ("interview", "interviewing", "已安排前端架构面试，进入面试评估阶段。", "accepted", "interviewing", 4),
                ("interview", "passed", "面试通过，技术深度与协作意识获得面试官一致认可。", "interviewing", "passed", 5),
            ),
        )
        ensure_recommendation(
            db,
            candidate=zhangwei,
            job=jobs["frontend_expert"],
            assignment=assignments["frontend_expert"],
            resume=resumes["zhangwei"],
            hunter=hunter,
            recruiter=recruiter,
            company=company,
            provider=provider,
            agency=agency,
            communication=comm_zhang_job3,
            status=RecommendationStatus.rejected,
            version=3,
            recommendation_note="候选人后端经验丰富，前端技术栈实践相对有限，提交供企业综合评估。",
            share_basis=share_basis_common,
            share_confirmed_at=now - timedelta(days=8),
            recommended_at=now - timedelta(days=8),
            feedbacks=(
                (
                    "recommendation",
                    "rejected",
                    "岗位方向与候选人当前经历匹配度不足，前端技术专家岗位暂不推进，感谢推荐。",
                    "recommended",
                    "rejected",
                    3,
                ),
            ),
        )
        created["recommendations"] = db.query(Recommendation.id).count() - existing_rec_count

        db.commit()
        print(
            "[seed_demo_data] 合成演示数据就绪："
            f"企业={company.name}，机构={agency.name}，岗位={len(jobs)} 个，"
            f"候选人={len(candidates)} 位，推荐={db.query(Recommendation.id).count()} 条，"
            f"投递={db.query(Application.id).count()} 条。"
        )
        print(
            "[seed_demo_data] 演示账号（统一密码 DemoPass2026!）："
            "demo_recruiter（企业主管 王总）、demo_hunter（猎头顾问 陈明）、demo_seeker（求职者 李明）。"
        )
        print(f"[seed_demo_data] 本次新增计数：{created}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
