"""Catalogue seed — the StatWise product line. Deploy URLs are filled in via /admin/products."""
from .models import Product

SEED = [
    # --- client-facing dashboards (revised to the StatWise standard) ---
    ("market-ai-assistant", "Market AI Assistant", "Live market terminal with TradingView feed, technical gauge, volume profile, Fibonacci and an AI read", "Markets", 10),
    ("delivery-risk-dashboard", "Delivery Risk Dashboard", "Predict late-delivery risk from supply-chain order data with an ML pipeline and per-order scores", "Supply chain", 20),
    ("delivery-dynamics-dashboard", "Delivery Dynamics Dashboard", "Delivery performance analytics: KPIs, trends and ML predictions on shipping data", "Supply chain", 30),
    ("customer-churn-dashboard", "Customer Churn Dashboard", "Score churn probability per customer, with driver analysis and an AI assistant", "Customers", 40),
    ("supply-chain-control-tower", "Supply Chain Control Tower", "Orders, suppliers, stockout risk and demand forecasts in one control tower", "Supply chain", 50),
    ("demand-forecasting-bi-dashboard", "Demand Forecasting BI Dashboard", "SKU-level demand forecasts feeding a full BI funnel", "Forecasting", 60),
    # --- productized portfolio ---
    ("predictive-maintenance", "Predictive Maintenance", "Sensor-based machine failure prediction with next-day risk and 10-day early warning", "Industrial", 70),
    ("financial-dashboard-pro", "Financial Dashboard Pro", "IFRS-style finance dashboard: KPIs, waterfalls, scenario simulator", "Finance", 80),
    ("procurement-analytics", "Procurement Analytics", "PO spend, supplier performance and fill-rate analytics", "Supply chain", 90),
    ("gold-price-forecast", "Gold Price Forecast", "Directional model and recursive forecasts for gold prices", "Markets", 100),
    ("restaurant-tipping", "Restaurant Tipping Analyzer", "Bill and tipping behaviour analytics for hospitality", "Hospitality", 110),
    ("clinical-cdisc-ai-agent", "Clinical / CDISC AI Agent", "ADaM datasets with automated statistical analyses and a SOP-grounded AI agent", "Clinical", 120),
]


def seed(db):
    for slug, name, tagline, cat, order in SEED:
        if db.session.scalar(db.select(Product).filter_by(slug=slug)):
            continue
        db.session.add(Product(slug=slug, name=name, tagline=tagline, category=cat, sort_order=order))
    db.session.commit()
