import csv
import io
import json
from datetime import date, datetime, timedelta
from flask import Blueprint, jsonify, redirect, render_template, request, send_file, url_for
from sqlalchemy import func
from .models import (
    CatalogItem,
    Contract,
    IntegrationLog,
    PriceHistory,
    PurchaseOrder,
    PurchaseRequest,
    Supplier,
    SupplierQuote,
    db,
)

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    overdue_orders = PurchaseOrder.query.filter(
        PurchaseOrder.expected_date < date.today(), PurchaseOrder.status != "delivered"
    ).all()
    return render_template("index.html", overdue=len(overdue_orders), overdue_orders=overdue_orders)


@bp.route("/demo/load", methods=["POST"])
def load_demo_data():
    clear_all_data()

    supplier_1 = Supplier(name="ООО ТехСнаб", email="sales@tehsnab.ru", phone="+7-900-111-22-33", reliability_score=92)
    supplier_2 = Supplier(name="ЗАО МеталлПоставка", email="offer@metal.ru", phone="+7-900-444-55-66", reliability_score=85)
    db.session.add_all([supplier_1, supplier_2])
    db.session.flush()

    db.session.add_all([
        Contract(supplier_id=supplier_1.id, number="TS-2026-01", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)),
        Contract(supplier_id=supplier_2.id, number="MP-2026-03", start_date=date(2026, 2, 1), end_date=date(2026, 12, 31)),
    ])

    item_1 = CatalogItem(sku="PUMP-100", name="Насос промышленный", unit="шт", price=52000, discount_percent=5, available_qty=12, status="active", supplier_id=supplier_1.id)
    item_2 = CatalogItem(sku="PIPE-220", name="Труба стальная 220", unit="м", price=3400, discount_percent=2, available_qty=420, status="active", supplier_id=supplier_2.id)
    db.session.add_all([item_1, item_2])
    db.session.flush()

    # динамика цен
    for days_back, p1, p2 in [(60, 50000, 3100), (30, 51000, 3200), (0, 52000, 3400)]:
        db.session.add(PriceHistory(item_id=item_1.id, price=p1, snapshot_date=date.today() - timedelta(days=days_back)))
        db.session.add(PriceHistory(item_id=item_2.id, price=p2, snapshot_date=date.today() - timedelta(days=days_back)))

    req_1 = PurchaseRequest(department="Производство", item_id=item_1.id, qty=2, needed_by=date.today() + timedelta(days=7), status="new")
    req_2 = PurchaseRequest(department="Ремонтный цех", item_id=item_2.id, qty=60, needed_by=date.today() + timedelta(days=4), status="new")
    db.session.add_all([req_1, req_2])
    db.session.flush()

    quote_1 = SupplierQuote(request_id=req_1.id, supplier_id=supplier_1.id, price=50000, lead_days=10)
    quote_2 = SupplierQuote(request_id=req_2.id, supplier_id=supplier_2.id, price=3300, lead_days=5)
    db.session.add_all([quote_1, quote_2])
    db.session.flush()

    db.session.add_all([
        PurchaseOrder(quote_id=quote_1.id, expected_date=date.today() + timedelta(days=10), status="ordered", quality_score=96),
        PurchaseOrder(quote_id=quote_2.id, expected_date=date.today() - timedelta(days=2), status="in_transit", quality_score=80),
    ])

    db.session.add(IntegrationLog(direction="in", system_name="1C", payload="{'event':'sync_catalog'}", result="ok"))
    db.session.commit()
    recalculate_supplier_reliability()
    return redirect(url_for("main.index"))


@bp.route("/demo/clear", methods=["POST"])
def clear_demo_data():
    clear_all_data()
    db.session.commit()
    return redirect(url_for("main.index"))


def clear_all_data():
    db.session.query(PurchaseOrder).delete()
    db.session.query(SupplierQuote).delete()
    db.session.query(PurchaseRequest).delete()
    db.session.query(PriceHistory).delete()
    db.session.query(CatalogItem).delete()
    db.session.query(Contract).delete()
    db.session.query(IntegrationLog).delete()
    db.session.query(Supplier).delete()


@bp.route("/suppliers", methods=["GET", "POST"])
def suppliers():
    if request.method == "POST":
        supplier = Supplier(
            name=request.form["name"],
            email=request.form.get("email"),
            phone=request.form.get("phone"),
            reliability_score=float(request.form.get("reliability_score", 100)),
        )
        db.session.add(supplier)
        db.session.commit()
        return redirect(url_for("main.suppliers"))
    return render_template("suppliers.html", suppliers=Supplier.query.all())


@bp.route("/contracts", methods=["POST"])
def add_contract():
    contract = Contract(
        supplier_id=int(request.form["supplier_id"]),
        number=request.form["number"],
        start_date=_parse_date(request.form.get("start_date")),
        end_date=_parse_date(request.form.get("end_date")),
    )
    db.session.add(contract)
    db.session.commit()
    return redirect(url_for("main.suppliers"))


@bp.route("/catalog", methods=["GET", "POST"])
def catalog():
    if request.method == "POST":
        item = CatalogItem(
            sku=request.form["sku"],
            name=request.form["name"],
            unit=request.form["unit"],
            price=float(request.form["price"]),
            discount_percent=float(request.form.get("discount_percent", 0)),
            available_qty=float(request.form.get("available_qty", 0)),
            status=request.form.get("status", "active"),
            supplier_id=int(request.form["supplier_id"]),
        )
        db.session.add(item)
        db.session.commit()
        db.session.add(PriceHistory(item_id=item.id, price=item.price, snapshot_date=date.today()))
        db.session.commit()
        return redirect(url_for("main.catalog"))

    supplier_id = request.args.get("supplier_id", type=int)
    status = request.args.get("status")
    max_price = request.args.get("max_price", type=float)

    query = CatalogItem.query
    if supplier_id:
        query = query.filter_by(supplier_id=supplier_id)
    if status:
        query = query.filter_by(status=status)
    if max_price is not None:
        query = query.filter(CatalogItem.price <= max_price)

    return render_template("catalog.html", items=query.all(), suppliers=Supplier.query.all())


@bp.route("/catalog/export")
def export_catalog():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["sku", "name", "unit", "price", "discount_percent", "available_qty", "status", "supplier_id"])
    for item in CatalogItem.query.all():
        writer.writerow([item.sku, item.name, item.unit, item.price, item.discount_percent, item.available_qty, item.status, item.supplier_id])
    mem = io.BytesIO(output.getvalue().encode("utf-8"))
    return send_file(mem, as_attachment=True, download_name="catalog.csv", mimetype="text/csv")


@bp.route("/analytics/export")
def export_analytics():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["supplier", "orders_count", "spend_total", "reliability_score"])
    rows = (
        db.session.query(Supplier.name, func.count(PurchaseOrder.id), func.sum(SupplierQuote.price), Supplier.reliability_score)
        .join(SupplierQuote, Supplier.id == SupplierQuote.supplier_id)
        .join(PurchaseOrder, PurchaseOrder.quote_id == SupplierQuote.id)
        .group_by(Supplier.id)
        .all()
    )
    for r in rows:
        writer.writerow([r[0], r[1], round(r[2] or 0, 2), round(r[3] or 0, 2)])
    mem = io.BytesIO(output.getvalue().encode("utf-8"))
    return send_file(mem, as_attachment=True, download_name="analytics_report.csv", mimetype="text/csv")


@bp.route("/catalog/import", methods=["POST"])
def import_catalog():
    file = request.files["file"]
    stream = io.StringIO(file.stream.read().decode("utf-8"))
    reader = csv.DictReader(stream)
    for row in reader:
        item = CatalogItem.query.filter_by(sku=row["sku"]).first() or CatalogItem(sku=row["sku"])
        item.name = row["name"]
        item.unit = row["unit"]
        item.price = float(row["price"])
        item.discount_percent = float(row.get("discount_percent", 0) or 0)
        item.available_qty = float(row.get("available_qty", 0) or 0)
        item.status = row.get("status", "active")
        item.supplier_id = int(row["supplier_id"])
        db.session.add(item)
        db.session.flush()
        db.session.add(PriceHistory(item_id=item.id, price=item.price, snapshot_date=date.today()))
    db.session.commit()
    return redirect(url_for("main.catalog"))


@bp.route("/requests", methods=["GET", "POST"])
def purchase_requests():
    if request.method == "POST":
        req = PurchaseRequest(
            department=request.form["department"],
            item_id=int(request.form["item_id"]),
            qty=float(request.form["qty"]),
            needed_by=_parse_date(request.form.get("needed_by")),
            status=request.form.get("status", "new"),
        )
        db.session.add(req)
        db.session.commit()
        return redirect(url_for("main.purchase_requests"))
    return render_template("requests.html", requests=PurchaseRequest.query.all(), items=CatalogItem.query.all())


@bp.route("/quotes", methods=["GET", "POST"])
def quotes():
    if request.method == "POST":
        quote = SupplierQuote(
            request_id=int(request.form["request_id"]),
            supplier_id=int(request.form["supplier_id"]),
            price=float(request.form["price"]),
            lead_days=int(request.form.get("lead_days", 0)),
        )
        db.session.add(quote)
        db.session.commit()
        return redirect(url_for("main.quotes"))
    return render_template("quotes.html", quotes=SupplierQuote.query.all(), requests=PurchaseRequest.query.all(), suppliers=Supplier.query.all())


@bp.route("/orders", methods=["GET", "POST"])
def orders():
    if request.method == "POST":
        order = PurchaseOrder(
            quote_id=int(request.form["quote_id"]),
            expected_date=_parse_date(request.form.get("expected_date")),
            delivered_date=_parse_date(request.form.get("delivered_date")),
            quality_score=float(request.form.get("quality_score", 100)),
            status=request.form.get("status", "ordered"),
        )
        db.session.add(order)
        db.session.commit()
        recalculate_supplier_reliability()
        return redirect(url_for("main.orders"))
    return render_template("orders.html", orders=PurchaseOrder.query.all(), quotes=SupplierQuote.query.all(), today=date.today())


@bp.route("/analytics")
def analytics():
    recalculate_supplier_reliability()
    by_supplier = (
        db.session.query(Supplier.name, func.count(PurchaseOrder.id), func.sum(SupplierQuote.price), func.avg(Supplier.reliability_score))
        .join(SupplierQuote, Supplier.id == SupplierQuote.supplier_id)
        .join(PurchaseOrder, PurchaseOrder.quote_id == SupplierQuote.id)
        .group_by(Supplier.name)
        .all()
    )

    # Динамика цен
    price_rows = (
        db.session.query(CatalogItem.sku, PriceHistory.snapshot_date, func.avg(PriceHistory.price))
        .join(PriceHistory, PriceHistory.item_id == CatalogItem.id)
        .group_by(CatalogItem.sku, PriceHistory.snapshot_date)
        .order_by(PriceHistory.snapshot_date)
        .all()
    )
    dates = sorted({r[1].isoformat() for r in price_rows})
    skus = sorted({r[0] for r in price_rows})
    price_map = {(r[0], r[1].isoformat()): float(r[2]) for r in price_rows}
    price_datasets = []
    for sku in skus:
        price_datasets.append({"label": sku, "data": [price_map.get((sku, d), None) for d in dates]})

    # KPI
    total_orders = PurchaseOrder.query.count()
    overdue_orders = PurchaseOrder.query.filter(PurchaseOrder.expected_date < date.today(), PurchaseOrder.status != "delivered").count()
    delivered_on_time = PurchaseOrder.query.filter(PurchaseOrder.status == "delivered", PurchaseOrder.delivered_date <= PurchaseOrder.expected_date).count()
    kpi = {
        "total_orders": total_orders,
        "overdue_orders": overdue_orders,
        "on_time_rate": round((delivered_on_time / total_orders) * 100, 2) if total_orders else 0,
    }

    bar_labels = [row[0] for row in by_supplier]
    bar_values = [float(row[2] or 0) for row in by_supplier]

    return render_template(
        "analytics.html",
        by_supplier=by_supplier,
        kpi=kpi,
        price_labels=json.dumps(dates),
        price_datasets=json.dumps(price_datasets),
        bar_labels=json.dumps(bar_labels),
        bar_values=json.dumps(bar_values),
    )


@bp.route("/integration/log", methods=["GET", "POST"])
def integration_log():
    if request.method == "POST":
        log = IntegrationLog(
            direction=request.form["direction"],
            system_name=request.form["system_name"],
            payload=request.form["payload"],
            result=request.form["result"],
        )
        db.session.add(log)
        db.session.commit()
        return redirect(url_for("main.integration_log"))
    return render_template("integration.html", logs=IntegrationLog.query.order_by(IntegrationLog.id.desc()).all())


@bp.route("/integration/file-import", methods=["POST"])
def integration_file_import():
    file = request.files["file"]
    payload = file.stream.read().decode("utf-8")
    db.session.add(IntegrationLog(direction="in", system_name="file_exchange", payload=payload[:2000], result="ok"))
    db.session.commit()
    return redirect(url_for("main.integration_log"))


@bp.route("/api/integration/exchange", methods=["POST"])
def integration_exchange_api():
    data = request.get_json(force=True)
    log = IntegrationLog(
        direction=data.get("direction", "in"),
        system_name=data.get("system_name", "1C"),
        payload=str(data),
        result="ok",
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({"status": "accepted", "id": log.id})


def recalculate_supplier_reliability():
    suppliers = Supplier.query.all()
    for supplier in suppliers:
        orders = (
            db.session.query(PurchaseOrder)
            .join(SupplierQuote, SupplierQuote.id == PurchaseOrder.quote_id)
            .filter(SupplierQuote.supplier_id == supplier.id)
            .all()
        )
        if not orders:
            supplier.reliability_score = 100
            continue
        on_time = sum(1 for o in orders if o.delivered_date and o.expected_date and o.delivered_date <= o.expected_date)
        on_time_rate = (on_time / len(orders)) * 100
        avg_quality = sum(o.quality_score or 100 for o in orders) / len(orders)
        supplier.reliability_score = round(on_time_rate * 0.6 + avg_quality * 0.4, 2)
    db.session.commit()


def _parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()
