
import asyncio
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import FloodWaitError

load_dotenv()

# ================= CONFIGURATION =================

API_ID = int(os.getenv("API_ID", "32408419"))
API_HASH = os.getenv("API_HASH", "fd9a7bb76a3c5c36a55618aeb9a1acc7")
SESSION_STRING = os.getenv("SESSION_STRING", "1BVtsOLoBu3FOSoyyURnWgQMFhWFF2apFHl3xDTgCjMTjYJzkxc7Codl27PFym6ZQ9ChJJWEj-21y8b73Yp6vTrDV-I54c_Z844zAAV-rs5A8EmH5VlXGx6DeJUcvJBnHHD11Sis74xfvWqliQn_lgNdjF--6BLcX220dvmYaNVfbVg8MXYK3tFuJSLcvEfrA7unnBnvAqxtDM68c1Vqwb7zWBv6KTU7n2FiKum8xcv7uvRmZIFaM0sJ3YNbL0EL9b7VUd_A9DTeCpGsD7hIGl6FHKlS0HMNe1iXr_qdRrJdc4GwGYdP1LJmdwWXfW1HtJfOzD-FlJh8_umhBnRJXD-64UbYmK40=")

BOT_USERNAME = "sonambewafabot"
REPLY_TIMEOUT = float(os.getenv("REPLY_TIMEOUT", "20"))

# ================= FASTAPI =================

app = FastAPI(title="Telegram Number API")

client = TelegramClient(
    StringSession(SESSION_STRING),
    API_ID,
    API_HASH
)

request_lock = asyncio.Lock()


# ================= RESPONSE FORMATTER =================

def format_response(text: str) -> str:

    if not text:
        return ""

    # Convert escaped newline formats
    text = text.replace("\\r\\n", "\n")
    text = text.replace("\\n", "\n")

    # Convert slash-n format
    text = text.replace("/n", "\n")

    # Convert actual newline formats
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove excessive blank lines
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")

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


# ================= NUMBER SEARCH =================

@app.get("/", response_class=PlainTextResponse)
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

            return PlainTextResponse(
                content=response_text,
                media_type="text/plain; charset=utf-8"
            )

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
