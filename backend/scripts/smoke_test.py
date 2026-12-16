"""端到端接口冒烟测试（不依赖前端）。

用法（backend 目录）：
    .\\.venv\\Scripts\\python.exe -m scripts.smoke_test
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"


def show(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=180.0) as client:
        show("1. 登录")
        r = await client.post(
            "/api/auth/login", json={"email": "demo@zhixu.ai", "password": "demo123456"}
        )
        if r.status_code != 200:
            print("登录失败", r.status_code, r.text)
            return
        data = r.json()
        token = data["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        print("OK 用户:", data["user"]["nickname"], data["user"]["email"])

        show("2. 知识库")
        r = await client.get("/api/kb/documents")
        docs = r.json()
        for doc in docs:
            print(f"  - {doc['original_name']} status={doc['status']} chunks={doc['chunk_count']}")
        r = await client.get("/api/kb/stats")
        print("  统计:", r.json())

        show("3. 学习看板")
        r = await client.get("/api/study/dashboard")
        if r.status_code != 200:
            print("失败", r.status_code, r.text)
        else:
            d = r.json()
            print("  stats:", json.dumps(d["stats"], ensure_ascii=False))
            print("  今日任务:", len(d["today_tasks"]), "| 目标:", len(d["goals"]))
            if d["today_tasks"]:
                t = d["today_tasks"][0]
                print("  首个任务:", t["title"], t["status"])

        show("4. 测验列表 / 提交 / 复习队列")
        r = await client.get("/api/quiz/items", params={"limit": 5})
        items = r.json()
        print("  题目数:", len(items))
        if items:
            first = items[0]
            print("  第一题:", first["question"])
            print("  未作答时是否下发答案:", "answer" in first and first.get("answer") is not None)
            r = await client.post(
                f"/api/quiz/items/{first['id']}/answer",
                json={"answer": first["options"][0][0]},
            )
            print("  提交:", r.status_code, json.dumps(r.json(), ensure_ascii=False)[:200])
        r = await client.get("/api/quiz/review/due")
        print("  到期错题:", len(r.json()))

        show("5. 对话 SSE（规划 + 工具 + 回答）")
        payload = {
            "content": "用我上传的笔记解释复合函数求导，并给一个我资料里的易错点",
            "conversation_id": None,
        }
        events: list[tuple[str, dict]] = []
        async with client.stream("POST", "/api/chat/stream", json=payload, timeout=300.0) as resp:
            print("  状态码:", resp.status_code)
            if resp.status_code != 200:
                print("  响应:", (await resp.aread()).decode("utf-8", "replace")[:400])
                return
            event_name = None
            async for line in resp.aiter_lines():
                if line.startswith("event: "):
                    event_name = line[7:].strip()
                elif line.startswith("data: ") and event_name:
                    raw = line[6:]
                    try:
                        obj = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    events.append((event_name, obj))
                    if event_name == "plan":
                        steps = obj.get("steps") or []
                        print(f"  [plan] {len(steps)} 步 | thought={str(obj.get('thought'))[:60]}")
                        for s in steps:
                            print(f"     {s.get('id')}. {s.get('title')} -> {s.get('tool')}")
                    elif event_name == "step":
                        print(
                            f"  [step] {obj.get('id')} {obj.get('status')} {obj.get('tool')} "
                            f"{obj.get('latency_ms')}ms {str(obj.get('error') or '')[:60]}"
                        )
                    elif event_name == "warning":
                        print(f"  [warning] {obj}")
                    elif event_name == "replan":
                        print(f"  [replan] {obj}")
                    elif event_name == "artifact":
                        print(f"  [artifact] {obj.get('kind')} {obj.get('title')}")
                    elif event_name == "citations":
                        print(f"  [citations] {len(obj.get('citations') or [])} 条")
                    elif event_name == "memory":
                        print(f"  [memory] {json.dumps(obj, ensure_ascii=False)[:120]}")
                    elif event_name == "error":
                        print(f"  [error] {obj}")
                    event_name = None

        tokens = [e for e in events if e[0] == "token"]
        answer = "".join(e[1].get("delta", "") for e in tokens)
        print("\n  回答（前 400 字）:")
        print("  " + answer[:400].replace("\n", "\n  "))
        done = [e for e in events if e[0] == "done"]
        if done:
            d = done[-1][1]
            print(
                f"\n  done: message_id={d.get('message_id')} trace_id={d.get('trace_id')} "
                f"latency={d.get('latency_ms')}ms"
            )

        show("6. 多轮：同一会话追问")
        conv_id = done[-1][1].get("conversation_id") if done else None
        if conv_id:
            events.clear()
            async with client.stream(
                "POST",
                "/api/chat/stream",
                json={"content": "那第一周具体每天做什么？", "conversation_id": conv_id},
                timeout=300.0,
            ) as resp:
                event_name = None
                async for line in resp.aiter_lines():
                    if line.startswith("event: "):
                        event_name = line[7:].strip()
                    elif line.startswith("data: ") and event_name:
                        try:
                            obj = json.loads(line[6:])
                        except json.JSONDecodeError:
                            continue
                        events.append((event_name, obj))
                        if event_name in {"plan", "warning", "error"}:
                            print(f"  [{event_name}] {json.dumps(obj, ensure_ascii=False)[:160]}")
                        event_name = None
            answer2 = "".join(e[1].get("delta", "") for e in events if e[0] == "token")
            print("\n  回答（前 300 字）:")
            print("  " + answer2[:300].replace("\n", "\n  "))
        else:
            print("  未取得会话 id，跳过")

        show("7. 会话历史")
        r = await client.get("/api/conversations")
        convs = r.json()
        print("  会话数:", len(convs))
        if convs:
            r = await client.get(f"/api/conversations/{convs[0]['id']}")
            detail = r.json()
            print("  消息数:", len(detail.get("messages") or []))


if __name__ == "__main__":
    asyncio.run(main())
