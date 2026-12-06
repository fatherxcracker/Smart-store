"use strict";

async function loadSensor() {
    try {
        const response = await fetch("/sensors/api/latest", { credentials: "same-origin", cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        renderSensor(data, "s");
        setText("motion-count", data.motion ? data.motion_last_24h : "--");
        showLink(data.link);
    } catch (error) { console.error("Sensor:", error); }
}

// Say how the readings are arriving (Bluetooth scan, simulator, MQTT or API), so a
// gap shows its reason instead of only "Offline".
let lastLink = null;

function linkSentence(link) {
    const fr = document.documentElement.lang === "fr";
    const seconds = link.seconds_since_advert;
    const texts = {
        error: () => fr ? `Erreur Bluetooth : ${link.error}` : `Bluetooth error: ${link.error}`,
        filtered: () => fr
            ? `Un autre capteur Minew émet, mais aucun ne correspond à MINEW_DEVICE_ADDRESS (${link.address_filter}).`
            : `Another Minew sensor is advertising, but none matches MINEW_DEVICE_ADDRESS (${link.address_filter}).`,
        waiting: () => fr
            ? "Balayage en cours - aucune émission reçue. Vérifiez que le capteur est allumé et à portée."
            : "Scanning - no advertisement received yet. Check that the sensor is powered and in range.",
        ok: () => fr ? `Balayage en cours - dernière émission il y a ${seconds} s.`
                     : `Scanning - last advertisement ${seconds} s ago.`,
        quiet: () => fr ? `Balayage en cours - aucune émission depuis ${seconds} s ; le balayage redémarre tout seul.`
                        : `Scanning - no advertisement for ${seconds} s; the scan restarts automatically.`,
        simulator: () => fr ? "Relevés simulés (MSP01_SIMULATE=1). Aucun capteur Bluetooth n'est lu."
                            : "Simulated readings (MSP01_SIMULATE=1). No Bluetooth sensor is being read.",
        off: () => fr ? "Le balayage Bluetooth est désactivé (MSP01_BLE=0). Les relevés peuvent arriver par MQTT ou par l'API."
                      : "Bluetooth scanning is off (MSP01_BLE=0). Readings can still arrive over MQTT or the ingest API.",
        "mqtt-or-api": () => fr ? "Les relevés arrivent par MQTT ou par l'API." : "Readings arrive over MQTT or the ingest API.",
    };
    return (texts[link.state] || (() => link.message || ""))();
}

function showLink(link) {
    if (link) lastLink = link;
    if (!lastLink) return;
    const fr = document.documentElement.lang === "fr";
    const labels = fr
        ? { ble: "Balayage Bluetooth", simulator: "Simulateur", "mqtt-or-api": "MQTT / API", off: "Bluetooth désactivé" }
        : { ble: "Bluetooth scan", simulator: "Simulator", "mqtt-or-api": "MQTT / API", off: "Bluetooth off" };
    setText("s-link", labels[lastLink.mode] || "");
    setText("s-link-note", linkSentence(lastLink));
    const note = document.getElementById("s-link-note");
    if (note) note.className = lastLink.error || lastLink.seconds_since_advert > 60 ? "note warn" : "note";
}

document.addEventListener("smartstore-language", () => showLink());

// The sensor reports about once a second, so hours of history are thousands of
// points (the chart looked like a barcode). Average them into ~60 time buckets.
const CHART_POINTS = 60;

function smooth(rows, field, hours) {
    const bucketMs = Math.max(60000, hours * 3600000 / CHART_POINTS);  // at least 1 minute
    const buckets = new Map();
    for (const row of rows) {
        if (row[field] === null || row[field] === undefined) continue;
        const time = Date.parse(row.recorded_at.replace(" ", "T") + "Z");
        const key = Math.floor(time / bucketMs);
        const bucket = buckets.get(key) || { recorded_at: row.recorded_at, sum: 0, count: 0 };
        bucket.sum += Number(row[field]);
        bucket.count += 1;
        buckets.set(key, bucket);
    }
    return [...buckets.values()].map(b => ({
        recorded_at: b.recorded_at,
        [field]: Math.round(b.sum / b.count * 100) / 100,
    }));
}

async function loadHistory() {
    try {
        const hours = $("range").value;
        const response = await fetch(`/sensors/api/history?hours=${hours}`, { credentials: "same-origin", cache: "no-store" });
        if (!response.ok) throw new Error();
        const rows = await response.json();
        window.setChart($("c-temp"), smooth(rows, "temperature", hours));
        window.setChart($("c-hum"), smooth(rows, "humidity", hours));
        window.setChart($("c-light"), smooth(rows, "light", hours));
        const body = $("motion-rows");
        body.replaceChildren();
        const motion = rows.filter(r => r.motion === 1).slice(-10).reverse();
        if (!motion.length) {
            const tr = el("tr");
            const message = rows.some(r => r.motion !== null) ? "No motion in this period." : "No motion readings in this period.";
            const td = el("td", "", message);
            td.colSpan = 2;
            tr.append(td);
            body.append(tr);
        }
        for (const r of motion) {
            const tr = el("tr");
            tr.append(el("td", "", new Date(r.recorded_at.replace(" ", "T") + "Z").toLocaleString()), el("td", "", "Motion detected"));
            body.append(tr);
        }
    } catch (error) { console.error("History:", error); }
}

$("range").addEventListener("change", event => {
    const hours = event.target.value;
    const current = new URL(location.href);
    current.searchParams.set("hours", hours);
    history.replaceState(history.state, "", current);
    for (const link of document.querySelectorAll(".report-views a")) {
        const target = new URL(link.href);
        target.searchParams.set("hours", hours);
        link.href = target.href;
    }
    loadHistory();
});
// ---------------------------------------------------------------- alert limits
async function loadLimits() {
    const box = document.getElementById("sensor-limits");
    if (!box) return;
    try {
        const limits = await (await fetch("/sensors/api/thresholds", { credentials: "same-origin" })).json();
        for (const row of box.querySelectorAll(".limit-row")) {
            const rule = limits[row.dataset.reading];
            if (!rule) continue;
            row.querySelector("[data-enabled]").checked = !!rule.enabled;
            row.querySelector("[data-direction]").value = rule.direction;
            row.querySelector("[data-limit]").value = rule.limit;
        }
    } catch (error) { console.error("Limits:", error); }
    try {
        const who = await (await fetch("/monitoring/api/alert-recipient", { credentials: "same-origin" })).json();
        setText("sensorRecipient", who.to || "nobody (set ALERT_RECIPIENT_EMAIL in .env)");
    } catch (error) { /* the fridge page shows the same thing */ }
}

async function saveLimit(row) {
    const fr = document.documentElement.lang === "fr";
    const body = {
        reading: row.dataset.reading,
        direction: row.querySelector("[data-direction]").value,
        limit: parseFloat(row.querySelector("[data-limit]").value),
        enabled: row.querySelector("[data-enabled]").checked,
    };
    if (Number.isNaN(body.limit)) {
        setText("limits-message", fr ? "Entrez d'abord une limite." : "Enter a limit first.");
        return;
    }
    const response = await fetch("/sensors/api/thresholds", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const result = await response.json().catch(() => ({}));
    if (response.ok) {
        setText("limits-message", fr ? `Limite enregistrée pour : ${body.reading}.` : `Saved the ${body.reading} limit.`);
    } else {
        setText("limits-message", result.message || (fr ? "Échec de l'enregistrement." : "Could not save that limit."));
    }
}

document.querySelectorAll("#sensor-limits [data-save]").forEach(button => {
    button.addEventListener("click", () => saveLimit(button.closest(".limit-row")));
});

loadLimits();
loadSensor(); loadHistory();
setInterval(loadSensor, 5000);
setInterval(loadHistory, 30000);
