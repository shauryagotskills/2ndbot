# Telegram Number API (Railway)

FastAPI service that forwards an integer query to an authorized Telegram bot as:

`/num <number> by user`

It returns the first response from the bot and converts literal `\\n` sequences into actual line breaks.

## Files

- `main.py` — API and Telegram client
- `requirements.txt` — Python dependencies
- `Procfile` and `railway.json` — Railway startup configuration
- `.env.example` — environment-variable template

## Deploy on Railway

1. Upload these files to a GitHub repository.
2. In Railway, choose **New Project → Deploy from GitHub repo**.
3. Open the service's **Variables** tab and add:
   - `API_ID`
   - `API_HASH`
   - `BOT_USERNAME`
   - `SESSION_STRING`
   - `REPLY_TIMEOUT` (optional; defaults to `20`)
4. Deploy. Railway reads `railway.json` and starts the FastAPI app.
5. Open the generated public domain and test `/health`.

## API

Example:

`https://YOUR-RAILWAY-DOMAIN/?query=7`

The bot receives `/num 7 by user`.

## Security

- Do not commit `.env` or paste credentials into source code.
- The Telegram API hash and session string are secrets. If they were exposed, revoke the old Telegram session and generate a new one.
- This service serializes requests so two simultaneous API calls do not accidentally consume each other's bot replies.
- Use only with a Telegram bot and data you are authorized to access.
