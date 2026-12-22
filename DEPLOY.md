# Deploying Haya

Three parts, each on its own host:

| Part | Host | Folder |
|---|---|---|
| Website | Vercel | `frontend/` |
| API | Render (Docker) | `backend/` |
| Voice agent | LiveKit Cloud | `agent/` |

The free-interview counter lives in a Neon Postgres database. Secrets are typed into each host's
settings page, never committed. Follow the steps in order.

## 1. Neon: the database

In the Neon console, open your project, click **Connect**, and copy the connection string
(it starts with `postgresql://`). Keep it for step 2. The API creates its own tables on first start.

## 2. Render: the API

1. **New → Web Service**, then pick the GitHub repository.
2. Settings:
   - **Root Directory:** `backend`
   - **Language / Runtime:** Docker
   - **Instance type:** Free
   - **Region:** the one closest to your Neon region
   - **Health Check Path:** `/api/status`
3. **Environment variables:**

| Name | Value |
|---|---|
| `DATABASE_URL` | the Neon connection string from step 1 |
| `LIVEKIT_URL` | from your local `.env` |
| `LIVEKIT_API_KEY` | from your local `.env` |
| `LIVEKIT_API_SECRET` | from your local `.env` |
| `OPENROUTER_API_KEY` | from your local `.env` |
| `HAYA_SIGNING_SECRET` | from your local `.env`. It must match the agent's (step 3) |
| `ALLOWED_ORIGINS` | `https://tryhaya.site,https://www.tryhaya.site,https://YOUR-PROJECT.vercel.app` |
| `FREE_INTERVIEWS` | `50` |

4. Deploy. When it's live, open `https://YOUR-SERVICE.onrender.com/api/status`. It should show
   `{"free_total":50,"free_left":50}`.

## 3. LiveKit Cloud: the voice agent

`agent/agent.secrets` already holds the agent's keys. It is created locally and gitignored.

```bash
cd agent && lk agent create --secrets-file agent.secrets
```

Pick the region closest to your users when asked. This creates `agent/livekit.toml`: commit it, so
later updates are just `lk agent deploy`. To check on it:

```bash
lk agent status
```
```bash
lk agent logs
```

**Important:** once it's deployed, don't run the local agent (`uv run main.py dev`) on the same
LiveKit project, or calls may be sent to your Mac instead.

## 4. Vercel: the website

1. **Add New → Project**, then import the GitHub repository.
2. **Root Directory:** `frontend`. Vercel detects Next.js.
3. **Environment variable:** `NEXT_PUBLIC_API_URL` = `https://api.tryhaya.site`
   (or the `onrender.com` address, until step 5 is done).
4. Deploy.

## 5. Your domain (Cloudflare)

- **Website:** in Vercel, open the project → **Settings → Domains**, and add `tryhaya.site` and
  `www.tryhaya.site`. Copy the records Vercel shows into Cloudflare **DNS**, with the proxy set to
  **DNS only** (grey cloud).
- **API:** in Render, open the service → **Settings → Custom Domains**, and add `api.tryhaya.site`.
  Add the CNAME record Render shows in Cloudflare, also **DNS only**.
- HTTPS is set up automatically. It can take from a few minutes to an hour.

## 6. Check it

- Open `https://tryhaya.site`. It should say "50 of 50 free interviews left".
- Do one interview on your phone and one on your laptop, and download the PDF.
- Check spending the next day in OpenRouter, Fish and LiveKit.

## Changing limits later

Edit the environment variables on Render (`FREE_INTERVIEWS`, `INTERVIEWS_PER_DEVICE`,
`INTERVIEWS_PER_NETWORK`, `MAX_LIVE_INTERVIEWS`). Render restarts the API by itself.
