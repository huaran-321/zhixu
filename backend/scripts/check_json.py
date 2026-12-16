import asyncio

from app.services.llm import generate_json


async def main() -> None:
    data = await generate_json(
        "你是一个 JSON 生成器，只输出 JSON。",
        '请输出 {"ok": true, "name": "zhixu"}',
    )
    print(type(data).__name__, data)


asyncio.run(main())
