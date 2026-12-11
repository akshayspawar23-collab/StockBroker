# Railway Deployment Guide — Stock Analyzer Backend

Deploy your Stock Analyzer backend to [Railway](https://railway.app) for $5/month always-on hosting with PostgreSQL.

---

## Prerequisites

1. **GitHub account** — Railway deploys directly from your repo.
2. **Railway account** — sign up at [railway.app](https://railway.app) (free $5 trial credit).
3. **Backend code pushed to GitHub**:
   ```bash
   cd /Users/akshaypawar/Desktop/Kiro/StockBroker
   git init
   git add .
   git commit -m "Stock Analyzer backend ready for Railway"
   git branch -M main
   # Create a new repo on GitHub (name it "StockBroker"), then:
   git remote add origin https://github.com/YOUR_USERNAME/StockBroker.git
   git push -u origin main
   ```

---

## Step 1: Create Railway Project

1. Go to [railway.app/new](https://railway.app/new)
2. Click **Deploy from GitHub repo**
3. Connect your GitHub account if needed
4. Select `StockBroker` repo
5. Railway auto-detects Python + Nixpacks and starts building

---

## Step 2: Add PostgreSQL Database

1. In the Railway project dashboard, click **+ New**
2. Select **Database → PostgreSQL**
3. Railway provisions a Postgres instance and sets `DATABASE_URL` automatically
4. Your backend code already supports this — no changes needed

---

## Step 3: Set Environment Variables

Click on your **backend service** → **Variables** → **+ New Variable**:

| Variable | Value | Required? |
|----------|-------|-----------|
| `APP_ENV` | `production` | ✅ Required |
| `SECRET_KEY` | (generate a random 32-char string) | ✅ Required |
| `OPENAI_API_KEY` | (your OpenAI key, if using AI chat) | Optional |
| `ALLOWED_ORIGINS` | `*` or your frontend URL | ✅ Required |
| `MIN_BUY_SCORE` | `65` | Optional (has default) |
| `SCAN_UNIVERSE_SIZE` | `200` | Optional (has default) |

**Generate a secure SECRET_KEY**:
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

---

## Step 4: Deploy

1. Railway builds automatically on every `git push` to `main`
2. First deploy takes ~3 minutes (installs dependencies)
3. Once deployed, Railway gives you a public URL:
   ```
   https://stockbroker-production-xxxx.up.railway.app
   ```

---

## Step 5: Verify Deployment

Test the health endpoint:
```bash
curl https://YOUR_RAILWAY_URL/health
```

Expected response:
```json
{
  "status": "healthy",
  "db": "postgresql",
  "db_connected": true,
  "env": "production"
}
```

Visit the interactive API docs:
```
https://YOUR_RAILWAY_URL/docs
```

---

## Step 6: Update Frontend to Use Railway URL

Edit `frontend/.env`:
```bash
EXPO_PUBLIC_API_URL=https://YOUR_RAILWAY_URL/api/v1
```

Rebuild the APK:
```bash
cd /Users/akshaypawar/Desktop/Kiro/StockBroker/frontend
npx eas-cli build --profile preview --platform android
```

---

## Step 7: Trigger First Scan

```bash
curl -X POST https://YOUR_RAILWAY_URL/api/v1/scanner/run
```

After 2–3 minutes, check for recommendations:
```bash
curl https://YOUR_RAILWAY_URL/api/v1/recommendations/today
```

---

## Cost Breakdown

| Service | Plan | Cost |
|---------|------|------|
| **Railway Hobby** | 500 hours/month execution | **$5/month** |
| **PostgreSQL add-on** | 1GB storage | **Included** |
| **Total** | | **~$5/month** |

Your backend runs 24/7. The scheduler automatically scans stocks during IST market hours (8:30 AM, 9:30 AM, 3:45 PM) every weekday.

---

## Logs & Monitoring

View logs in Railway dashboard:
1. Click your backend service
2. Click **Deployments** → latest deployment
3. Click **View Logs**

Useful filters:
- `Scheduled scan` — see scan results
- `ERROR` — catch runtime errors
- `Strategy weights updated` — verify self-learning engine runs nightly at 8 PM IST

---

## Automated Backups

Railway **automatically backs up** your PostgreSQL database daily. You can restore from any snapshot in the **Backups** tab.

---

## Troubleshooting

### "Application startup failed"
- Check **Variables** tab — ensure `APP_ENV=production` and `DATABASE_URL` is set
- Check logs for missing dependencies

### "No recommendations found"
- Trigger a manual scan: `curl -X POST https://YOUR_RAILWAY_URL/api/v1/scanner/run`
- Wait 2–3 minutes (scanning 175 stocks takes time)

### "Database connection error"
- Ensure PostgreSQL add-on is running
- Railway sets `DATABASE_URL` automatically — do NOT override it manually

---

## Production Best Practices

✅ **Always deployed**: Railway restarts your service automatically on crashes (up to 5 retries)  
✅ **Environment isolation**: Never commit `.env` to git — use Railway's Variables tab  
✅ **Zero-downtime deploys**: Railway does rolling deploys on every `git push`  
✅ **Logs retained**: 7 days of logs available in dashboard  
✅ **SSL/HTTPS**: All Railway URLs are HTTPS by default  

---

## Done!

Your Stock Analyzer backend is now live 24/7. The app works from anywhere with internet. No laptop required.

**Next step**: Share the APK with friends and test the app end-to-end.
