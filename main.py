
import asyncio
import os
import re

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import FloodWaitError

load_dotenv()

# ================= CONFIGURATION =================

API_ID = int(os.getenv("API_ID", "32408419"))
API_HASH = os.getenv("API_HASH", "fd9a7bb76a3c5c36a55618aeb9a1acc7")

BOT_USERNAME = "sonambewafabot"

SESSION_STRING = os.getenv("SESSION_STRING", "1BVtsOLoBu0Mc5NLa5Xy3xZc1vqh8DHQI6fca9rTH8cPVL1E-o-n8zrYFL2L8LaH6z2dQn1x40pVnG7HX2K52dqe3c3TDFlkaVNDGmWIxYmhua_v70i1boOYhrLjzfearQ4AQXy4-jDs0RK9hG9b_aP3TC7TgPCkb9LVbnXtvVlH4rY0wD5psL_VzyO8gaZQNCz6rf69ZEd08w1D2Kf0tVwEV88C3nM0sO3waNMT0CUuGSRxzjF3W55Hm43kFtrSmxHYIC536mgpzon3MaiLx5-N4JzxcW24ilGD6pRfBDzt1-Wkw-vmYaOo27GQOqhyQzsXsydyKBv5cGbRamPtGr6oRtXhbkQQ=")

REPLY_TIMEOUT = float(os.getenv("REPLY_TIMEOUT", "20"))

# ================= FASTAPI APP =================

app = FastAPI(title="Telegram Number API")

client = TelegramClient(
    StringSession(SESSION_STRING),
    API_ID,
    API_HASH
)

# Prevent concurrent requests from mixing Telegram replies
request_lock = asyncio.Lock()


# ================= RESPONSE FORMATTER =================

def format_response(text: str) -> str:

    if not text:
        return ""

    # Convert escaped and slash-based newline formats
    text = text.replace("\\r\\n", "\n")
    text = text.replace("\\n", "\n")
    text = text.replace("/n", "\n")

    # Convert actual newline formats
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove trailing spaces from every line
    lines = [
        line.rstrip()
        for line in text.split("\n")
    ]

    text = "\n".join(lines)

    # Limit excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ================= STARTUP =================

@app.on_event("startup")
async def startup():

    await client.start()

    print("Telegram client connected successfully")


# ================= SHUTDOWN =================

@app.on_event("shutdown")
async def shutdown():

    if client.is_connected():
        await client.disconnect()

    print("Telegram client disconnected")


# ================= NUMBER SEARCH API =================

@app.get("/")
async def get_meaning(
    query: str = Query(..., description="Enter number")
):

    query = query.strip()

    # Validate integer
    try:
        int(query)

    except (ValueError, TypeError):

        raise HTTPException(
            status_code=400,
            detail="Please enter a valid integer"
        )

    bot_query = f"/num {query}"

    try:

        async with request_lock:

            bot = await client.get_entity(BOT_USERNAME)

            async with client.conversation(
                bot,
                timeout=REPLY_TIMEOUT,
                exclusive=True
            ) as conv:

                await conv.send_message(bot_query)

                reply = await conv.get_response()

            # Format Telegram response
            response_text = format_response(
                reply.raw_text or ""
            )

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

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# ================= HEALTH CHECK =================

@app.get("/health")
async def health():

    return {
        "status": "ok",
        "telegram_connected": client.is_connected()
    }


# ================= RUN SERVER =================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000"))
    )
