"""Historical product sales and receipt totals without join multiplication."""
import db

from .common import rows, currency


def generate(conn, period, limit=5, category=None):
    """One category only when `category` is given; every product otherwise."""
    filter_sql = " AND p.category = ?" if category else ""
    params = (*period.bounds, category) if category else period.bounds
    products = rows(conn, f"""SELECT p.id, p.name, p.category, p.is_active,
        COALESCE(s.units, 0) AS units, COALESCE(s.gross, 0) AS gross
        FROM products p LEFT JOIN (
            SELECT i.product_id, SUM(i.quantity) AS units, SUM(i.line_total) AS gross
            FROM purchase_items i JOIN purchases r ON r.id = i.purchase_id
            WHERE r.created_at >= ? AND r.created_at < ? GROUP BY i.product_id
        ) s ON s.product_id = p.id
        WHERE (p.is_active = 1 OR s.product_id IS NOT NULL){filter_sql}
        ORDER BY units DESC, p.name, p.id""", params)
    daily = {day: {"date": day, "total": 0, "orders": 0} for day in period.days}
    if category:
        # Within one category a receipt total means nothing (it can hold other
        # categories too), so the day's figure is what this category sold:
        # item sales before points discounts and tax.
        lines = rows(conn, """SELECT r.id, r.created_at, SUM(i.line_total) AS amount
            FROM purchase_items i JOIN purchases r ON r.id = i.purchase_id
            JOIN products p ON p.id = i.product_id
            WHERE r.created_at >= ? AND r.created_at < ? AND p.category = ?
            GROUP BY r.id ORDER BY r.created_at, r.id""", (*period.bounds, category))
        for line in lines:
            entry = daily[period.local_day(line["created_at"])]
            entry["total"] += line["amount"]
            entry["orders"] += 1
        gross = sum(line["amount"] for line in lines)
        totals = {"subtotal": currency(gross), "points_discount": 0.0, "gst": 0.0, "qst": 0.0,
                  "total": currency(gross), "net_sales": currency(gross)}
        orders = len(lines)
    else:
        receipts = rows(conn, "SELECT id, subtotal, points_discount, gst, qst, total, created_at FROM purchases WHERE created_at >= ? AND created_at < ? ORDER BY created_at, id", period.bounds)
        for receipt in receipts:
            entry = daily[period.local_day(receipt["created_at"])]
            entry["total"] += receipt["total"]
            entry["orders"] += 1
        totals = {key: currency(sum(r[key] for r in receipts)) for key in ("subtotal", "points_discount", "gst", "qst", "total")}
        totals["net_sales"] = currency(totals["subtotal"] - totals["points_discount"])
        orders = len(receipts)
    for entry in daily.values():
        entry["total"] = currency(entry["total"])
    return {"products": products, "top": products[:limit],
            "bottom": sorted(products, key=lambda p: (p["units"], p["name"], p["id"]))[:limit],
            "daily": list(daily.values()), "totals": totals, "orders": orders,
            "units": sum(p["units"] for p in products), "category": category,
            "categories": sorted(db.CATEGORIES)}
