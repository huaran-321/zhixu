"""补充接口测试：上传/删除资料、会话删除、目标详情、复习提交、资料检索。"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=180.0) as client:
        r = await client.post(
            "/api/auth/login", json={"email": "demo@zhixu.ai", "password": "demo123456"}
        )
        client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        print("1) 上传资料")
        content = (
            "# 测试资料\n\n"
            "## 泰勒展开\n\n"
            "函数在一点附近的泰勒公式可以把复杂函数近似为多项式。\n"
            "常见展开：e^x = 1 + x + x^2/2! + o(x^2)。\n"
        ).encode("utf-8")
        files = {"file": ("测试-泰勒展开.md", content, "text/markdown")}
        r = await client.post("/api/kb/upload", files=files)
        print("  上传:", r.status_code, r.text[:160])
        doc_id = r.json().get("id")
        for _ in range(30):
            r = await client.get("/api/kb/documents")
            doc = next((d for d in r.json() if d["id"] == doc_id), None)
            if doc and doc["status"] in {"ready", "failed"}:
                print("  状态:", doc["status"], "chunks:", doc["chunk_count"], "error:", doc["error"])
                break
            await asyncio.sleep(0.5)

        if doc_id:
            r = await client.delete(f"/api/kb/documents/{doc_id}")
            print("  删除:", r.status_code, "body:", (await r.aread())[:40])
            r = await client.get("/api/kb/documents")
            print("  剩余文档:", len(r.json()))

        print("\n2) 目标详情")
        goals = (await client.get("/api/study/goals")).json()
        if goals:
            gid = goals[-1]["id"]
            r = await client.get(f"/api/study/goals/{gid}")
            detail = r.json()
            print("  目标:", detail["title"], "周计划:", len(detail.get("plans") or []))
            plans = detail.get("plans") or []
            if plans:
                print("  第一周任务:", len(plans[0].get("tasks") or []))

        print("\n3) 复习队列提交")
        due = (await client.get("/api/quiz/review/due")).json()
        print("  到期:", len(due))
        if due:
            item = due[0]
            answer = "A"
            r = await client.post(
                f"/api/quiz/items/{item.get('quiz_item_id') or item.get('id')}/answer",
                json={"answer": answer},
            )
            print("  提交:", r.status_code, r.text[:180])

        print("\n4) 会话删除")
        convs = (await client.get("/api/conversations")).json()
        if convs:
            cid = convs[0]["id"]
            r = await client.delete(f"/api/conversations/{cid}")
            print("  删除会话:", r.status_code, "body:", (await r.aread())[:40])

        print("\n5) 资料检索命中")
        r = await client.get("/api/kb/stats")
        print("  ", r.json())


if __name__ == "__main__":
    asyncio.run(main())
