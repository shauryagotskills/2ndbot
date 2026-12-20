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
SESSION_STRING = "1BVtsOLoBu0Mc5NLa5Xy3xZc1vqh8DHQI6fca9rTH8cPVL1E-o-n8zrYFL2L8LaH6z2dQn1x40pVnG7HX2K52dqe3c3TDFlkaVNDGmWIxYmhua_v70i1boOYhrLjzfearQ4AQXy4-jDs0RK9hG9b_aP3TC7TgPCkb9LVbnXtvVlH4rY0wD5psL_VzyO8gaZQNCz6rf69ZEd08w1D2Kf0tVwEV88C3nM0sO3waNMT0CUuGSRxzjF3W55Hm43kFtrSmxHYIC536mgpzon3MaiLx5-N4JzxcW24ilGD6pRfBDzt1-Wkw-vmYaOo27GQOqhyQzsXsydyKBv5cGbRamPtGr6oRtXhbkQQ="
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
