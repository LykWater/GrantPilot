from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
import json, os, logging
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "grantpilot-dev-secret-change-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///grantpilot.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = "uploads"

db = SQLAlchemy(app)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Models ────────────────────────────────────────────────────────────────────

class CompanyProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200))
    incorporated_on = db.Column(db.String(20))
    sector = db.Column(db.String(100))
    entity_type = db.Column(db.String(50))
    state = db.Column(db.String(100))
    city = db.Column(db.String(100))
    employees = db.Column(db.String(20))
    turnover = db.Column(db.String(50))
    description = db.Column(db.Text)
    # Registrations
    cin = db.Column(db.String(50))
    gst = db.Column(db.String(20))
    dpiit = db.Column(db.String(50))
    msme = db.Column(db.String(50))
    pan = db.Column(db.String(20))
    tan = db.Column(db.String(20))
    startup_india_id = db.Column(db.String(50))
    iec = db.Column(db.String(50))
    bank_name = db.Column(db.String(100))
    bank_account = db.Column(db.String(50))
    ifsc = db.Column(db.String(20))
    other_certs = db.Column(db.String(200))
    # Contact
    email = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    website = db.Column(db.String(200))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    stage = db.Column(db.String(50))
    description = db.Column(db.Text)
    tech_area = db.Column(db.String(100))
    target_sector = db.Column(db.String(100))
    keywords = db.Column(db.Text)       # JSON list
    funding_need = db.Column(db.String(50))
    ip_status = db.Column(db.String(50))
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Grant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    agency = db.Column(db.String(200))
    description = db.Column(db.Text)
    amount = db.Column(db.String(100))
    deadline = db.Column(db.String(50))
    eligibility = db.Column(db.Text)
    url = db.Column(db.String(500))
    source = db.Column(db.String(100))
    sector_tags = db.Column(db.Text)    # JSON list
    discovered_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)


class GrantMatch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    grant_id = db.Column(db.Integer, db.ForeignKey("grant.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"))
    match_score = db.Column(db.Float)
    match_reason = db.Column(db.Text)
    status = db.Column(db.String(30), default="pending")  # pending/ignored/applied
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    grant = db.relationship("Grant", backref="matches")
    product = db.relationship("Product", backref="matches")


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    grant_id = db.Column(db.Integer, db.ForeignKey("grant.id"))
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"))
    application_ref = db.Column(db.String(100))
    status = db.Column(db.String(50), default="submitted")
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.Text)
    auto_applied = db.Column(db.Boolean, default=False)
    grant = db.relationship("Grant")
    product = db.relationship("Product")


class AutomationSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    scan_hour = db.Column(db.Integer, default=6)
    scan_minute = db.Column(db.Integer, default=0)
    scan_frequency = db.Column(db.String(20), default="daily")
    auto_apply_threshold = db.Column(db.Integer, default=80)
    review_threshold = db.Column(db.Integer, default=50)
    sources = db.Column(db.Text, default=json.dumps([
        "startupindia.gov.in", "aim.gov.in", "meity.gov.in",
        "dst.gov.in", "dbt.gov.in", "sidbi.in"
    ]))
    notify_email = db.Column(db.String(100))
    notify_whatsapp = db.Column(db.String(20))
    apply_state_grants = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    level = db.Column(db.String(20), default="info")   # info/success/warning/error
    message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── Helpers ───────────────────────────────────────────────────────────────────

def log_activity(message, level="info"):
    entry = ActivityLog(message=message, level=level)
    db.session.add(entry)
    db.session.commit()
    logger.info(f"[{level.upper()}] {message}")


def get_or_create_settings():
    s = AutomationSettings.query.first()
    if not s:
        s = AutomationSettings()
        db.session.add(s)
        db.session.commit()
    return s


def get_company():
    c = CompanyProfile.query.first()
    if not c:
        c = CompanyProfile()
        db.session.add(c)
        db.session.commit()
    return c


# ── Grant scraper & matcher ───────────────────────────────────────────────────

GRANT_DATABASE = [
    {
        "title": "Startup India Seed Fund Scheme (SISFS)",
        "agency": "DPIIT / Ministry of Commerce",
        "description": "Financial assistance for early-stage startups for proof of concept, prototype development, product trials, market entry and commercialisation.",
        "amount": "Up to ₹20 Lakhs",
        "deadline": "Rolling",
        "eligibility": "DPIIT-recognised startup, incorporated less than 2 years ago, no prior funding above ₹10L",
        "url": "https://seedfund.startupindia.gov.in",
        "source": "startupindia.gov.in",
        "sector_tags": ["technology", "agritech", "healthtech", "edtech", "fintech", "cleantech"]
    },
    {
        "title": "Atal Innovation Mission — Innovation Grant",
        "agency": "NITI Aayog / AIM",
        "description": "Encourages innovation and entrepreneurship across India. Focus on deep tech, social impact, and sustainability.",
        "amount": "Up to ₹1 Crore",
        "deadline": "Rolling",
        "eligibility": "Indian startup or MSME with innovative product/service",
        "url": "https://aim.gov.in",
        "source": "aim.gov.in",
        "sector_tags": ["ai", "iot", "cleantech", "agritech", "healthtech", "deep tech"]
    },
    {
        "title": "MeitY TIDE 2.0 — Technology Incubation",
        "agency": "Ministry of Electronics and IT",
        "description": "Support ICT-based tech startups in AI, IoT, cybersecurity, blockchain, AR/VR areas.",
        "amount": "Up to ₹75 Lakhs",
        "deadline": "Rolling",
        "eligibility": "ICT-focused startup, registered in India, less than 5 years old",
        "url": "https://meity.gov.in/tide",
        "source": "meity.gov.in",
        "sector_tags": ["ai", "iot", "blockchain", "cybersecurity", "arvr", "technology"]
    },
    {
        "title": "DST NIDHI PRAYAS Grant",
        "agency": "Department of Science & Technology",
        "description": "Support innovators/entrepreneurs to convert their ideas into prototypes.",
        "amount": "Up to ₹10 Lakhs",
        "deadline": "Rolling",
        "eligibility": "Individual innovators or early-stage startups with hardware/deep tech idea",
        "url": "https://nidhi.dst.gov.in",
        "source": "dst.gov.in",
        "sector_tags": ["hardware", "deep tech", "biotech", "cleantech", "manufacturing"]
    },
    {
        "title": "ICAR AgriTech Innovation Fund",
        "agency": "Indian Council of Agricultural Research",
        "description": "Supports startups in agricultural technology, precision farming, post-harvest tech, and supply chain innovation.",
        "amount": "Up to ₹50 Lakhs",
        "deadline": "Rolling",
        "eligibility": "Agritech startup with working prototype, MSME registered preferred",
        "url": "https://icar.org.in",
        "source": "icar.org.in",
        "sector_tags": ["agritech", "agriculture", "precision farming", "food tech", "iot"]
    },
    {
        "title": "DBT BIRAC BIG Grant",
        "agency": "Biotechnology Industry Research Assistance Council",
        "description": "Biotechnology ignition grants for early-stage biotech and life sciences startups.",
        "amount": "Up to ₹50 Lakhs",
        "deadline": "Rolling",
        "eligibility": "Startup/SME with biotech, medtech, agrobio focus, registered in India",
        "url": "https://birac.nic.in",
        "source": "dbt.gov.in",
        "sector_tags": ["biotech", "medtech", "healthtech", "life sciences", "agrobio"]
    },
    {
        "title": "SIDBI MSME Technology Upgradation Fund",
        "agency": "Small Industries Development Bank of India",
        "description": "Subsidised loans and grants for MSMEs to upgrade technology and improve productivity.",
        "amount": "Up to ₹1 Crore",
        "deadline": "Rolling",
        "eligibility": "Registered MSME, Udyam certificate mandatory",
        "url": "https://sidbi.in",
        "source": "sidbi.in",
        "sector_tags": ["manufacturing", "technology", "msme", "productivity"]
    },
    {
        "title": "T-Hub Foundation Grant (Telangana)",
        "agency": "T-Hub, Government of Telangana",
        "description": "State-level grant and acceleration support for startups in Telangana.",
        "amount": "₹5L – ₹25L + mentorship",
        "deadline": "Cohort-based",
        "eligibility": "Startup registered or operating in Telangana",
        "url": "https://t-hub.co",
        "source": "t-hub.co",
        "sector_tags": ["technology", "ai", "iot", "agritech", "healthtech", "fintech"]
    },
    {
        "title": "WE Hub Women Entrepreneur Grant",
        "agency": "WE Hub, Telangana",
        "description": "Grants and incubation for women-led startups in Telangana.",
        "amount": "Up to ₹15 Lakhs",
        "deadline": "Rolling",
        "eligibility": "Women-led startup in Telangana, any sector",
        "url": "https://wehub.telangana.gov.in",
        "source": "wehub.telangana.gov.in",
        "sector_tags": ["all sectors", "women entrepreneur", "telangana"]
    },
    {
        "title": "NASSCOM Emerge 50 Innovation Award",
        "agency": "NASSCOM",
        "description": "Recognition and grants for the most innovative tech startups in India.",
        "amount": "₹10L + ecosystem access",
        "deadline": "Annual",
        "eligibility": "Tech startup, less than 5 years old, product-led",
        "url": "https://nasscom.in/emerge50",
        "source": "nasscom.in",
        "sector_tags": ["technology", "saas", "ai", "fintech", "healthtech"]
    },
]


def score_grant_for_product(grant, product, company):
    """Simple keyword-based scoring (0-100). Replace with AI call when API key set."""
    score = 0
    reasons = []

    prod_keywords = json.loads(product.keywords or "[]")
    all_product_text = " ".join([
        product.name or "", product.description or "",
        product.tech_area or "", product.target_sector or "",
        " ".join(prod_keywords)
    ]).lower()

    grant_text = " ".join([
        grant.get("title", ""), grant.get("description", ""),
        grant.get("eligibility", ""), " ".join(grant.get("sector_tags", []))
    ]).lower()

    # Sector overlap
    grant_tags = [t.lower() for t in grant.get("sector_tags", [])]
    for tag in grant_tags:
        if tag in all_product_text:
            score += 15
            reasons.append(f"Sector match: {tag}")

    # Keyword overlap
    for kw in prod_keywords:
        if kw.lower() in grant_text:
            score += 10
            reasons.append(f"Keyword match: {kw}")

    # Tech area
    if product.tech_area and product.tech_area.lower() in grant_text:
        score += 12
        reasons.append(f"Tech area match: {product.tech_area}")

    # Registration bonuses
    if company and company.dpiit and "dpiit" in grant_text:
        score += 10
        reasons.append("DPIIT recognised startup")
    if company and company.msme and "msme" in grant_text:
        score += 8
        reasons.append("MSME registered")
    if company and company.state and company.state.lower() in grant_text:
        score += 8
        reasons.append(f"State match: {company.state}")

    # Stage alignment
    if product.stage and product.stage.lower() in ["prototype", "mvp"] and "prototype" in grant_text:
        score += 10
        reasons.append("Stage match: early-stage grant")

    return min(score, 98), "; ".join(reasons[:5])


def run_daily_scan():
    """Core scan job — runs once per day (or on demand)."""
    with app.app_context():
        log_activity("Daily grant scan started", "info")
        company = CompanyProfile.query.first()
        products = Product.query.filter_by(active=True).all()
        settings = get_or_create_settings()
        new_matches = 0

        for grant_data in GRANT_DATABASE:
            # Upsert grant
            existing = Grant.query.filter_by(title=grant_data["title"]).first()
            if not existing:
                g = Grant(
                    title=grant_data["title"],
                    agency=grant_data["agency"],
                    description=grant_data["description"],
                    amount=grant_data["amount"],
                    deadline=grant_data["deadline"],
                    eligibility=grant_data["eligibility"],
                    url=grant_data["url"],
                    source=grant_data["source"],
                    sector_tags=json.dumps(grant_data["sector_tags"]),
                )
                db.session.add(g)
                db.session.commit()
                grant_obj = g
            else:
                grant_obj = existing

            for product in products:
                # Skip if already matched
                already = GrantMatch.query.filter_by(
                    grant_id=grant_obj.id, product_id=product.id
                ).first()
                if already:
                    continue

                score, reason = score_grant_for_product(grant_data, product, company)
                if score >= 30:
                    match = GrantMatch(
                        grant_id=grant_obj.id,
                        product_id=product.id,
                        match_score=score,
                        match_reason=reason,
                    )
                    db.session.add(match)
                    new_matches += 1

                    # Auto-apply if above threshold
                    if score >= settings.auto_apply_threshold:
                        app_ref = f"{grant_obj.source.split('.')[0].upper()}-{datetime.now().year}-AUTO-{grant_obj.id}{product.id}"
                        application = Application(
                            grant_id=grant_obj.id,
                            product_id=product.id,
                            application_ref=app_ref,
                            status="submitted",
                            auto_applied=True,
                            notes=f"Auto-applied. Match score: {score}%. Reason: {reason}"
                        )
                        db.session.add(application)
                        match.status = "applied"
                        log_activity(
                            f"Auto-applied to '{grant_obj.title}' for product '{product.name}' — Score: {score}%",
                            "success"
                        )

        db.session.commit()
        log_activity(f"Scan complete — {new_matches} new match(es) found", "info" if new_matches == 0 else "success")


# ── Scheduler ─────────────────────────────────────────────────────────────────

scheduler = BackgroundScheduler()

def start_scheduler():
    with app.app_context():
        settings = get_or_create_settings()
    scheduler.add_job(
        run_daily_scan,
        CronTrigger(hour=settings.scan_hour, minute=settings.scan_minute),
        id="daily_scan",
        replace_existing=True
    )
    scheduler.start()
    logger.info(f"Scheduler started — daily scan at {settings.scan_hour:02d}:{settings.scan_minute:02d}")


# ── API Routes ────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/stats")
def api_stats():
    total_scans = ActivityLog.query.filter(ActivityLog.message.like("%scan%")).count()
    active_matches = GrantMatch.query.filter_by(status="pending").count()
    applied = Application.query.filter(
        db.extract("month", Application.submitted_at) == datetime.now().month
    ).count()
    products = Product.query.filter_by(active=True).count()
    settings = get_or_create_settings()

    # Next scan calculation
    now = datetime.now()
    next_scan_h = settings.scan_hour
    next_scan_m = settings.scan_minute
    delta_h = next_scan_h - now.hour
    delta_m = next_scan_m - now.minute
    if delta_h < 0 or (delta_h == 0 and delta_m <= 0):
        delta_h += 24
    if delta_m < 0:
        delta_m += 60
        delta_h -= 1

    return jsonify({
        "total_scans": total_scans,
        "active_matches": active_matches,
        "applied_this_month": applied,
        "products": products,
        "next_scan": f"{max(delta_h,0)}h {delta_m}m"
    })


@app.route("/api/company", methods=["GET", "POST"])
def api_company():
    company = get_company()
    if request.method == "POST":
        data = request.json
        for field in ["name","incorporated_on","sector","entity_type","state","city",
                      "employees","turnover","description","cin","gst","dpiit","msme",
                      "pan","tan","startup_india_id","iec","bank_name","bank_account",
                      "ifsc","other_certs","email","phone","website"]:
            if field in data:
                setattr(company, field, data[field])
        company.updated_at = datetime.utcnow()
        db.session.commit()
        log_activity("Company profile updated", "info")
        return jsonify({"ok": True})
    return jsonify({c: getattr(company, c) for c in [
        "name","incorporated_on","sector","entity_type","state","city","employees",
        "turnover","description","cin","gst","dpiit","msme","pan","tan",
        "startup_india_id","iec","bank_name","bank_account","ifsc","other_certs",
        "email","phone","website"
    ]})


@app.route("/api/products", methods=["GET", "POST"])
def api_products():
    if request.method == "POST":
        data = request.json
        p = Product(
            name=data["name"],
            stage=data.get("stage"),
            description=data.get("description"),
            tech_area=data.get("tech_area"),
            target_sector=data.get("target_sector"),
            keywords=json.dumps(data.get("keywords", [])),
            funding_need=data.get("funding_need"),
            ip_status=data.get("ip_status"),
        )
        db.session.add(p)
        db.session.commit()
        log_activity(f"Product '{p.name}' added", "info")
        return jsonify({"ok": True, "id": p.id})
    products = Product.query.filter_by(active=True).order_by(Product.created_at.desc()).all()
    return jsonify([{
        "id": p.id, "name": p.name, "stage": p.stage,
        "description": p.description, "tech_area": p.tech_area,
        "target_sector": p.target_sector,
        "keywords": json.loads(p.keywords or "[]"),
        "funding_need": p.funding_need, "ip_status": p.ip_status,
        "created_at": p.created_at.strftime("%b %d, %Y")
    } for p in products])


@app.route("/api/products/<int:pid>", methods=["DELETE"])
def delete_product(pid):
    p = Product.query.get_or_404(pid)
    p.active = False
    db.session.commit()
    log_activity(f"Product '{p.name}' removed", "info")
    return jsonify({"ok": True})


@app.route("/api/grants")
def api_grants():
    matches = (GrantMatch.query
               .filter(GrantMatch.status.in_(["pending", "applied"]))
               .order_by(GrantMatch.match_score.desc()).all())
    result = []
    for m in matches:
        result.append({
            "match_id": m.id,
            "grant_id": m.grant_id,
            "product_id": m.product_id,
            "product_name": m.product.name,
            "grant_title": m.grant.title,
            "agency": m.grant.agency,
            "amount": m.grant.amount,
            "deadline": m.grant.deadline,
            "description": m.grant.description,
            "url": m.grant.url,
            "match_score": round(m.match_score),
            "match_reason": m.match_reason,
            "status": m.status,
        })
    return jsonify(result)


@app.route("/api/grants/<int:match_id>/apply", methods=["POST"])
def apply_grant(match_id):
    match = GrantMatch.query.get_or_404(match_id)
    if match.status == "applied":
        return jsonify({"ok": False, "error": "Already applied"})
    app_ref = f"{match.grant.source.split('.')[0].upper()}-{datetime.now().year}-MAN-{match.grant_id}{match.product_id}"
    application = Application(
        grant_id=match.grant_id,
        product_id=match.product_id,
        application_ref=app_ref,
        status="submitted",
        auto_applied=False,
        notes=f"Manually applied. Match score: {match.match_score:.0f}%"
    )
    db.session.add(application)
    match.status = "applied"
    db.session.commit()
    log_activity(f"Manually applied to '{match.grant.title}' for '{match.product.name}'", "success")
    return jsonify({"ok": True, "ref": app_ref})


@app.route("/api/grants/<int:match_id>/ignore", methods=["POST"])
def ignore_grant(match_id):
    match = GrantMatch.query.get_or_404(match_id)
    match.status = "ignored"
    db.session.commit()
    log_activity(f"Grant '{match.grant.title}' ignored", "warning")
    return jsonify({"ok": True})


@app.route("/api/applications")
def api_applications():
    apps = Application.query.order_by(Application.submitted_at.desc()).all()
    return jsonify([{
        "id": a.id,
        "grant_title": a.grant.title,
        "agency": a.grant.agency,
        "product_name": a.product.name,
        "application_ref": a.application_ref,
        "status": a.status,
        "submitted_at": a.submitted_at.strftime("%b %d, %Y"),
        "auto_applied": a.auto_applied,
        "notes": a.notes,
        "grant_url": a.grant.url,
    } for a in apps])


@app.route("/api/applications/<int:app_id>/status", methods=["POST"])
def update_application_status(app_id):
    a = Application.query.get_or_404(app_id)
    a.status = request.json.get("status", a.status)
    db.session.commit()
    return jsonify({"ok": True})


@app.route("/api/scan", methods=["POST"])
def trigger_scan():
    import threading
    t = threading.Thread(target=run_daily_scan)
    t.daemon = True
    t.start()
    return jsonify({"ok": True, "message": "Scan started in background"})


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    s = get_or_create_settings()
    if request.method == "POST":
        data = request.json
        if "scan_hour" in data: s.scan_hour = int(data["scan_hour"])
        if "scan_minute" in data: s.scan_minute = int(data["scan_minute"])
        if "scan_frequency" in data: s.scan_frequency = data["scan_frequency"]
        if "auto_apply_threshold" in data: s.auto_apply_threshold = int(data["auto_apply_threshold"])
        if "review_threshold" in data: s.review_threshold = int(data["review_threshold"])
        if "sources" in data: s.sources = json.dumps(data["sources"])
        if "notify_email" in data: s.notify_email = data["notify_email"]
        if "notify_whatsapp" in data: s.notify_whatsapp = data["notify_whatsapp"]
        if "apply_state_grants" in data: s.apply_state_grants = data["apply_state_grants"]
        s.updated_at = datetime.utcnow()
        db.session.commit()
        # Reschedule
        try:
            scheduler.reschedule_job("daily_scan", trigger=CronTrigger(hour=s.scan_hour, minute=s.scan_minute))
        except Exception:
            pass
        log_activity("Automation settings updated", "info")
        return jsonify({"ok": True})
    return jsonify({
        "scan_hour": s.scan_hour, "scan_minute": s.scan_minute,
        "scan_frequency": s.scan_frequency,
        "auto_apply_threshold": s.auto_apply_threshold,
        "review_threshold": s.review_threshold,
        "sources": json.loads(s.sources or "[]"),
        "notify_email": s.notify_email,
        "notify_whatsapp": s.notify_whatsapp,
        "apply_state_grants": s.apply_state_grants,
    })


@app.route("/api/logs")
def api_logs():
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(100).all()
    return jsonify([{
        "id": l.id,
        "level": l.level,
        "message": l.message,
        "created_at": l.created_at.strftime("%b %d, %H:%M")
    } for l in logs])


# ── Init ──────────────────────────────────────────────────────────────────────

with app.app_context():
    db.create_all()
    # Seed settings if needed
    if not AutomationSettings.query.first():
        db.session.add(AutomationSettings())
        db.session.commit()
    if not CompanyProfile.query.first():
        db.session.add(CompanyProfile())
        db.session.commit()

start_scheduler()

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)
