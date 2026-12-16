"""场景测试：空知识库、出题、学习计划、任务勾选、会话删除。"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"


async def stream(client: httpx.AsyncClient, content: str, conversation_id: int | None = None):
    events: list[tuple[str, dict]] = []
    async with client.stream(
        "POST",
        "/api/chat/stream",
        json={"content": content, "conversation_id": conversation_id},
        timeout=300.0,
    ) as resp:
        if resp.status_code != 200:
            print("  HTTP", resp.status_code, (await resp.aread()).decode("utf-8", "replace")[:300])
            return events
        name = None
        async for line in resp.aiter_lines():
            if line.startswith("event: "):
                name = line[7:].strip()
            elif line.startswith("data: ") and name:
                try:
                    events.append((name, json.loads(line[6:])))
                except json.JSONDecodeError:
                    pass
                name = None
    return events


def summarize(events: list[tuple[str, dict]]) -> None:
    for name, data in events:
        if name == "plan":
            print(f"  [plan] {len(data.get('steps') or [])} 步")
            for s in data.get("steps") or []:
                print(f"     {s.get('id')}. {s.get('title')} -> {s.get('tool')} {s.get('args')}")
        elif name == "step":
            print(f"  [step] {data.get('id')} {data.get('status')} {data.get('tool')} {data.get('error') or ''}")
        elif name == "warning":
            print(f"  [warning] {json.dumps(data, ensure_ascii=False)[:220]}")
        elif name == "replan":
            print(f"  [replan] {json.dumps(data, ensure_ascii=False)[:220]}")
        elif name == "artifact":
            print(f"  [artifact] {json.dumps(data, ensure_ascii=False)[:220]}")
        elif name == "citations":
            print(f"  [citations] {len(data.get('citations') or [])}")
        elif name == "error":
            print(f"  [error] {data}")
    answer = "".join(d.get("delta", "") for n, d in events if n == "token")
    print("  回答:", answer[:220].replace("\n", " "))


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=300.0) as client:
        print("=" * 60)
        print("A. 新用户（空知识库）")
        print("=" * 60)
        email = "empty_kb@zhixu.ai"
        r = await client.post(
            "/api/auth/register",
            json={"email": email, "password": "test123456", "nickname": "空库同学"},
        )
        if r.status_code == 400:
            r = await client.post(
                "/api/auth/login", json={"email": email, "password": "test123456"}
            )
        token = r.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        events = await stream(client, "根据我的笔记总结第三章的重点")
        summarize(events)

        print("\n" + "=" * 60)
        print("B. 演示账号：按资料出题")
        print("=" * 60)
        r = await client.post(
            "/api/auth/login", json={"email": "demo@zhixu.ai", "password": "demo123456"}
        )
        client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        before = len((await client.get("/api/quiz/items", params={"limit": 100})).json())
        events = await stream(client, "根据我的资料出 3 道高等数学单选题，中等难度")
        summarize(events)
        after_items = (await client.get("/api/quiz/items", params={"limit": 100})).json()
        print(f"  题库数量：{before} -> {len(after_items)}")

        print("\n" + "=" * 60)
        print("C. 演示账号：制定 3 周复习计划")
        print("=" * 60)
        events = await stream(client, "帮我制定一份 3 周线性代数复习计划，每天 30 分钟")
        summarize(events)
        r = await client.get("/api/study/goals")
        goals = r.json()
        print("  目标数:", len(goals))
        for g in goals:
            print(f"    - {g['title']} progress={g.get('progress')} status={g.get('status')}")

        print("\n" + "=" * 60)
        print("D. 看板任务勾选")
        print("=" * 60)
        d = (await client.get("/api/study/dashboard")).json()
        pending = next((t for t in d["today_tasks"] if t["status"] != "done"), None)
        if pending:
            r = await client.patch(f"/api/study/tasks/{pending['id']}", json={"status": "done"})
            print("  PATCH:", r.status_code, r.json().get("status"))
            r = await client.patch(f"/api/study/tasks/{pending['id']}", json={"status": "pending"})
            print("  还原:", r.status_code, r.json().get("status"))
        else:
            print("  今日无待办任务")

        print("\n" + "=" * 60)
        print("E. 错误处理：非法输入")
        print("=" * 60)
        r = await client.post("/api/chat/stream", json={"content": "   "})
        print("  空白消息:", r.status_code)
        r = await client.get("/api/conversations/999999")
        print("  不存在的会话:", r.status_code)


if __name__ == "__main__":
    asyncio.run(main())
