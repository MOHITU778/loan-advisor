"""LLM wrapper client."""

import os
import httpx
from typing import Optional

LLM_BASE_URL = "https://llm-wrapper-741152993481.asia-south1.run.app"
LLM_TOKEN = os.getenv("LLM_API_TOKEN", "lw_A0uKCDIITrZCIS8iLHvpKkSimGsv6mWv6CtdMh8QPCw")


async def query_llm(prompt: str, metadata: Optional[dict] = None) -> str:
    payload: dict = {"prompt": prompt}
    if metadata:
        payload["metadata"] = metadata

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{LLM_BASE_URL}/llm/query",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {LLM_TOKEN}",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        # Handle various response shapes from the wrapper
        if isinstance(data, str):
            return data
        if isinstance(data, dict):
            return (
                data.get("response")
                or data.get("content")
                or data.get("text")
                or data.get("answer")
                or str(data)
            )
        return str(data)
