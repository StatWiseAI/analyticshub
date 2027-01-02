"""Catalogue seed — the StatWise product line, classified by the 4 core services."""
from .models import Product

# The 4 core StatWise service lines.
SERVICES = [
    ("dsbi", "Data Science & Business Intelligence",
     "Dashboards, KPIs, forecasting and reporting that turn operational data into decisions."),
    ("aiagent", "AI Agent Engineering",
     "Grounded agents — retrieval over your own SOPs, tool use, consent and rate limits by design."),
    ("appauto", "AI Applications & Intelligent Automation",
     "Interactive applications that automate prediction, scoring and monitoring end to end."),
    ("research", "Research & Advanced Analytics",
     "Statistical rigor: experimental design, survival analysis, multiplicity control, defensible inference."),
]

SERVICE_NAMES = {k: n for k, n, _ in SERVICES}

# slug, name, tagline, category, sort, services
SEED = [
    ("market-ai-assistant", "Market AI Assistant",
     "Live TradingView price, 1-minute to all-history windows, volume profile, Fibonacci, trade plan, dual-provider AI read",
     "Markets", 10, "dsbi,aiagent,appauto"),
    ("delivery-risk-dashboard", "Delivery Risk Dashboard",
     "Predict late-delivery risk per order with an ML pipeline and per-order risk scores",
     "Supply chain", 20, "dsbi,appauto"),
    ("delivery-dynamics-dashboard", "Delivery Dynamics Dashboard",
     "Delivery performance analytics: KPIs, trends and ML predictions on shipping data",
     "Supply chain", 30, "dsbi,appauto"),
    ("customer-churn-dashboard", "Customer Churn Dashboard",
     "Churn probability per customer, driver analysis and an AI assistant that explains the why",
     "Customers", 40, "dsbi,aiagent,appauto"),
    ("supply-chain-control-tower", "Supply Chain Control Tower",
     "Orders, suppliers, stockout risk and demand forecasts in one control tower",
     "Supply chain", 50, "dsbi,appauto"),
    ("demand-forecasting-bi-dashboard", "Demand Forecasting BI Dashboard",
     "SKU-level demand forecasts feeding a full BI funnel",
     "Forecasting", 60, "dsbi"),
    ("predictive-maintenance", "Predictive Maintenance",
     "Machine-failure prediction with next-day risk and 10-day early warning",
     "Industrial", 70, "dsbi,appauto,research"),
    ("financial-dashboard-pro", "Financial Dashboard Pro",
     "IFRS-style finance dashboard: KPIs, waterfalls, scenario simulator",
     "Finance", 80, "dsbi"),
    ("procurement-analytics", "Procurement Analytics",
     "PO spend, supplier performance and fill-rate analytics",
     "Supply chain", 90, "dsbi"),
    ("gold-price-forecast", "Gold Price Forecast",
     "Directional model and recursive forecasts for gold prices",
     "Markets", 100, "dsbi,research"),
    ("restaurant-tipping", "Restaurant Tipping Analyzer",
     "Bill and tipping behaviour analytics for hospitality",
     "Hospitality", 110, "dsbi"),
    ("clinical-cdisc-ai-agent", "Clinical / CDISC AI Agent",
     "ADaM datasets, Kaplan-Meier and Cox regression, an AI agent grounded in your SOPs",
     "Clinical", 120, "research,aiagent"),
]


def _migrate(db):
    """Add the services column to databases created before this change (no wipe needed)."""
    from sqlalchemy import inspect, text
    cols = [c["name"] for c in inspect(db.engine).get_columns("products")]
    if "services" not in cols:
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE products ADD COLUMN services VARCHAR(200) DEFAULT ''"))
            conn.execute(text("UPDATE products SET services='' WHERE services IS NULL"))


def seed(db):
    _migrate(db)
    for slug, name, tagline, cat, order, services in SEED:
        p = db.session.scalar(db.select(Product).filter_by(slug=slug))
        if p is None:
            db.session.add(Product(slug=slug, name=name, tagline=tagline, category=cat,
                                   sort_order=order, services=services))
        elif not p.services:  # backfill pre-existing rows
            p.services = services
    db.session.commit()
