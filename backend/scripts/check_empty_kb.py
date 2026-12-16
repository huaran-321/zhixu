"""验证空知识库场景会如实告警（使用一次性账号）。"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"
OUT = BACKEND_DIR.parent / ".tmp" / "empty_kb_answer.json"


async def main() -> None:
    email = f"qa_empty_{int(time.time())}@zhixu.ai"
    async with httpx.AsyncClient(base_url=BASE, timeout=300.0) as client:
        r = await client.post(
            "/api/auth/register",
            json={"email": email, "password": "test123456", "nickname": "空库验证"},
        )
        r.raise_for_status()
        client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        events = []
        async with client.stream(
            "POST",
            "/api/chat/stream",
            json={"content": "根据我的笔记总结第三章的重点"},
            timeout=300.0,
        ) as resp:
            name = None
            async for line in resp.aiter_lines():
                if line.startswith("event: "):
                    name = line[7:].strip()
                elif line.startswith("data: ") and name:
                    try:
                        events.append([name, json.loads(line[6:])])
                    except json.JSONDecodeError:
                        pass
                    name = None
        answer = "".join(d.get("delta", "") for n, d in events if n == "token")
        warnings = [d for n, d in events if n == "warning"]
        plan = [d for n, d in events if n == "plan"]
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(
            json.dumps(
                {
                    "email": email,
                    "warnings": warnings,
                    "answer_head": answer[:600],
                    "plan": plan,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("warning_count", len(warnings))
        print("warned_empty_kb", any("知识库为空" in json.dumps(w, ensure_ascii=False) for w in warnings))
        print("written", OUT)


if __name__ == "__main__":
    asyncio.run(main())
