"""生成演示数据。

用法（在 backend 目录下）：
    .\\.venv\\Scripts\\python.exe -m scripts.seed_demo

会创建：
  - 演示账号 demo@zhixu.ai / demo123456
  - 两份示例资料（高等数学、线性代数），并完成切分 / 向量化入库
  - 一个 4 周学习目标 + 每日任务（含已完成的历史任务，便于展示看板）
  - 若干知识点、题目、作答记录与错题（便于展示测验与复习队列）

脚本可重复执行：已存在的数据会被跳过或复用，不会重复插入。
"""

from __future__ import annotations

import asyncio
import shutil
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.init_db import init_models  # noqa: E402
from app.db.session import AsyncSessionLocal, dispose_engine  # noqa: E402
from app.models.conversation import Conversation, Message  # noqa: E402
from app.models.knowledge import KnowledgeDocument  # noqa: E402
from app.models.study import (  # noqa: E402
    KnowledgePoint,
    Mistake,
    QuizAttempt,
    QuizItem,
    StudyGoal,
    StudyPlan,
    StudyTask,
)
from app.models.user import User, UserProfile  # noqa: E402
from app.services.rag import process_document  # noqa: E402
from app.services.vector_store import vector_store  # noqa: E402

DEMO_EMAIL = "demo@zhixu.ai"
DEMO_PASSWORD = "demo123456"
DEMO_NICKNAME = "林同学"

SEED_DIR = BACKEND_DIR / "seed"

QUIZ_BANK = [
    {
        "topic": "高等数学 · 导数与微分",
        "point": "链式法则",
        "question": "设 y = sin(2x)，则 y' 等于：",
        "options": ["A. cos(2x)", "B. 2cos(2x)", "C. -2cos(2x)", "D. 2sin(2x)"],
        "answer": "B",
        "explanation": "由复合函数求导法则，外层 sin 求导得 cos(2x)，再乘内层 2x 的导数 2，故 y' = 2cos(2x)。"
        "选 A 是漏乘内层导数，选 C 多了一个负号，选 D 是外层没有换成 cos。",
        "difficulty": "easy",
    },
    {
        "topic": "高等数学 · 导数与微分",
        "point": "可导与连续",
        "question": "关于函数在某点可导与连续的关系，正确的是：",
        "options": [
            "A. 可导必连续，连续不一定可导",
            "B. 连续必可导，可导不一定连续",
            "C. 可导与连续互为充要条件",
            "D. 两者没有关系",
        ],
        "answer": "A",
        "explanation": "可导是比连续更强的条件。y=|x| 在 x=0 处连续但左右导数不相等，因此不可导，"
        "这是说明「连续不一定可导」的标准反例。",
        "difficulty": "easy",
    },
    {
        "topic": "高等数学 · 导数与微分",
        "point": "洛必达法则",
        "question": "使用洛必达法则求极限前，必须先确认：",
        "options": [
            "A. 函数是连续的",
            "B. 极限属于 0/0 或 ∞/∞ 型",
            "C. 分子分母都是多项式",
            "D. 函数单调递增",
        ],
        "answer": "B",
        "explanation": "洛必达法则只适用于 0/0 与 ∞/∞ 两种未定式。若极限不是这两型而直接求导，结论会完全错误；"
        "另外若求导后的极限不存在，也不能反推原极限不存在。",
        "difficulty": "medium",
    },
    {
        "topic": "线性代数 · 矩阵与特征值",
        "point": "矩阵乘法",
        "question": "设 A、B 均为 n 阶方阵，下列结论一定成立的是：",
        "options": ["A. AB = BA", "B. (AB)C = A(BC)", "C. AB = 0 则 A = 0 或 B = 0", "D. (AB)² = A²B²"],
        "answer": "B",
        "explanation": "矩阵乘法满足结合律但不满足交换律，所以 A 错；AB=0 不能推出 A 或 B 为零矩阵，C 错；"
        "由于无法交换次序，(AB)² = ABAB ≠ A²B²，D 错。",
        "difficulty": "medium",
    },
    {
        "topic": "线性代数 · 矩阵与特征值",
        "point": "行列式性质",
        "question": "若 A 为 3 阶方阵且 |A| = 2，则 |2A| 等于：",
        "options": ["A. 4", "B. 8", "C. 16", "D. 2"],
        "answer": "C",
        "explanation": "n 阶方阵中 |kA| = kⁿ|A|。这里 n=3、k=2，故 |2A| = 2³ × 2 = 16。"
        "选 B 是误把 2³ 当结果，选 A 是只乘了一次 k。",
        "difficulty": "medium",
    },
    {
        "topic": "线性代数 · 矩阵与特征值",
        "point": "相似对角化",
        "question": "n 阶方阵 A 可对角化的充要条件是：",
        "options": [
            "A. A 有 n 个互不相同的特征值",
            "B. A 有 n 个线性无关的特征向量",
            "C. A 是对称矩阵",
            "D. A 的行列式不为零",
        ],
        "answer": "B",
        "explanation": "可对角化的本质是能找到 n 个线性无关的特征向量构成可逆矩阵 P。"
        "「有 n 个互不相同的特征值」只是充分条件而非必要条件；对称矩阵一定能对角化，但同样不是必要条件。",
        "difficulty": "hard",
    },
    {
        "topic": "线性代数 · 矩阵与特征值",
        "point": "正定二次型",
        "question": "判断实对称矩阵 A 正定，下列方法正确的是：",
        "options": [
            "A. 所有主子式非负",
            "B. 各阶顺序主子式全部大于零",
            "C. 矩阵的秩等于阶数",
            "D. 所有元素都大于零",
        ],
        "answer": "B",
        "explanation": "正定的常用判别法是各阶顺序主子式全部大于零。"
        "选项 A 对应的是半正定的判别（且要求全部主子式非负），秩满只说明可逆（即非奇异），"
        "而元素全为正与正定性没有必然联系。",
        "difficulty": "hard",
    },
]

PLAN_WEEKS = [
    {
        "week": 1,
        "title": "函数与极限打底",
        "focus": "把极限的定义与常用等价无穷小彻底弄清楚，为求导做准备",
        "tasks": [
            ("复习函数性质与基本初等函数图像", "对照笔记整理 6 类基本初等函数的定义域、值域与图像", 30),
            ("重做极限的四则运算与夹逼定理例题", "完成教材 1.4 节例题 1-6，写出每一步依据", 35),
            ("背熟常用等价无穷小", "整理 sinx、tanx、1-cosx、ln(1+x) 等 8 个等价式并默写", 25),
            ("极限综合练习", "完成 1.5 节课后题 1-10，错题标红", 40),
            ("整理错题", "把本周错题按「概念不清 / 计算失误」分类", 20),
            ("函数与极限小测", "限时 40 分钟完成一套单元小测", 40),
            ("周复盘", "回看笔记，补充知识框架图", 25),
        ],
    },
    {
        "week": 2,
        "title": "导数与微分",
        "focus": "掌握定义法求导与各类求导法则，重点练复合函数",
        "tasks": [
            ("复习导数定义", "用定义推导 x²、sinx、lnx 的导数", 30),
            ("四则运算求导练习", "完成 3.2 节例题与课后题 1-12", 35),
            ("链式法则专项", "连续做 15 道复合函数求导题，重点检查是否漏乘内层导数", 40),
            ("隐函数与参数方程求导", "完成 3.3 节例题 1-6", 35),
            ("高阶导数与莱布尼茨公式", "推导 (x²e^x) 的三阶导数", 30),
            ("导数综合小测", "限时完成 20 道求导题，目标正确率 80%", 40),
            ("周复盘", "整理求导公式表并默写一遍", 20),
        ],
    },
    {
        "week": 3,
        "title": "微分中值定理",
        "focus": "理解三大中值定理的条件与几何意义，会用洛必达与泰勒",
        "tasks": [
            ("罗尔定理与拉格朗日中值定理", "画出几何图形，写出定理条件与结论", 35),
            ("柯西中值定理", "理解三个定理之间的推导关系", 30),
            ("洛必达法则专项", "做 12 道未定式极限，注意先判断类型", 40),
            ("泰勒公式", "写出 e^x、sinx、ln(1+x) 在 0 点的展开式", 40),
            ("中值定理证明题", "完成 5 道构造辅助函数的证明题", 40),
            ("综合小测", "限时完成一套中值定理专题卷", 40),
            ("周复盘", "总结证明题的辅助函数构造套路", 25),
        ],
    },
    {
        "week": 4,
        "title": "综合冲刺",
        "focus": "整套卷训练与错题清零，形成稳定的解题节奏",
        "tasks": [
            ("第一套综合卷", "限时 90 分钟完成，模拟考试环境", 90),
            ("试卷订正", "逐题分析错误原因，写出正确思路", 45),
            ("第二套综合卷", "限时 90 分钟", 90),
            ("薄弱专题突破", "针对正确率最低的专题再练 10 题", 45),
            ("错题重做", "把三周以来的错题全部重做一遍", 50),
            ("第三套综合卷", "限时 90 分钟", 90),
            ("总结与回顾", "整理公式手册，标注仍需巩固的点", 30),
        ],
    },
]


async def get_or_create_user(db) -> User:
    user = await db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(
            email=DEMO_EMAIL,
            nickname=DEMO_NICKNAME,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        await db.flush()
        print(f"  已创建演示账号 {DEMO_EMAIL} / {DEMO_PASSWORD}")
    else:
        user.nickname = user.nickname or DEMO_NICKNAME
        print(f"  演示账号已存在，复用 id={user.id}")

    profile = await db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        profile = UserProfile(user_id=user.id, preferences={})
        db.add(profile)
        await db.flush()

    profile.level = "基础"
    profile.long_term_summary = (
        "正在准备期末高等数学与线性代数，每天可投入约 40 分钟；"
        "概念理解较快，但复合函数求导与矩阵运算步骤容易漏项，需要更多专项练习。"
    )
    profile.preferences = {
        "facts": ["正在准备期末高等数学与线性代数", "每天学习时间约 40 分钟"],
        "preferences": ["喜欢先看例题再看概念定义", "希望每次讲解都给出一个具体反例"],
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    await db.commit()
    await db.refresh(user)
    return user


async def seed_documents(db, user: User) -> None:
    if not SEED_DIR.exists():
        print("  未找到 seed 目录，跳过资料导入")
        return

    for path in sorted(SEED_DIR.glob("*.md")):
        exists = await db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.user_id == user.id,
                KnowledgeDocument.original_name == path.name,
            )
        )
        if exists is not None:
            print(f"  资料已存在，跳过：{path.name}")
            continue

        stored_name = f"{uuid.uuid4().hex}.md"
        target_dir = Path(settings.upload_dir) / str(user.id)
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target_dir / stored_name)

        document = KnowledgeDocument(
            user_id=user.id,
            filename=stored_name,
            original_name=path.name,
            mime="text/markdown",
            size_bytes=path.stat().st_size,
            status="processing",
        )
        db.add(document)
        await db.commit()
        await db.refresh(document)

        print(f"  正在解析并向量化：{path.name} …")
        await process_document(document.id)
        await db.refresh(document)
        if document.status == "ready":
            print(f"    完成，共 {document.chunk_count} 个片段")
        else:
            print(f"    失败：{document.error}")


async def seed_plan(db, user: User) -> tuple[StudyGoal, list[StudyTask]]:
    goal = await db.scalar(
        select(StudyGoal).where(StudyGoal.user_id == user.id, StudyGoal.title.like("4 周复习%"))
    )
    if goal is not None:
        tasks = (
            await db.execute(select(StudyTask).where(StudyTask.goal_id == goal.id))
        ).scalars().all()
        print(f"  学习计划已存在，复用 goal_id={goal.id}（{len(tasks)} 个任务）")
        return goal, list(tasks)

    start = date.today() - timedelta(days=9)
    total_days = 28
    goal = StudyGoal(
        user_id=user.id,
        title="4 周复习高等数学与线性代数",
        description="每天约 40 分钟，按「概念 → 例题 → 练习 → 复盘」推进，第 4 周做整套模拟卷。",
        target_date=start + timedelta(days=total_days - 1),
        daily_minutes=40,
        level="基础",
        status="active",
    )
    db.add(goal)
    await db.flush()

    tasks: list[StudyTask] = []
    day_cursor = 0
    for week in PLAN_WEEKS:
        plan = StudyPlan(
            goal_id=goal.id,
            user_id=user.id,
            week_index=week["week"],
            title=week["title"],
            focus=week["focus"],
            content={"week": week["week"], "title": week["title"], "focus": week["focus"]},
        )
        db.add(plan)
        await db.flush()

        for offset, (title, detail, minutes) in enumerate(week["tasks"]):
            task_date = start + timedelta(days=day_cursor + offset)
            # 前 9 天全部完成；今天完成一部分；之后保持待办
            if task_date < date.today():
                status = "done"
            elif task_date == date.today():
                status = "done" if offset % 2 == 0 else "pending"
            else:
                status = "pending"

            task = StudyTask(
                goal_id=goal.id,
                plan_id=plan.id,
                user_id=user.id,
                task_date=task_date,
                title=title,
                detail=detail,
                est_minutes=minutes,
                status=status,
                completed_at=datetime.now(timezone.utc) if status == "done" else None,
            )
            db.add(task)
            tasks.append(task)

        day_cursor += len(week["tasks"])

    await db.commit()
    print(f"  已生成学习计划：{len(tasks)} 个任务（goal_id={goal.id}）")
    return goal, tasks


async def seed_quiz(db, user: User) -> None:
    existing = await db.scalar(
        select(QuizItem).where(QuizItem.user_id == user.id).limit(1)
    )
    if existing is not None:
        print("  题库已有数据，跳过题目生成")
        return

    point_map: dict[str, KnowledgePoint] = {}
    for entry in QUIZ_BANK:
        point = point_map.get(entry["point"])
        if point is None:
            point = await db.scalar(
                select(KnowledgePoint).where(
                    KnowledgePoint.user_id == user.id, KnowledgePoint.name == entry["point"]
                )
            )
            if point is None:
                point = KnowledgePoint(
                    user_id=user.id,
                    name=entry["point"],
                    subject=entry["topic"],
                    mastery=0.35,
                    practice_count=2,
                    last_reviewed_at=datetime.now(timezone.utc) - timedelta(days=1),
                )
                db.add(point)
                await db.flush()
            point_map[entry["point"]] = point

        item = QuizItem(
            user_id=user.id,
            knowledge_point_id=point.id,
            topic=entry["topic"],
            question=entry["question"],
            options=entry["options"],
            answer=entry["answer"],
            explanation=entry["explanation"],
            difficulty=entry["difficulty"],
            source="知识库",
        )
        db.add(item)

    await db.commit()

    # 前两题制造一次答错，形成错题本与复习队列
    items = (
        await db.execute(select(QuizItem).where(QuizItem.user_id == user.id).order_by(QuizItem.id))
    ).scalars().all()
    if len(items) >= 3:
        wrong_one, wrong_two, right_one = items[0], items[3], items[1]

        db.add(
            QuizAttempt(
                quiz_item_id=wrong_one.id,
                user_id=user.id,
                user_answer="A",
                is_correct=False,
            )
        )
        db.add(
            Mistake(
                user_id=user.id,
                quiz_item_id=wrong_one.id,
                wrong_count=1,
                review_count=0,
                next_review_at=date.today(),
            )
        )
        db.add(
            QuizAttempt(
                quiz_item_id=wrong_two.id,
                user_id=user.id,
                user_answer="A",
                is_correct=False,
            )
        )
        db.add(
            Mistake(
                user_id=user.id,
                quiz_item_id=wrong_two.id,
                wrong_count=2,
                review_count=1,
                next_review_at=date.today(),
                last_review_at=datetime.now(timezone.utc) - timedelta(days=2),
            )
        )
        db.add(
            QuizAttempt(
                quiz_item_id=right_one.id,
                user_id=user.id,
                user_answer=right_one.answer,
                is_correct=True,
            )
        )
        await db.commit()
        print(f"  已生成 {len(items)} 道题，并写入 2 条错题与 3 次作答记录")


async def seed_conversation(db, user: User) -> None:
    existing = await db.scalar(
        select(Conversation).where(Conversation.user_id == user.id).limit(1)
    )
    if existing is not None:
        print("  已有会话记录，跳过")
        return

    conversation = Conversation(
        user_id=user.id,
        title="制定期末复习计划",
        summary="用户希望用 4 周复习高数与线代，每天 40 分钟，重点补复合函数求导与矩阵运算。",
        message_count=4,
    )
    db.add(conversation)
    await db.flush()

    messages = [
        ("user", "我三周后期末考试，高数和线代都要考，每天能学 40 分钟，帮我安排一下。"),
        (
            "assistant",
            "## 复习思路\n\n先补概念，再练题型，最后整套卷。\n\n"
            "1. **第 1 周**：函数与极限打底，重点整理等价无穷小；\n"
            "2. **第 2 周**：导数与微分，链式法则每天练 15 题；\n"
            "3. **第 3 周**：中值定理与洛必达，练辅助函数构造；\n"
            "4. **第 4 周**：三套综合卷 + 错题清零。\n\n"
            "> **下一步**：去学习看板勾选今天的任务，学完一节回来让我出 5 道题检验。",
        ),
        ("user", "那我先看导数这部分，你能根据我的笔记出几道题吗？"),
        (
            "assistant",
            "已经根据你的《高等数学-导数与微分笔记》生成了 5 道题，覆盖链式法则、可导与连续、洛必达法则三个考点。\n\n"
            "> **下一步**：去「测验」页作答，答错的题会自动进入复习队列。",
        ),
    ]
    for role, content in messages:
        db.add(
            Message(
                conversation_id=conversation.id,
                user_id=user.id,
                role=role,
                content=content,
                meta={},
            )
        )
    await db.commit()
    print("  已生成 1 个示例会话（4 条消息）")


async def main() -> None:
    print("=" * 56)
    print("  知序 ZhiXu · 演示数据初始化")
    print("=" * 56)

    await init_models()
    try:
        await vector_store.ensure_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"  [警告] Qdrant 初始化失败：{exc}（稍后上传会重试）")

    async with AsyncSessionLocal() as db:
        user = await get_or_create_user(db)
        print("\n[1/5] 示例资料")
        await seed_documents(db, user)
        print("\n[2/5] 学习计划")
        await seed_plan(db, user)
        print("\n[3/5] 题库与错题")
        await seed_quiz(db, user)
        print("\n[4/5] 示例会话")
        await seed_conversation(db, user)

    await vector_store.close()
    await dispose_engine()

    print("\n[5/5] 完成")
    print("-" * 56)
    print(f"  登录账号：{DEMO_EMAIL}")
    print(f"  登录密码：{DEMO_PASSWORD}")
    print("-" * 56)


if __name__ == "__main__":
    asyncio.run(main())
