import os
from datetime import datetime
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

load_dotenv()

LOGGER_SECRET = os.getenv("LOGGER_SECRET", "")
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")
PORT = int(os.getenv("PORT", "18081"))

NOTION_API_URL = "https://api.notion.com/v1/pages"
NOTION_API_VERSION = "2022-06-28"

app = FastAPI(title="OpenClaw Notion Logger")


class OpenClawPayload(BaseModel):
    timestamp: str = Field(..., description="ISO timestamp, e.g. 2026-03-15T10:42:00Z")
    content: str = Field(..., min_length=1, description="Raw content to store in Notion")
    message_id: Optional[str] = Field(None, description="Optional unique message id")


def format_title(timestamp_str: str) -> str:
    """
    Build a human-readable title for Notion.
    Falls back to raw timestamp if parsing fails.
    """
    try:
        normalized = timestamp_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return f"OpenClaw | {dt.strftime('%Y-%m-%d %H:%M:%S')}"
    except ValueError:
        return f"OpenClaw | {timestamp_str}"


def notion_headers() -> dict:
    return {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_API_VERSION,
    }


def build_notion_payload(data: OpenClawPayload) -> dict:
    properties = {
        "Title": {
            "title": [
                {
                    "text": {
                        "content": format_title(data.timestamp)
                    }
                }
            ]
        },
        "Timestamp": {
            "date": {
                "start": data.timestamp
            }
        },
        "Source": {
            "select": {
                "name": "OpenClaw"
            }
        },
        "Raw Content": {
            "rich_text": [
                {
                    "text": {
                        "content": data.content[:2000]
                    }
                }
            ]
        },
    }

    if data.message_id:
        properties["Message ID"] = {
            "rich_text": [
                {
                    "text": {
                        "content": data.message_id[:2000]
                    }
                }
            ]
        }

    return {
        "parent": {"database_id": NOTION_DATABASE_ID},
        "properties": properties,
    }


async def write_to_notion(data: OpenClawPayload) -> None:
    if not NOTION_TOKEN or not NOTION_DATABASE_ID:
        raise HTTPException(status_code=500, detail="Notion configuration missing")

    payload = build_notion_payload(data)

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                NOTION_API_URL,
                headers=notion_headers(),
                json=payload,
            )
    except httpx.HTTPError as exc:
        print(f"[ERROR] Notion request failed: {exc}")
        raise HTTPException(status_code=502, detail="notion request failed") from exc

    if response.status_code >= 400:
        print(f"[ERROR] Notion API error {response.status_code}: {response.text}")
        raise HTTPException(status_code=502, detail="notion write failed")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/openclaw")
async def receive_openclaw(
    payload: OpenClawPayload,
    x_logger_secret: Optional[str] = Header(default=None),
) -> dict:
    if not LOGGER_SECRET:
        raise HTTPException(status_code=500, detail="logger secret not configured")

    if x_logger_secret != LOGGER_SECRET:
        raise HTTPException(status_code=401, detail="unauthorized")

    await write_to_notion(payload)
    return {"status": "ok"}
