import asyncio
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import FloodWaitError

load_dotenv()

API_ID = 32408419
API_HASH = "fd9a7bb76a3c5c36a55618aeb9a1acc7"
BOT_USERNAME = "TrueCalleRobot"
SESSION_STRING = "1BVtsOIUBu1BW_ux2xTvdamUPRDNmr7j-e_eed5ppfJVZlcvcec2xnd5t0pjMskfdtEB18V5RQen92hO9q0i_QeM31fkGQXCUaQ09t-Cl1dDYaD4bFtRAtImV9zDCeuGq8GyuN_qS-ZPnp69OttR9t8mvvsIe2gwPKQU98bvF90Vhl_3obFf2w6YOAwGdwNkzh8EgErX3KPz0sBdoWeYQ9xomD7ff_Cf0Kt42GzmXK_h7fdFhgEtxgrGbRS-aE1qoG8PdXhXbB6ohysBC2Gq0QsKCDq5JOsyTnvNVlqs6A3eyImJYHSqcMXgLGC1P3dhQw21La54tvON2BPq5_zI9_urxOXMAiEo="
REPLY_TIMEOUT = float(os.getenv("REPLY_TIMEOUT", "20"))

app = FastAPI(title="Telegram Number API")
client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)

# One request at a time prevents replies from concurrent requests being mixed up.
request_lock = asyncio.Lock()


@app.on_event("startup")
async def startup():
    await client.start()
    print("Telegram client connected")


@app.on_event("shutdown")
async def shutdown():
    if client.is_connected():
        await client.disconnect()


@app.get("/")
async def get_meaning(
    query: str = Query(..., description="Any integer")
):
    query = query.strip()

    # Accept any integer, with no application-level minimum or maximum.
    try:
        int(query)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid integer"
        )

    bot_query = f"/num {query} by user"

    try:
        async with request_lock:
            bot = await client.get_entity(BOT_USERNAME)

            # Telethon conversation waits for the first response in this chat.
            async with client.conversation(
                bot,
                timeout=REPLY_TIMEOUT,
                exclusive=True
            ) as conv:
                await conv.send_message(bot_query)
                reply = await conv.get_response()

            # Preserve the complete text; turn literal backslash-n into line breaks.
            response_text = (reply.raw_text or "").replace("\\n", "\n")

            return {
                "query": query,
                "bot_query": bot_query,
                "bot_response": response_text,
                "status": "success"
            }

    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=408,
            detail="Telegram bot did not reply before timeout"
        )
    except FloodWaitError as e:
        raise HTTPException(
            status_code=429,
            detail=f"Telegram rate limit. Retry after {e.seconds} seconds"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}
