# GrantPilot — Automated Grant Discovery & Application Platform

A self-hosted web application that automatically scans Indian government grant portals daily, matches grants to your products using AI scoring, and applies on your behalf.

---

## Features

- **Daily automated scan** of 8+ grant portals (Startup India, AIM, MeitY, DST, DBT, SIDBI, T-Hub, NASSCOM)
- **AI-powered grant matching** — scores each grant against your products
- **Auto-apply** when match score exceeds your threshold (default 80%)
- **Stores all company data** — CIN, GST, DPIIT, MSME/Udyam, PAN, TAN, bank details
- **Full application tracking** — submitted, under review, shortlisted, approved, rejected
- **Activity log** with complete audit trail

---

## Quick Start (Local)

```bash
# 1. Clone / extract the project
cd grantpilot

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy and configure environment
cp .env.example .env
# Edit .env — at minimum change SECRET_KEY

# 5. Run the app
python app.py
```

Open http://localhost:5000 in your browser.

---

## Deploy with Docker (Recommended)

```bash
# 1. Copy environment file
cp .env.example .env
# Edit .env and set SECRET_KEY

# 2. Build and start
docker-compose up -d

# 3. Open in browser
# http://your-server-ip:5000
```

---

## Deploy to a VPS (Ubuntu/Debian)

```bash
# Install Docker
curl -fsSL https://get.docker.com | sh

# Clone project
git clone <your-repo> /opt/grantpilot
cd /opt/grantpilot

# Configure
cp .env.example .env
nano .env  # Set SECRET_KEY

# Start
docker-compose up -d
```

To serve on port 80 with a domain, add Nginx reverse proxy:

```nginx
server {
    listen 80;
    server_name yourdomain.com;
    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## Free Hosting Options

| Platform | Notes |
|---|---|
| **Render.com** | Free tier — push to GitHub, connect repo |
| **Railway.app** | ~$5/month, very simple deployment |
| **Fly.io** | Free tier available, Docker-based |
| **DigitalOcean** | $6/month droplet, use docker-compose |

### Deploying to Render (easiest):
1. Push this folder to a GitHub repository
2. Go to render.com → New Web Service
3. Connect your repo
4. Set build command: `pip install -r requirements.txt`
5. Set start command: `gunicorn app:app`
6. Add environment variable: `SECRET_KEY=your-secret`
7. Deploy — done!

---

## Getting an AI API Key (Optional but recommended)

The app works without an API key using keyword matching. For smarter AI-powered matching:

1. Go to https://console.anthropic.com
2. Create an account and get your API key
3. Add to `.env`: `ANTHROPIC_API_KEY=sk-ant-...`

---

## Setup Checklist

After deploying:

1. **Company Profile** — Fill in all company details and registration numbers
2. **My Products** — Add all your products/projects with descriptions and keywords
3. **Run first scan** — Go to Grant Matches → "Run scan now"
4. **Set automation** — Configure scan time and auto-apply thresholds
5. **Add notification email** — So you're notified when applications are submitted

---

## Grant Sources Monitored

- startupindia.gov.in (SISFS, DPIIT)
- aim.gov.in (Atal Innovation Mission)
- meity.gov.in (TIDE 2.0)
- dst.gov.in (NIDHI PRAYAS)
- dbt.gov.in (BIRAC BIG)
- sidbi.in (MSME Fund)
- nasscom.in (Emerge 50)
- t-hub.co (Telangana state grants)
- wehub.telangana.gov.in (Women entrepreneurs)

---

## Adding More Grant Sources

Edit `GRANT_DATABASE` in `app.py` to add more grants. Each entry needs:

```python
{
    "title": "Grant Name",
    "agency": "Issuing agency",
    "description": "What the grant supports",
    "amount": "Funding range",
    "deadline": "Deadline or 'Rolling'",
    "eligibility": "Who can apply",
    "url": "Application URL",
    "source": "domain.com",
    "sector_tags": ["tag1", "tag2"]  # Used for matching
}
```

---

## Security Notes

- Change `SECRET_KEY` in `.env` before deploying
- The app stores registration numbers in SQLite — keep your server secure
- Do not expose the app publicly without authentication if it contains sensitive data
- Consider adding basic HTTP auth for production use

---

## Support

Built for Indian startups. Grant database covers major central government and Telangana state schemes.
