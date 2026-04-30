from datetime import date
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    reliability_score = db.Column(db.Float, default=100.0)


class Contract(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=False)
    number = db.Column(db.String(60), nullable=False)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)


class CatalogItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(60), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    price = db.Column(db.Float, nullable=False)
    discount_percent = db.Column(db.Float, default=0)
    available_qty = db.Column(db.Float, default=0)
    status = db.Column(db.String(30), default="active")
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=False)


class PriceHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("catalog_item.id"), nullable=False)
    price = db.Column(db.Float, nullable=False)
    snapshot_date = db.Column(db.Date, default=date.today)


class PurchaseRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    department = db.Column(db.String(120), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("catalog_item.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    needed_by = db.Column(db.Date)
    status = db.Column(db.String(30), default="new")


class SupplierQuote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("purchase_request.id"), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=False)
    price = db.Column(db.Float, nullable=False)
    lead_days = db.Column(db.Integer, default=0)


class PurchaseOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey("supplier_quote.id"), nullable=False)
    order_date = db.Column(db.Date, default=date.today)
    expected_date = db.Column(db.Date)
    delivered_date = db.Column(db.Date)
    quality_score = db.Column(db.Float, default=100.0)
    status = db.Column(db.String(30), default="ordered")


class IntegrationLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    direction = db.Column(db.String(20), nullable=False)
    system_name = db.Column(db.String(80), nullable=False)
    payload = db.Column(db.Text, nullable=False)
    result = db.Column(db.String(30), nullable=False)
    created_at = db.Column(db.Date, default=date.today)
