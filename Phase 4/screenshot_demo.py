"""Run Phase 4 on a laptop with Refrigerator 1 and the MSP01 sensor showing live
readings, for taking screenshots when the hardware is not plugged in.

The readings are generated here, not measured: this is for pictures of the
interface, not for results. Stop it with Ctrl+C.

    py screenshot_demo.py                   (room temperature, uses smartstore.db, port 5003)
    py screenshot_demo.py --fridge-temp 4   (a cold refrigerator instead)
    py screenshot_demo.py --fan-hardware    (also hides the "simulated" fan label)
    py screenshot_demo.py --db demo.db --port 5005

The self-checkout already holds one Kit Kat when you open it: use --cart to put
something else there ("--cart coca --cart chips"), or --no-cart for an empty one.
Emptying the cart in the browser keeps it empty; http://127.0.0.1:5003/demo/cart
fills it again.
"""
import argparse
import os
import random
import threading
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--db", default="smartstore.db", help="database file to use")
parser.add_argument("--port", type=int, default=5003)
parser.add_argument("--fan-hardware", action="store_true",
                    help="show the fan as real hardware instead of 'simulated'")
parser.add_argument("--fridge-temp", type=float, default=21.0,
                    help="roughly what Refrigerator 1 should read (default 21, room temperature)")
parser.add_argument("--cart", action="append", default=None, metavar="NAME",
                    help="product to put in the self-checkout (default: Kit Kat); repeat for more")
parser.add_argument("--no-cart", action="store_true", help="start with an empty self-checkout")
args = parser.parse_args()

# No real scanning or MQTT: this script feeds the readings itself.
os.environ.update(DATABASE_PATH=os.path.abspath(args.db), MSP01_SIMULATE="0", MSP01_BLE="0",
                  RFID_SIMULATE=os.environ.get("RFID_SIMULATE", "1"))

from flask import redirect, request             # noqa: E402
from app import create_app                      # noqa: E402
import cart                                     # noqa: E402
import db                                       # noqa: E402
import sensors                                  # noqa: E402
from sensors import minew_msp01                 # noqa: E402
from monitoring import motor_control            # noqa: E402

app = create_app({"DATABASE_PATH": os.path.abspath(args.db)}, start_services=False)
monitor = app.extensions["monitor"]

if args.fan_hardware:
    motor_control.HARDWARE_MODE = "lgpio"

# Keep Refrigerator 1 inside its limit so the page says "Normal" and no alert email
# is attempted. The original limit is put back when the script stops.
with app.app_context():
    original_limit = monitor.get_threshold(1)
    demo_limit = max(original_limit, round(args.fridge_temp + 4))
    if demo_limit != original_limit:
        monitor.set_threshold(1, demo_limit)

DEMO_CART = args.cart or ["kit kat"]


@app.before_request
def fill_cart_once():
    """The first time this browser opens the self-checkout, the products are
    already in it - no scan needed for the screenshot."""
    if args.no_cart or cart.session.get("demo_cart_done"):
        return
    if request.path in ("/cart", "/api/cart"):
        cart.session["demo_cart_done"] = True
        if not cart.get_cart():
            add_to_cart(DEMO_CART)


@app.get("/demo/cart")
def demo_cart():
    """Put products in this browser's self-checkout, the way a scan would."""
    if request.args.get("clear"):
        for key in ("shopping_cart", "checkout_key", "rfid_cart_tags", "rfid_seen",
                    "rfid_unknown", "points_to_redeem", "points_owner"):
            cart.session.pop(key, None)
        return redirect("/cart")
    add_to_cart(request.args.getlist("name") or DEMO_CART)
    return redirect("/cart")


def new_epc():
    """An EPC-96 code in the shape the CF600 reports: the usual Monza prefix
    (E2 80 11 60 60 00) followed by a serial, 24 hexadecimal characters in all."""
    while True:
        epc = "E28011606000" + "".join(random.choice("0123456789ABCDEF") for _ in range(12))
        if not db.find_by_epcs([epc]) and not db.find_sold_tags([epc]):
            return epc


def add_to_cart(wanted):
    """Add each named product to this session's cart, as an RFID scan would."""
    epcs, missing = [], []
    for name in wanted:
        product = next((p for p in db.get_inventory() if name.lower() in p["name"].lower()), None)
        if product is None:
            missing.append(name)
            continue
        tag = next((t for t in db.get_product_tags(product["id"]) if t["sold_purchase_id"] is None), None)
        if tag is None:
            # No tag in stock: register one that looks like a real label, so the
            # tag lists and receipts read the way a genuine scan would.
            epc = new_epc()
            db.receive_stock(product["id"], 1, epcs=[epc])
            print(f"[demo] Registered tag {epc} for {product['name']}; it sells and removes like any other.")
        else:
            epc = tag["epc"]
        epcs.append(epc)
    if epcs:
        # The same call the "Scan RFID" button makes, so the session ends up
        # exactly as it would after a real scan (tags tracked, quantities from tags).
        cart.add_epcs_to_cart(epcs, manual=True)
        print(f"[demo] Scanned: {', '.join(epcs)}")
    if missing:
        print(f"[demo] No product matched: {', '.join(missing)}")


# The sensor page reads this to describe the Bluetooth link.
minew_msp01.STATE.update(mode="ble", scanning=True, error="", address_filter="c3:00:00:45:5d:a6")


def readings():
    """Plausible values, kept inside the alert limits so nothing emails anyone."""
    while True:
        with app.app_context():
            monitor.handle_reading(1, round(random.uniform(args.fridge_temp - 0.5, args.fridge_temp + 0.5), 1),
                                   round(random.uniform(44, 52)))
            sensors.record_reading({
                "temperature": round(random.uniform(20.8, 23.2), 1),
                "humidity": round(random.uniform(40, 48)),
                "light": random.randint(180, 320),
                "motion": 1 if random.random() < 0.25 else 0,
            }, source="ble")
        minew_msp01.STATE.update(last_advert=time.monotonic(), last_any_advert=time.monotonic(),
                                 adverts=minew_msp01.STATE["adverts"] + 1)
        time.sleep(2)


threading.Thread(target=readings, daemon=True).start()
print(f"Refrigerator 1 (about {args.fridge_temp:g}C) and the MSP01 sensor will look live "
      f"on http://127.0.0.1:{args.port}")
if not args.no_cart:
    print(f"The self-checkout starts with: {', '.join(DEMO_CART)}")
print("Readings are generated by this script - they are not measurements.")
try:
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)
finally:
    with app.app_context():
        if demo_limit != original_limit:
            monitor.set_threshold(1, original_limit)
            print(f"Put the Refrigerator 1 limit back to {original_limit:g}C.")
