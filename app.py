import os, json, re
import urllib.request, urllib.parse
from pypdf import PdfReader
from bs4 import BeautifulSoup
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DATA_FILE = "courses_nomade_v1.json"

STORE_DOMAINS = {
    "colruyt": ("collectandgo.be", "https://www.collectandgo." + "be/colruyt/fr/recherche?searchTerm="),
    "delhaize": ("delhaize.be", "https://www.delhaize." + "be/fr/search?q="),
    "bio-planet": ("bioplanet.be", "https://www.bioplanet." + "be/fr/recherche?searchTerm="),
    "bioplanet": ("bioplanet.be", "https://www.bioplanet." + "be/fr/recherche?searchTerm="),
    "albert heijn": ("ah.be", "https://www.ah." + "be/zoeken?query="),
    "aldi": ("aldi.be", "https://www.aldi." + "be/fr/recherche.html?query="),
    "lidl": ("lidl.be", "https://www.lidl." + "be/fr/q/search?q="),
    "intermarche": ("intermarche.com", "https://www.intermarche." + "com/recherche?q="),
    "intermarché": ("intermarche.com", "https://www.intermarche." + "com/recherche?q="),
    "carrefour": ("carrefour.fr", "https://www.carrefour." + "fr/s?q="),
    "leclerc": ("e.leclerc", "https://www.e." + "leclerc/recherche?q="),
    "auchan": ("auchan.fr", "https://www.auchan." + "fr/recherche?text="),
    "match": ("supermarchesmatch.fr", "https://www.supermarchesmatch." + "fr/fr/recherche?q="),
    "biocoop": ("biocoop.fr", "https://www.biocoop." + "fr/recherche?q="),
    "monoprix": ("monoprix.fr", "https://www.monoprix." + "fr/courses/recherche?q="),
    "casino": ("casino.fr", "https://www.casino." + "fr/recherche?q="),
    "systeme u": ("coursesu.com", "https://www.coursesu." + "com/recherche?q="),
    "super u": ("coursesu.com", "https://www.coursesu." + "com/recherche?q="),
    "hyper u": ("coursesu.com", "https://www.coursesu." + "com/recherche?q=")
}

DEFAULT_STORES = [
    {"id": "colruyt_cuesmes", "name": "Colruyt Cuesmes", "kw": "colruyt", "country": "BE", "domain": "collectandgo.be", "active": True},
    {"id": "delhaize_frameries", "name": "Delhaize Frameries", "kw": "delhaize", "country": "BE", "domain": "delhaize.be", "active": True},
    {"id": "bioplanet_mons", "name": "Bio-Planet Mons", "kw": "bioplanet", "country": "BE", "domain": "bioplanet.be", "active": True},
    {"id": "carrefour_be", "name": "Carrefour Frameries", "kw": "carrefour", "country": "BE", "domain": "carrefour.be", "active": True},
    {"id": "match_bavay", "name": "Match Bavay", "kw": "match", "country": "FR", "domain": "supermarchesmatch.fr", "active": True},
    {"id": "carrefour_bavay", "name": "Carrefour Bavay", "kw": "carrefour", "country": "FR", "domain": "carrefour.fr", "active": True},
    {"id": "leclerc_feignies", "name": "E.Leclerc Feignies", "kw": "leclerc", "country": "FR", "domain": "e.leclerc", "active": True},
    {"id": "biocoop_maubeuge", "name": "Biocoop Maubeuge", "kw": "biocoop", "country": "FR", "domain": "biocoop.fr", "active": True}
]

DEFAULT_FAVORITES = [
    {"label": "Coca-Cola", "kind": "liq"},
    {"label": "Eau Spa Reine", "kind": "liq"},
    {"label": "Lait demi-écrémé", "kind": "liq"},
    {"label": "Beurre Président", "kind": "sol"},
    {"label": "Pâtes Barilla", "kind": "sol"},
    {"label": "Nutella", "kind": "sol"}
]

def detect_kind(label):
    return "liq" if re.search(r'(coca|eau|spa|lait|jus|bière|vin|huile|savon|gel|dentifrice|shampoing|\b\d+\s?(l|cl|ml)\b)', label, re.I) else "sol"

def infer_store_meta(name, country="BE"):
    low = name.lower()
    for kw, (dom, _) in STORE_DOMAINS.items():
        if kw in low:
            if kw == "carrefour" and country == "BE": dom = "carrefour.be"
            if kw == "lidl" and country == "FR": dom = "lidl.fr"
            if kw == "aldi" and country == "FR": dom = "aldi.fr"
            return kw.replace(" ", "").replace("-", ""), dom
    first = re.sub(r'[^a-z0-9]', '', low.split()[0]) if low.split() else "store"
    return first, f"{first}.{country.lower()}"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            if "favorites" not in d: d["favorites"] = DEFAULT_FAVORITES
            if "location" not in d: d["location"] = "Frameries / Bavay (Maison)"
            for p in d.get("products", []):
                if "qty" not in p: p["qty"] = 1
            return d
    return {"location": "Frameries / Bavay (Maison)", "stores": DEFAULT_STORES, "products": [], "favorites": DEFAULT_FAVORITES}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
@app.route("/api/discover_stores", methods=["POST"])
def api_discover_stores():
    body = request.json or {}
    city = body.get("city", "").strip()
    lat, lon = body.get("lat"), body.get("lon")
    headers = {"User-Agent": "ComparateurCoursesNomade/2.0"}
    country_code, loc_label = "FR", city

    try:
        if city and (lat is None or lon is None):
            geo_url = "https://nominatim." + "openstreetmap.org/search?q=" + urllib.parse.quote(city) + "&format=json&addressdetails=1&limit=1"
            req = urllib.request.Request(geo_url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as r:
                res = json.loads(r.read().decode())
                if res:
                    lat, lon = float(res[0]["lat"]), float(res[0]["lon"])
                    country_code = (res[0].get("address", {}).get("country_code") or "FR").upper()
                    loc_label = res[0].get("display_name", city).split(",")[0]
        elif lat is not None and lon is not None:
            rev_url = f"https://nominatim." + f"openstreetmap.org/reverse?lat={lat}&lon={lon}&format=json&addressdetails=1"
            req = urllib.request.Request(rev_url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as r:
                addr = json.loads(r.read().decode()).get("address", {})
                country_code = (addr.get("country_code") or "FR").upper()
                loc_label = addr.get("city") or addr.get("town") or addr.get("village") or "Position GPS"

        if lat is None or lon is None:
            return jsonify({"error": "Ville introuvable"}), 400

        overpass_q = f'[out:json][timeout:12];(node["shop"="supermarket"](around:10000,{lat},{lon});way["shop"="supermarket"](around:10000,{lat},{lon}););out center 35;'
        ov_url = "https://overpass-api." + "de/api/interpreter?data=" + urllib.parse.quote(overpass_q)
        req_ov = urllib.request.Request(ov_url, headers=headers)
        with urllib.request.urlopen(req_ov, timeout=14) as r_ov:
            elements = json.loads(r_ov.read().decode()).get("elements", [])

        seen_chains, new_stores = set(), []
        for el in elements:
            tags = el.get("tags", {})
            raw_name = (tags.get("brand") or tags.get("name") or "").strip()
            if not raw_name or len(raw_name) < 3: continue
            town = (tags.get("addr:city") or loc_label).strip()
            kw, dom = infer_store_meta(raw_name, country_code)
            chain_key = f"{kw}_{town.lower()}"
            if chain_key in seen_chains: continue
            seen_chains.add(chain_key)
            full_name = raw_name if town.lower() in raw_name.lower() else f"{raw_name} {town}"
            sid = re.sub(r'[^a-z0-9_]', '', f"{kw}_{town.lower()}")[:28]
            new_stores.append({"id": sid, "name": full_name, "kw": kw, "country": country_code, "domain": dom, "active": len(new_stores) < 8})

        if not new_stores:
            return jsonify({"error": "Aucun supermarché trouvé ici"}), 404

        data = load_data()
        data["location"] = f"{loc_label} ({country_code})"
        data["stores"] = new_stores
        save_data(data)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/add_store", methods=["POST"])
def api_add_store():
    body = request.json or {}
    name = body.get("name", "").strip()
    country = (body.get("country") or "FR").upper()
    if not name: return jsonify(load_data())
    kw, dom = infer_store_meta(name, country)
    sid = re.sub(r'[^a-z0-9_]', '', name.lower().replace(" ", "_"))[:28]
    data = load_data()
    if not any(s["id"] == sid for s in data["stores"]):
        data["stores"].append({"id": sid, "name": name, "kw": kw, "country": country, "domain": dom, "active": True})
        save_data(data)
    return jsonify(data)
@app.route("/api/search_prices")
def api_search_prices():
    q = request.args.get("q", "").strip()
    domain = request.args.get("domain", "").strip()
    store_name = request.args.get("store", "").strip()
    country = request.args.get("country", "FR").strip().upper()
    if not q: return jsonify([])

    # Nettoie les codes tickets et poids pour chercher le vrai produit
    clean_q = re.sub(r'^[A-Z]?\s*\d{4,7}\s+', '', q, flags=re.I)
    clean_q = re.sub(r'\b(\d+\s?[x×*]\s?)?\d+(?:[.,]\d+)?\s*(kg|g|gr|l|ml|cl)\b', '', clean_q, flags=re.I).strip()
    query_str = f"site:{domain} {clean_q} prix" if domain else f"{store_name} {clean_q} prix"

    def parse_web_snippets(items):
        found = []
        for it in items:
            title = it.get("title", "")
            snippet = it.get("snippet", "") or it.get("description", "")
            full_txt = f"{title} {snippet}"
            # Extrait les prix en euros (ex: 2,49 € ou € 2.49)
            prices = re.findall(r'(?:€\s*)?(\d{1,3}[.,]\d{2})\s*€?', full_txt)
            valid_prices = [float(p.replace(",", ".")) for p in prices if 0.20 <= float(p.replace(",", ".")) <= 120.0]
            if not valid_prices: continue
            paid = valid_prices[0]
            clean_title = re.sub(r'\s*[-|•].*$', '', title).strip()[:55]
            if len(clean_title) < 4: continue
            found.append({
                "code": f"web_{abs(hash(clean_title))}",
                "title": clean_title,
                "qty_txt": full_txt,
                "paid": paid,
                "osm": store_name.lower(),
                "cc": country,
                "dt": "En ligne"
            })
        return found[:10]

    # 1. BRAVE SEARCH API (2000/mois)
    brave_key = os.environ.get("BRAVE_API_KEY")
    if brave_key:
        try:
            url = "https://search.brave." + "com/res/v1/web/search?q=" + urllib.parse.quote(query_str) + "&count=10"
            req = urllib.request.Request(url, headers={"X-Subscription-Token": brave_key, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=7) as r:
                res = json.loads(r.read().decode()).get("web", {}).get("results", [])
                parsed = parse_web_snippets(res)
                if parsed: return jsonify(parsed)
        except Exception:
            pass  # Quota épuisé ou erreur -> passe à l'API suivante

    # 2. GOOGLE CUSTOM SEARCH (100/jour)
    g_key, g_cx = os.environ.get("GOOGLE_API_KEY"), os.environ.get("GOOGLE_CX")
    if g_key and g_cx:
        try:
            url = "https://www.googleapis." + f"com/customsearch/v1?key={g_key}&cx={g_cx}&q=" + urllib.parse.quote(query_str) + "&num=10"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=7) as r:
                res = json.loads(r.read().decode()).get("items", [])
                parsed = parse_web_snippets(res)
                if parsed: return jsonify(parsed)
        except Exception:
            pass

    # 3. SERPER.DEV (2500 crédits)
    serper_key = os.environ.get("SERPER_API_KEY")
    if serper_key:
        try:
            url = "https://google." + "serper.dev/search"
            payload = json.dumps({"q": query_str, "gl": country.lower(), "hl": "fr", "num": 10}).encode()
            req = urllib.request.Request(url, data=payload, headers={"X-API-KEY": serper_key, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=7) as r:
                res = json.loads(r.read().decode()).get("organic", [])
                parsed = parse_web_snippets(res)
                if parsed: return jsonify(parsed)
        except Exception:
            pass

    # 4. SERPAPI (250/mois)
    serpapi_key = os.environ.get("SERPAPI_KEY")
    if serpapi_key:
        try:
            url = "https://serpapi." + f"com/search.json?q={urllib.parse.quote(query_str)}&api_key={serpapi_key}&num=10"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=7) as r:
                res = json.loads(r.read().decode()).get("organic_results", [])
                parsed = parse_web_snippets(res)
                if parsed: return jsonify(parsed)
        except Exception:
            pass

    return jsonify([])


@app.route("/api/import_pdf", methods=["POST"])
def api_import_pdf():
    sid = request.form.get("store_id", "colruyt_cuesmes")
    f = request.files.get("file")
    if not f: return jsonify({"error": "Aucun fichier"}), 400
    reader = PdfReader(f)
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    data = load_data()
    added_count = 0

    for line in full_text.splitlines():
        clean_line = line.strip()
        if ":" in clean_line or re.match(r'^(lu|ma|me|je|ve|sa|di)\b', clean_line, re.I): continue
        prices = re.findall(r'\b(\d+[.,]\d{2})\b', clean_line)
        if not prices: continue
        if re.search(r'(total|tva|btw|bancontact|maestro|visa|mastercard|rendu|remise|réduction|xtra|épargne|points|sous-total|a payer|payé|ouverture|fermeture)', clean_line, re.I): continue
        name_part = re.split(r'\s+(?:\d+\s+)?\d+[.,]\d{2}\b', clean_line)[0]
        name_part = re.sub(r'^[A-Z]?\s*\d{4,7}\s+', '', name_part, flags=re.I)
        name_part = re.sub(r'\s+\d{4,7}[A-Z]?\s*$', '', name_part, flags=re.I).strip()
        if len(name_part) < 4 or len(re.findall(r'[a-zA-ZÀ-ÿ]', name_part)) < 3: continue

        raw_name = re.sub(r'\s+', ' ', name_part).title()
        unit_paid = float(prices[0].replace(",", "."))
        if unit_paid <= 0.10 or unit_paid > 150: continue

        q_match = re.search(r'(\d+)\s?[x×*]\s?(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl)\b', raw_name, re.I)
        s_match = re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl)\b', raw_name, re.I)
        unit, factor, fmt = "pce", 1.0, "1 pce"
        if q_match:
            tot = int(q_match.group(1)) * float(q_match.group(2).replace(",", "."))
            u = q_match.group(3).lower()
            fmt = f"{q_match.group(1)}×{q_match.group(2)}{u}"
            factor = tot / 1000 if u in ("g", "gr", "ml") else (tot / 100 if u == "cl" else tot)
            unit = "kg" if u in ("g", "gr", "kg") else "L"
        elif s_match:
            val = float(s_match.group(1).replace(",", "."))
            u = s_match.group(2).lower()
            fmt = f"{s_match.group(1)}{u}"
            factor = val / 1000 if u in ("g", "gr", "ml") else (val / 100 if u == "cl" else val)
            unit = "kg" if u in ("g", "gr", "kg") else "L"

        unit_price = round(unit_paid / factor, 2) if factor > 0 else unit_paid
        target = next((p for p in data["products"] if raw_name.lower()[:12] in p["name"].lower() or p["name"].lower()[:12] in raw_name.lower()), None)
        if not target:
            new_id = max([p["id"] for p in data["products"]], default=100) + 1
            target = {"id": new_id, "name": raw_name, "kind": detect_kind(raw_name), "qty": 1, "results": {}}
            data["products"].append(target)

        target["results"][sid] = {"label": f"🧾 {fmt} • {unit_paid:.2f} €", "unit_price": unit_price, "paid": unit_paid, "unit": unit}
        added_count += 1

    save_data(data)
    return jsonify({"state": data, "added": added_count})
@app.route("/api/data")
def api_data(): return jsonify(load_data())

@app.route("/api/import_data", methods=["POST"])
def api_import_data():
    d = request.json; save_data(d); return jsonify(d)

@app.route("/api/add_product", methods=["POST"])
def api_add_product():
    data = load_data(); lbl = request.json.get("label", "").strip()
    kind = request.json.get("kind") or detect_kind(lbl)
    if request.json.get("save_fav") and not any(f["label"].lower() == lbl.lower() for f in data["favorites"]):
        data["favorites"].append({"label": lbl, "kind": kind})
    if lbl and not any(p["name"].lower() == lbl.lower() for p in data["products"]):
        new_id = max([p["id"] for p in data["products"]], default=100) + 1
        data["products"].append({"id": new_id, "name": lbl, "kind": kind, "qty": 1, "results": {}})
    save_data(data); return jsonify(data)

@app.route("/api/update_qty", methods=["POST"])
def api_update_qty():
    data = load_data(); pid = request.json.get("id"); delta = request.json.get("delta", 0)
    for p in data["products"]:
        if p["id"] == pid: p["qty"] = max(1, (p.get("qty", 1) + delta))
    save_data(data); return jsonify(data)

@app.route("/api/del_fav", methods=["POST"])
def api_del_fav():
    data = load_data(); idx = request.json.get("idx", -1)
    if 0 <= idx < len(data["favorites"]): data["favorites"].pop(idx)
    save_data(data); return jsonify(data)

@app.route("/api/del_prod", methods=["POST"])
def api_del_prod():
    data = load_data(); pid = request.json.get("id")
    data["products"] = [p for p in data["products"] if p["id"] != pid]
    save_data(data); return jsonify(data)

@app.route("/api/toggle_store", methods=["POST"])
def api_toggle_store():
    data = load_data(); sid = request.json.get("id")
    for s in data["stores"]:
        if s["id"] == sid: s["active"] = not s["active"]
    save_data(data); return jsonify(data)

@app.route("/api/apply_auto", methods=["POST"])
def api_apply_auto():
    data = load_data(); pid, updates = request.json.get("pid"), request.json.get("updates", {})
    for p in data["products"]:
        if p["id"] == pid:
            for sid, val in updates.items(): p["results"][sid] = val
    save_data(data); return jsonify(data)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Comparateur Nomade BE / FR</title>
<style>
body{font-family:system-ui,sans-serif;background:#f1f5f9;margin:0;padding:12px;color:#1e293b}
.card{background:#fff;border-radius:12px;padding:14px;box-shadow:0 2px 6px rgba(0,0,0,.06);margin-bottom:12px}
.top-bar{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
.btn{border:none;border-radius:8px;padding:8px 12px;font-weight:600;cursor:pointer;font-size:.85rem}
.btn-primary{background:#1d4ed8;color:#fff}.btn-success{background:#15803d;color:#fff}.btn-dark{background:#334155;color:#fff}.btn-warn{background:#d97706;color:#fff}
.fav-chip{display:inline-flex;align-items:center;gap:6px;background:#e2e8f0;padding:6px 10px;border-radius:20px;margin:4px;cursor:pointer;font-size:.82rem}
table{width:100%;border-collapse:collapse;font-size:.8rem}th,td{border:1px solid #e2e8f0;padding:7px 5px;text-align:center;vertical-align:top}
th{background:#f8fafc}.cell-box{cursor:pointer;border-radius:6px;padding:4px}.cell-box:hover{background:#f1f5f9}
.best{background:#dcfce7 !important;font-weight:700}.main-price{display:block;font-size:.98rem;font-weight:700;color:#0f172a;margin:2px 0}
.prod-label{display:block;font-size:.72rem;color:#475569}.badge{font-size:.65rem;padding:1px 5px;border-radius:4px;background:#fef08a;color:#854d0e}.badge-fr{background:#dbeafe;color:#1e40af}
.store-pill{display:inline-block;padding:5px 10px;border-radius:16px;margin:3px;cursor:pointer;font-size:.78rem;background:#dbeafe;color:#1e40af}.store-pill.off{background:#e2e8f0;color:#94a3b8;text-decoration:line-through}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);display:none;align-items:center;justify-content:center;z-index:50;padding:12px}
.modal{background:#fff;border-radius:14px;max-width:520px;width:100%;padding:18px;box-shadow:0 10px 25px rgba(0,0,0,.2);max-height:85vh;overflow-y:auto}
.opt-row{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:6px;background:#f8fafc}
.qty-box{display:inline-flex;align-items:center;gap:6px;background:#f1f5f9;padding:3px 7px;border-radius:8px;margin-top:4px}
.qty-btn{border:none;background:#cbd5e1;border-radius:5px;width:22px;height:22px;font-weight:700;cursor:pointer}
.plan-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin-top:10px}
.plan-card{border:1px solid #bbf7d0;background:#f0fdf4;border-radius:10px;padding:10px}
.saving-banner{background:linear-gradient(135deg,#15803d,#166534);color:#fff;padding:12px 16px;border-radius:10px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
</style>
</head>
<body>
<div class="card top-bar">
  <div>
    <strong>🛒 Comparateur Nomade BE / FR</strong>
    <div id="locBadge" style="font-size:.78rem;color:#15803d;font-weight:700;margin-top:2px">📍 Zone actuelle : Frameries / Bavay</div>
  </div>
  <div style="display:flex;gap:6px;flex-wrap:wrap">
    <button class="btn btn-dark" id="modeBtn" onclick="toggleMode()">📱 Vue Magasin (GSM)</button>
    <button class="btn btn-success" onclick="exportBackup()">💾 Sauver</button>
    <label class="btn btn-primary" style="margin:0">📂 Charger<input type="file" accept=".json" style="display:none" onchange="importBackup(event)"></label>
    <button class="btn btn-primary" onclick="openPdfModal()">🧾 Ticket PDF</button>
    <button class="btn btn-warn" onclick="compareAllAuto()">⚡ Comparer tout</button>
  </div>
</div>

<!-- BARRE NOMADE : CHANGER DE VILLE OU GPS -->
<div class="card" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:#eff6ff">
  <strong style="font-size:.85rem;color:#1e40af">🌍 Vacances / Déplacement :</strong>
  <input id="cityInput" placeholder="Ex: Boulogne-sur-Mer, Toulon, Anvers..." style="flex:1;min-width:190px;padding:7px;border:1px solid #bfdbfe;border-radius:8px" onkeypress="if(event.key==='Enter')searchCity()">
  <button class="btn btn-primary" onclick="searchCity()">🔍 Trouver magasins</button>
  <button class="btn btn-dark" onclick="useGps()">📡 Autour de moi (GPS)</button>
</div>

<div id="planSummary" class="card" style="display:none"></div>

<div class="card">
  <div style="margin-bottom:6px"><strong>⭐ Favoris rapides :</strong></div>
  <div id="favList"></div>
  <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap">
    <input id="prodInput" placeholder="Ajouter un produit (ex: Yaourt Activia, Huile d'olive...)" style="flex:1;padding:8px;border:1px solid #cbd5e1;border-radius:8px" onkeypress="if(event.key==='Enter')addDirect()">
    <button class="btn btn-primary" onclick="addDirect()">➕ Ajouter</button>
  </div>
  <div id="status" style="margin-top:8px;font-size:.82rem;color:#1d4ed8;font-weight:600">💡 Importez votre ticket PDF ou ajoutez vos produits, puis cliquez sur ⚡ Comparer tout !</div>
</div>

<div id="pcView" class="card" style="overflow-x:auto"><table id="compTable"></table></div>
<div id="gsmView" style="display:none"></div>

<div class="card">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:6px">
    <strong>🏪 Magasins de la zone (cliquez pour activer/masquer) :</strong>
    <div style="display:flex;gap:4px">
      <input id="newStoreName" placeholder="Ajouter un magasin..." style="padding:5px 8px;border:1px solid #cbd5e1;border-radius:6px;font-size:.8rem">
      <select id="newStoreCountry" style="padding:5px;border:1px solid #cbd5e1;border-radius:6px;font-size:.8rem"><option value="FR">FR</option><option value="BE">BE</option></select>
      <button class="btn btn-success" style="padding:5px 10px;font-size:.8rem" onclick="addCustomStore()">+ Magasin</button>
    </div>
  </div>
  <div id="storeBar"></div>
</div>

<div class="modal-bg" id="modalBg" onclick="if(event.target===this)closeModal()">
  <div class="modal">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <strong id="mTitle" style="font-size:1rem"></strong>
      <button class="btn" style="background:#e2e8f0;padding:4px 9px" onclick="closeModal()">✕</button>
    </div>
    <div id="mBody"></div>
  </div>
</div>
<script>
let state={location:"",stores:[],products:[],favorites:[]},isGsm=false,checkedItems={},cachePrices={},refStoreId="",minGainThreshold=0;

async function loadState(){
  const r=await fetch("/api/data");
  state=await r.json();
  if(!refStoreId && state.stores.length) refStoreId=state.stores[0].id;
  render();
}
function toggleMode(){isGsm=!isGsm;document.getElementById("pcView").style.display=isGsm?"none":"block";document.getElementById("gsmView").style.display=isGsm?"block":"none";document.getElementById("modeBtn").textContent=isGsm?"💻 Vue Tableau (PC)":"📱 Vue Magasin (GSM)";render();}
function exportBackup(){const b=new Blob([JSON.stringify(state,null,2)],{type:"application/json"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="mes_courses_nomade.json";a.click();}
async function importBackup(e){const f=e.target.files[0];if(!f)return;const r=await fetch("/api/import_data",{method:"POST",headers:{"Content-Type":"application/json"},body:await f.text()});state=await r.json();render();}
async function addFav(i){const item=state.favorites[i];const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:item.label,kind:item.kind})});state=await r.json();render();}
async function addDirect(){const l=document.getElementById("prodInput").value.trim();if(!l)return;const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:l,save_fav:true})});state=await r.json();document.getElementById("prodInput").value="";render();}
async function delFav(e,i){e.stopPropagation();const r=await fetch("/api/del_fav",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({idx:i})});state=await r.json();render();}
async function delProd(id){const r=await fetch("/api/del_prod",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});state=await r.json();render();}
async function toggleStore(id){const r=await fetch("/api/toggle_store",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});state=await r.json();render();}
async function changeQty(id,delta){const r=await fetch("/api/update_qty",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id,delta})});state=await r.json();render();}
function closeModal(){document.getElementById("modalBg").style.display="none";}

async function searchCity(){
  const city=document.getElementById("cityInput").value.trim();
  if(!city)return;
  document.getElementById("status").textContent=`⏳ Recherche des supermarchés autour de ${city}...`;
  const r=await fetch("/api/discover_stores",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({city})});
  const res=await r.json();
  if(res.error){alert("❌ "+res.error);return;}
  state=res;
  refStoreId=state.stores[0]?.id||"";
  document.getElementById("status").textContent=`✅ Magasins chargés pour ${state.location} !`;
  render();
}

function useGps(){
  if(!navigator.geolocation){alert("GPS non supporté sur cet appareil.");return;}
  document.getElementById("status").textContent="📡 Localisation GPS en cours...";
  navigator.geolocation.getCurrentPosition(async pos=>{
    const r=await fetch("/api/discover_stores",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({lat:pos.coords.latitude,lon:pos.coords.longitude})});
    const res=await r.json();
    if(res.error){alert("❌ "+res.error);return;}
    state=res;
    refStoreId=state.stores[0]?.id||"";
    document.getElementById("status").textContent=`✅ Magasins détectés autour de votre position (${state.location}) !`;
    render();
  },()=>alert("Impossible d'obtenir votre position GPS."));
}

async function addCustomStore(){
  const name=document.getElementById("newStoreName").value.trim();
  const country=document.getElementById("newStoreCountry").value;
  if(!name)return;
  const r=await fetch("/api/add_store",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,country})});
  state=await r.json();
  document.getElementById("newStoreName").value="";
  render();
}

function parseQtyClient(txt){
  let mp=txt.match(/(\d+)\s?[x×*]\s?(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl)\b/i);
  if(mp){
    let tot=parseInt(mp[1])*parseFloat(mp[2].replace(",",".")),u=mp[3].toLowerCase(),lbl=`${mp[1]}×${mp[2]}${mp[3]}`;
    if(u==="g"||u==="gr")return{f:tot/1000,u:"kg",lbl};
    if(u==="kg")return{f:tot,u:"kg",lbl};
    if(u==="ml")return{f:tot/1000,u:"L",lbl};
    if(u==="cl")return{f:tot/100,u:"L",lbl};
    if(u==="l")return{f:tot,u:"L",lbl};
  }
  let m=txt.match(/(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl)\b/i);
  if(!m)return null;
  let val=parseFloat(m[1].replace(",",".")),u=m[2].toLowerCase(),lbl=`${m[1]} ${m[2]}`;
  if(u==="g"||u==="gr")return{f:val/1000,u:"kg",lbl};
  if(u==="kg")return{f:val,u:"kg",lbl};
  if(u==="ml")return{f:val/1000,u:"L",lbl};
  if(u==="cl")return{f:val/100,u:"L",lbl};
  if(u==="l")return{f:val,u:"L",lbl};
  return null;
}

async function fetchLiveOffers(prodName){
  if(cachePrices[prodName])return cachePrices[prodName];
  let offers=[];
  try{
    const r=await fetch("/api/search_prices?q="+encodeURIComponent(prodName));
    const raw=await r.json();
    raw.forEach(it=>{
      const qInfo=parseQtyClient(it.qty_txt);
      if(qInfo){
        const up=+(it.paid/qInfo.f).toFixed(2);
        if(up>=0.15 && up<=120) offers.push({...it,fmt:qInfo.lbl,f:qInfo.f,u:qInfo.u,up});
      }else{
        offers.push({...it,fmt:"1 pce",f:1,u:"pce",up:it.paid});
      }
    });
  }catch(e){}
  cachePrices[prodName]=offers;
  return offers;
}
function getDriveSearchUrl(store, prodName){
  const cleanQ=prodName.replace(/^[A-Z]?\s*\d{4,7}\s+/i,"").replace(/\b(\d+\s?[x×*]\s?)?\d+(?:[.,]\d+)?\s*(kg|g|gr|l|ml|cl)\b/gi,"").replace(/\s+/g," ").trim();
  const q=encodeURIComponent(cleanQ||prodName);
  const dom=(store.domain||"").toLowerCase();
  if(dom.includes("collectandgo")) return "https://www.collectandgo."+"be/colruyt/fr/recherche?searchTerm="+q;
  if(dom.includes("bioplanet")) return "https://www.bioplanet."+"be/fr/recherche?searchTerm="+q;
  if(dom.includes("delhaize")) return "https://www.delhaize."+"be/fr/search?q="+q;
  if(dom.includes("carrefour.be")) return "https://www.carrefour."+"be/fr/search?q="+q;
  if(dom.includes("carrefour.fr")) return "https://www.carrefour."+"fr/s?q="+q;
  if(dom.includes("leclerc")) return "https://www.e."+"leclerc/recherche?q="+q;
  if(dom.includes("auchan")) return "https://www.auchan."+"fr/recherche?text="+q;
  if(dom.includes("match")) return "https://www.supermarchesmatch."+"fr/fr/recherche?q="+q;
  if(dom.includes("coursesu")) return "https://www.coursesu."+"com/recherche?q="+q;
  if(dom.includes("intermarche")) return "https://www.intermarche."+"com/recherche?q="+q;
  if(dom.includes("ah.")) return "https://www.ah."+"be/zoeken?query="+q;
  return "https://www.google."+"fr/search?q="+encodeURIComponent(store.name+" "+cleanQ+" prix");
}

async function openStoreFormats(pid,sid){
  const p=state.products.find(x=>x.id===pid);
  const s=state.stores.find(x=>x.id===sid);
  document.getElementById("mTitle").textContent=`${s.name} — "${p.name}"`;
  document.getElementById("mBody").innerHTML=`<div style="padding:14px;text-align:center;color:#475569">⏳ Recherche des prix et équivalents...</div>`;
  document.getElementById("modalBg").style.display="flex";

  const driveUrl=getDriveSearchUrl(s,p.name);
  const offers=await fetchLiveOffers(p.name);
  const kwClean=(s.kw||"").replace(/-/g,"");
  const storeOffers=offers.filter(o=>(!o.cc||o.cc===s.country)&&o.osm.includes(kwClean));
  const pool=storeOffers.length?storeOffers:offers.filter(o=>!o.cc||o.cc===s.country);

  const byKey={};
  pool.forEach(o=>{const k=`${o.code}_${o.fmt}`;if(!byKey[k]||o.dt>byKey[k].dt)byKey[k]=o;});
  let list=Object.values(byKey).sort((a,b)=>a.up-b.up).slice(0,10);

  let html=`<div style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;background:#f8fafc;padding:8px 10px;border-radius:8px;border:1px solid #e2e8f0">
    <span style="font-size:.8rem;color:#334155">Vérifier en direct :</span>
    <a href="${driveUrl}" target="_blank" rel="noopener" class="btn btn-dark" style="text-decoration:none;font-size:.78rem;padding:5px 10px">🔎 Ouvrir ${s.name}</a>
  </div>
  <div style="background:#eff6ff;padding:10px;border-radius:8px;border:1px solid #bfdbfe;margin-bottom:12px">
    <div style="font-size:.82rem;font-weight:700;color:#1e40af;margin-bottom:6px">📌 Saisir un prix vérifié chez ${s.name} :</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
      <input id="manFmt" placeholder="Format (ex: 500g, 1.5L)" style="width:140px;padding:6px;border:1px solid #cbd5e1;border-radius:6px">
      <input id="manPaid" type="number" step="0.01" placeholder="Prix € (ex: 2.49)" style="width:110px;padding:6px;border:1px solid #cbd5e1;border-radius:6px">
      <button class="btn btn-primary" onclick="saveManualPrice(${pid},'${sid}')">Enregistrer</button>
    </div>
  </div>`;

  if(list.length){
    const tag=storeOffers.length?`✅ Prix relevés chez ${s.name} :`:`ℹ️ Équivalents relevés en ${s.country} :`;
    html+=`<div style="font-size:.8rem;font-weight:600;color:#15803d;margin-bottom:6px">${tag}</div>`;
    html+=list.map(o=>`<div class="opt-row"><div><b>${o.title}</b> (${o.fmt})<br><span style="font-size:.72rem;color:#64748b">${o.paid.toFixed(2)} € • ${o.osm||s.country} (${o.dt})</span></div><div style="display:flex;align-items:center;gap:8px"><b style="color:#15803d">${o.up.toFixed(2)} €/${o.u}</b><button class="btn btn-success" style="padding:5px 10px;font-size:.78rem" onclick="applyRealPrice(${pid},'${sid}','${o.title.replace(/'/g,"")}','${o.fmt}',${o.paid},${o.up},'${o.u}')">Choisir</button></div></div>`).join("");
  }else{
    html+=`<div style="padding:10px;background:#f8fafc;border-radius:8px;font-size:.82rem;color:#64748b">Aucun ticket trouvé automatiquement. Cliquez sur <b>🔎 Ouvrir ${s.name}</b> ci-dessus pour noter le prix exact.</div>`;
  }
  document.getElementById("mBody").innerHTML=html;
}

async function saveManualPrice(pid,sid){
  const fmt=document.getElementById("manFmt").value.trim()||"1 pce";
  const paid=parseFloat(document.getElementById("manPaid").value);
  if(!paid||paid<=0)return;
  const q=parseQtyClient(fmt);
  const up=q?+(paid/q.f).toFixed(2):paid;
  const unit=q?q.u:"pce";
  closeModal();
  let updates={};
  updates[sid]={label:`📌 ${fmt} • ${paid.toFixed(2)} €`,unit_price:up,paid:paid,unit};
  const r=await fetch("/api/apply_auto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid,updates})});
  state=await r.json();render();
}

async function applyRealPrice(pid,sid,title,fmt,paid,up,unit){
  closeModal();
  const shortTitle=title.length>30?title.slice(0,28)+"…":title;
  let updates={};
  updates[sid]={label:`✅ <b>${shortTitle}</b><br>${fmt} • ${paid.toFixed(2)} €`,unit_price:up,paid:paid,unit};
  const r=await fetch("/api/apply_auto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid,updates})});
  state=await r.json();render();
}

async function compareAllAuto(){
  if(!state.products.length)return;
  const stDiv=document.getElementById("status");
  const act=state.stores.filter(s=>s.active);
  let foundTotal=0;
  for(let i=0;i<state.products.length;i++){
    const p=state.products[i];
    stDiv.textContent=`⏳ Recherche produit exact & équivalents (${i+1}/${state.products.length}) : ${p.name}...`;
    const offers=await fetchLiveOffers(p.name);
    if(!offers.length)continue;
    let updates={};
    act.forEach(st=>{
      const ex=p.results[st.id];
      if(ex && (ex.label.includes("🧾")||ex.label.includes("📌")))return;
      const kwClean=(st.kw||"").replace(/-/g,"");
      const matches=offers.filter(o=>(!o.cc||o.cc===st.country)&&o.osm.includes(kwClean));
      if(matches.length){
        const best=matches.sort((a,b)=>b.dt.localeCompare(a.dt))[0];
        const shortTitle=best.title.length>30?best.title.slice(0,28)+"…":best.title;
        updates[st.id]={label:`✅ <b>${shortTitle}</b><br>${best.fmt} • ${best.paid.toFixed(2)} €`,unit_price:best.up,paid:best.paid,unit:best.u};
        foundTotal++;
      }
    });
    if(Object.keys(updates).length){
      const r=await fetch("/api/apply_auto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid:p.id,updates})});
      state=await r.json();render();
    }
  }
  stDiv.textContent=`✅ Comparaison terminée ! ${foundTotal} produits exacts ou équivalents trouvés.`;
}
function openPdfModal(){
  document.getElementById("mTitle").textContent="🧾 Importer un ticket de caisse (PDF)";
  const opts=state.stores.map(s=>`<option value="${s.id}">${s.name} (${s.country})</option>`).join("");
  document.getElementById("mBody").innerHTML=`<div style="font-size:.85rem;margin-bottom:10px">Magasin du ticket :</div><select id="pdfStore" style="width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:10px">${opts}</select><input type="file" id="pdfFile" accept=".pdf" style="margin-bottom:12px;display:block"><button class="btn btn-success" onclick="uploadPdf()">Importer</button>`;
  document.getElementById("modalBg").style.display="flex";
}

async function uploadPdf(){
  const f=document.getElementById("pdfFile").files[0];
  if(!f)return;
  const fd=new FormData();
  fd.append("file",f);
  fd.append("store_id",document.getElementById("pdfStore").value);
  document.getElementById("mBody").innerHTML=`<div style="padding:14px">⏳ Lecture du ticket PDF...</div>`;
  try{
    const r=await fetch("/api/import_pdf",{method:"POST",body:fd});
    const res=await r.json();
    closeModal();
    if(res.state){state=res.state;render();alert(`✅ ${res.added} article(s) importé(s) !`);}
  }catch(e){closeModal();alert("Erreur lors de la lecture du PDF.");}
}

function computeShoppingPlan(act){
  const plan={};
  act.forEach(s=>plan[s.id]={store:s,items:[],totalPaid:0,refTotal:0,totalUnits:0});
  let grandPaid=0,grandRef=0,countedProducts=0;
  if(!act.some(s=>s.id===refStoreId) && act.length) refStoreId=act[0].id;

  state.products.forEach(p=>{
    const qty=p.qty||1;
    const hasWeightUnit=act.some(s=>p.results[s.id]?.unit_price>0 && p.results[s.id]?.unit!=="pce");
    let bestStore=null,bestUnit=Infinity,bestPaid=0;
    act.forEach(s=>{
      const r=p.results[s.id];
      if(r && r.unit_price>0 && (!hasWeightUnit||r.unit!=="pce") && r.unit_price<bestUnit){
        bestUnit=r.unit_price;bestStore=s;bestPaid=r.paid||r.unit_price;
      }
    });
    if(!bestStore)return;
    const refRes=p.results[refStoreId];
    const refPaid=(refRes && refRes.paid>0)?refRes.paid:bestPaid;
    const lineBest=bestPaid*qty,lineRef=refPaid*qty;
    if(bestStore.id!==refStoreId && (lineRef-lineBest)<minGainThreshold && refRes && refRes.unit_price>0){
      bestStore=act.find(s=>s.id===refStoreId)||bestStore;bestPaid=refPaid;
    }
    const finalLine=bestPaid*qty;
    plan[bestStore.id].items.push({p,qty,unitPaid:bestPaid,lineTotal:finalLine});
    plan[bestStore.id].totalPaid+=finalLine;
    plan[bestStore.id].refTotal+=lineRef;
    plan[bestStore.id].totalUnits+=qty;
    grandPaid+=finalLine;grandRef+=lineRef;countedProducts++;
  });
  const activeStops=Object.values(plan).filter(x=>x.items.length>0).sort((a,b)=>(b.refTotal-b.totalPaid)-(a.refTotal-a.totalPaid));
  return{activeStops,grandPaid,grandRef,totalSaving:Math.max(0,grandRef-grandPaid),countedProducts};
}

function render(){
  document.getElementById("locBadge").textContent=`📍 Zone actuelle : ${state.location||"Frameries / Bavay"}`;
  document.getElementById("favList").innerHTML=state.favorites.map((f,i)=>`<span class="fav-chip" onclick="addFav(${i})">+ ${f.label} <b onclick="delFav(event,${i})" style="opacity:.6">×</b></span>`).join("");
  document.getElementById("storeBar").innerHTML=state.stores.map(s=>`<span class="store-pill ${s.active?"":"off"}" onclick="toggleStore('${s.id}')">${s.name}</span>`).join("");
  const act=state.stores.filter(s=>s.active);
  const {activeStops,grandPaid,grandRef,totalSaving,countedProducts}=computeShoppingPlan(act);

  const planDiv=document.getElementById("planSummary");
  if(countedProducts>0){
    planDiv.style.display="block";
    const refOptions=act.map(s=>`<option value="${s.id}" ${s.id===refStoreId?"selected":""}>${s.name}</option>`).join("");
    const refName=(act.find(s=>s.id===refStoreId)||{name:"Référence"}).name;
    planDiv.innerHTML=`
      <div class="saving-banner">
        <div>
          <div style="font-size:.82rem;opacity:.9">💰 Économie totale estimée vs <b>${refName}</b></div>
          <div style="font-size:1.35rem;font-weight:800">-${totalSaving.toFixed(2)} € <span style="font-size:.85rem;font-weight:400">(Panier : ${grandPaid.toFixed(2)} € au lieu de ${grandRef.toFixed(2)} €)</span></div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:.8rem">
          <label>Comparer vs : <select onchange="refStoreId=this.value;render()" style="padding:4px;border-radius:6px;border:none">${refOptions}</select></label>
          <label>Seuil min : <select onchange="minGainThreshold=parseFloat(this.value);render()" style="padding:4px;border-radius:6px;border:none">
            <option value="0" ${minGainThreshold===0?"selected":""}>0 €</option>
            <option value="0.5" ${minGainThreshold===0.5?"selected":""}>0,50 €</option>
            <option value="1" ${minGainThreshold===1?"selected":""}>1,00 €</option>
            <option value="2" ${minGainThreshold===2?"selected":""}>2,00 €</option>
          </select></label>
        </div>
      </div>
      <div class="plan-grid">${activeStops.map(st=>{
        const sav=Math.max(0,st.refTotal-st.totalPaid);
        return `<div class="plan-card"><div style="display:flex;justify-content:space-between"><strong>${st.store.country==="FR"?"🇫🇷":"🇧🇪"} ${st.store.name}</strong><span style="background:#15803d;color:#fff;padding:2px 7px;border-radius:12px;font-size:.75rem;font-weight:700">${st.totalUnits} art.</span></div><div style="font-size:.85rem;margin-top:6px">À payer : <b>${st.totalPaid.toFixed(2)} €</b></div><div style="font-size:.82rem;color:#15803d;font-weight:700">${st.store.id===refStoreId?"Magasin de référence":`Gain : -${sav.toFixed(2)} €`}</div></div>`;
      }).join("")}</div>`;
  }else{planDiv.style.display="none";}

  if(isGsm){
    let html="";
    activeStops.forEach(st=>{
      const sav=Math.max(0,st.refTotal-st.totalPaid);
      html+=`<div class="card"><div style="display:flex;justify-content:space-between;border-bottom:2px solid #e2e8f0;padding-bottom:6px;margin-bottom:6px"><strong>🏪 ${st.store.name} (${st.totalUnits} art.)</strong><span style="color:#15803d;font-weight:700">${st.totalPaid.toFixed(2)} € ${sav>0?`(-${sav.toFixed(2)} €)`:""}</span></div>`+st.items.map(({p,qty,lineTotal})=>`<div style="padding:7px 0;border-bottom:1px solid #f1f5f9"><label style="display:flex;align-items:center;gap:8px"><input type="checkbox" style="width:18px;height:18px" ${checkedItems[p.id]?"checked":""} onchange="checkedItems[${p.id}]=this.checked;render()"> <span><b>${qty}×</b> ${p.name} — <b>${lineTotal.toFixed(2)} €</b></span></label></div>`).join("")+`</div>`;
    });
    document.getElementById("gsmView").innerHTML=html||`<div class="card">Ajoutez des produits et lancez la comparaison en vue PC.</div>`;
    return;
  }

  let th=`<tr><th>Produit & Qté</th>`+act.map(s=>`<th><span class="badge ${s.country==="FR"?"badge-fr":""}">${s.country}</span><br>${s.name}</th>`).join("")+`<th></th></tr>`;
  let rows=state.products.map(p=>{
    const qty=p.qty||1;
    const hasWeightUnit=act.some(s=>p.results[s.id]?.unit_price>0 && p.results[s.id]?.unit!=="pce");
    const vals=act.map(s=>p.results[s.id]).filter(r=>r?.unit_price>0 && (!hasWeightUnit||r?.unit!=="pce")).map(r=>r.unit_price);
    const minU=vals.length?Math.min(...vals):0;
    const cells=act.map(s=>{
      const ex=p.results[s.id],isB=(ex&&ex.unit_price>0&&(!hasWeightUnit||ex.unit!=="pce")&&ex.unit_price===minU);
      const lineCost=ex&&ex.paid>0?`<span style="display:block;font-size:.72rem;color:#15803d;font-weight:600">Total (${qty}×) : ${(ex.paid*qty).toFixed(2)} €</span>`:"";
      const inner=ex?(ex.unit_price>0?`<span class="prod-label">${ex.label}</span><span class="main-price">${ex.unit_price.toFixed(2)} €/${ex.unit}</span>${lineCost}`:`<span style="color:#94a3b8;font-size:.72rem">${ex.label}</span>`):`<span style="color:#1d4ed8;font-size:.75rem">🔍 Voir / Saisir</span>`;
      return `<td class="${isB?"best":""}" onclick="openStoreFormats(${p.id},'${s.id}')"><div class="cell-box">${inner}</div></td>`;
    }).join("");
    return `<tr><td><b>${p.name}</b><br><div class="qty-box"><button class="qty-btn" onclick="changeQty(${p.id},-1)">-</button><b>${qty}</b><button class="qty-btn" onclick="changeQty(${p.id},1)">+</button></div></td>${cells}<td><button class="btn" style="background:#dc2626;color:#fff;padding:4px 8px" onclick="delProd(${p.id})">×</button></td></tr>`;
  }).join("");
  document.getElementById("compTable").innerHTML=th+(rows||`<tr><td colspan="${act.length+2}" style="padding:20px;color:#64748b">Importez un ticket PDF ou cliquez sur un favori ci-dessus.</td></tr>`);
}
loadState();
</script>
</body>
</html>
"""

@app.route("/")
def index(): return render_template_string(HTML_PAGE)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
