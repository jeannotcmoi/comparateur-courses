from flask import Flask, request, jsonify, render_template_string
import requests
import urllib.parse
import http.client
import re
import json
import os

app = Flask(__name__)
DATA_FILE = "courses_render_v2.json"

DEFAULT_STORES = [
    {"id": "colruyt_cuesmes", "name": "Colruyt Cuesmes", "brand_kw": "Colruyt", "country": "BE", "domain": "collectandgo.be", "search_url": "https://collectandgo.be", "active": True},
    {"id": "delhaize_frameries", "name": "Delhaize Frameries", "brand_kw": "Delhaize", "country": "BE", "domain": "delhaize.be", "search_url": "https://delhaize.be", "active": True},
    {"id": "bioplanet_mons", "name": "Bio-Planet Mons", "brand_kw": "Bio-Planet", "country": "BE", "domain": "bioplanet.be", "search_url": "https://bioplanet.be", "active": True},
    {"id": "carrefour_be", "name": "Carrefour Frameries", "brand_kw": "Carrefour Belgique", "country": "BE", "domain": "carrefour.be", "search_url": "https://carrefour.be", "active": True},
    {"id": "intermarche_be", "name": "Intermarché Frameries", "brand_kw": "Intermarché Belgique", "country": "BE", "domain": "intermarche.be", "search_url": "https://intermarche.be", "active": True},
    {"id": "match_bavay", "name": "Match Bavay", "brand_kw": "Supermarché Match", "country": "FR", "domain": "supermarchesmatch.fr", "search_url": "https://supermarchesmatch.fr", "active": True},
    {"id": "carrefour_bavay", "name": "Carrefour Bavay", "brand_kw": "Carrefour France", "country": "FR", "domain": "carrefour.fr", "search_url": "https://carrefour.fr", "active": True},
    {"id": "leclerc_feignies", "name": "E.Leclerc Feignies", "brand_kw": "E.Leclerc", "country": "FR", "domain": "e.leclerc", "search_url": "https://e.leclerc", "active": True},
    {"id": "biocoop_maubeuge", "name": "Biocoop Maubeuge", "brand_kw": "Biocoop", "country": "FR", "domain": "biocoop.fr", "search_url": "https://biocoop.fr", "active": True}
]

DEFAULT_FAVORITES = [
    {"label": "Président La Motte Beurre (250g)", "factor": 0.25, "unit": "kg"},
    {"label": "Lait demi-écrémé (1L)", "factor": 1.0, "unit": "L"},
    {"label": "Spa Reine (1.5L)", "factor": 1.5, "unit": "L"},
    {"label": "Coca-Cola Original (1L)", "factor": 1.0, "unit": "L"},
    {"label": "Carottes bio (1kg)", "factor": 1.0, "unit": "kg"},
    {"label": "Pommes de terre (2.5kg)", "factor": 2.5, "unit": "kg"},
    {"label": "Pâtes Spaghetti Barilla (500g)", "factor": 0.5, "unit": "kg"},
    {"label": "Huile d'olive vierge extra (1L)", "factor": 1.0, "unit": "L"},
    {"label": "Café moulu Douwe Egberts (250g)", "factor": 0.25, "unit": "kg"},
    {"label": "Chips Lay's Pepper & Salt (200g)", "factor": 0.2, "unit": "kg"},
    {"label": "Sensodyne Repair & Protect (75ml)", "factor": 0.075, "unit": "L"},
    {"label": "Papier toilette (12 rouleaux)", "factor": 1.0, "unit": "pièce"}
]

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            if "favorites" not in d:
                d["favorites"] = DEFAULT_FAVORITES
            return d
    return {"stores": DEFAULT_STORES, "products": [], "favorites": DEFAULT_FAVORITES}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def parse_quantity_to_kg_or_l(qty_str, full_name=""):
    combined = f"{qty_str} {full_name}"
    # 1. Détecter d'abord les conditionnements multiples (ex: "6 x 1,5 L", "6x1.5L", "4 x 250g", "2x75ml")
    m_pack = re.search(r'(\d+)\s?[x×*]\s?(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', combined, re.IGNORECASE)
    if m_pack:
        count = int(m_pack.group(1))
        val = float(m_pack.group(2).replace(",", "."))
        u = m_pack.group(3).lower()
        total = count * val
        pack_txt = f"Vendu par {count} × {val:g} {m_pack.group(3)}"
        if u in ["g", "gr"] and total > 0: return total / 1000.0, "kg", pack_txt
        if u == "kg" and total > 0: return total, "kg", pack_txt
        if u == "ml" and total > 0: return total / 1000.0, "L", pack_txt
        if u == "cl" and total > 0: return total / 100.0, "L", pack_txt
        if u in ["l", "litre", "litres"] and total > 0: return total, "L", pack_txt

    # 2. Détecter un conditionnement simple (ex: "1,5 L", "250 g", "75 ml")
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', combined, re.IGNORECASE)
    if not m:
        return 1.0, "pièce", "Vendu à l'unité"
    val = float(m.group(1).replace(",", "."))
    u = m.group(2).lower()
    single_txt = f"Vendu en {val:g} {m.group(2)}"
    if u in ["g", "gr"] and val > 0: return val / 1000.0, "kg", single_txt
    if u == "kg" and val > 0: return val, "kg", single_txt
    if u == "ml" and val > 0: return val / 1000.0, "L", single_txt
    if u == "cl" and val > 0: return val / 100.0, "L", single_txt
    if u in ["l", "litre", "litres"] and val > 0: return val, "L", single_txt
    return 1.0, "pièce", "Vendu à l'unité"

def extract_price_from_web(query, store, factor, unit):
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    if not api_key:
        return {"label": "⚠️ Clé SERPER manquante", "unit_price": 0.0, "unit": unit}
    raw_words = re.sub(r'[()-]', ' ', query).split()
    store_brands = {"boni", "everyday", "delhaize", "carrefour", "auchan", "leclerc", "repere", "repère"}
    clean_words = [w for w in raw_words if not re.match(r'^\d+(?:[.,]\d+)?(ml|g|l|kg|cl|litre|litres)?$', w, re.I)]
    generic_words = [w for w in clean_words if w.lower() not in store_brands] or clean_words
    short_q = " ".join(generic_words[:3])
    must_have = [w.lower() for w in generic_words if len(w) >= 4 and w.lower() != "bio"][:2]

    brand_kw = (store.get("brand_kw") or store["name"].split()[0]).lower()
    domain = (store.get("domain") or "").lower()
    is_be = (store.get("country") == "BE")
    country_code = "be" if is_be else "fr"

    aliases = [brand_kw.split()[0]]
    if "colruyt" in brand_kw: aliases.append("collect")
    if "leclerc" in brand_kw: aliases.append("leclerc")

    bad_titles = ("tous les produits", "produits |", "conserves", "page 2", "promos et prix")

    def query_serper(q_str, strict_store=True):
        conn = http.client.HTTPSConnection("google.serper.dev", timeout=8)
        payload = json.dumps({"q": q_str, "gl": country_code, "hl": "fr", "num": 8})
        headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
        conn.request("POST", "/search", payload, headers)
        res = conn.getresponse()
        raw_text = res.read().decode("utf-8", errors="ignore")
        if res.status != 200:
            return None
        data = json.loads(raw_text)
        for org in data.get("organic", []):
            title = org.get("title", "")
            title_low = title.lower()
            link = (org.get("link") or "").lower()
            snippet = f"{title} {org.get('snippet', '')}"
            snip_low = snippet.lower()

            if is_be and ".fr/" in link: continue
            if (not is_be) and ".be/" in link: continue
            if strict_store and not (any(a in title_low or a in link for a in aliases) or (domain and domain in link)):
                continue
            if any(bt in title_low for bt in bad_titles): continue
            if must_have and not any(mw in snip_low for mw in must_have): continue

            # 1. Détecter le vrai conditionnement écrit dans l'annonce web (ex: "6 x 1,5 L" ou "250 g")
            web_factor, web_unit, cond_label = parse_quantity_to_kg_or_l("", snippet)
            if web_unit == "pièce":
                web_factor, web_unit, cond_label = parse_quantity_to_kg_or_l("", query)

            # 2. Priorité au prix au kg/L affiché directement
            um = re.search(r'(\d+[.,]\d{2})\s?€\s?/\s?(kg|l|litre)', snippet, re.IGNORECASE)
            if um:
                val = float(um.group(1).replace(",", "."))
                u_detected = "L" if um.group(2).lower().startswith("l") else "kg"
                if 0.15 <= val <= 150.0:
                    prefix = "" if strict_store else f"Est. {'BE' if is_be else 'FR'} • "
                    return {"label": f"{prefix}{cond_label}", "unit_price": val, "unit": u_detected}

            # 3. Sinon calcul exact selon le conditionnement trouvé (ex: pack 6x1.5L = 9L)
            pm = re.search(r'(\d+[.,]\d{2})\s?(?:€|eur|euros)', snippet, re.IGNORECASE)
            if pm:
                val = float(pm.group(1).replace(",", "."))
                used_factor = web_factor if web_unit != "pièce" else factor
                used_unit = web_unit if web_unit != "pièce" else unit
                if used_factor <= 0.5 and val > 12.0: continue
                if 0.25 <= val <= 45.0:
                    if "×" in cond_label and val < 2.50: continue
                    u_price = round(val / used_factor, 2) if used_factor > 0 else val
                    prefix = "" if strict_store else f"Est. {'BE' if is_be else 'FR'} • "
                    return {"label": f"{prefix}{cond_label} ({val:.2f} €)", "unit_price": u_price, "unit": used_unit}
        return None

    try:
        found = query_serper(f"{brand_kw} {short_q} prix", strict_store=True)
        if found:
            return found
        ref_dom = "delhaize.be" if is_be else "carrefour.fr"
        found_ref = query_serper(f"{short_q} {ref_dom} prix", strict_store=False)
        if found_ref:
            return found_ref
        return query_serper(f"{short_q} prix {'belgique' if is_be else 'france'}", strict_store=False)
    except Exception as e:
        return {"label": f"Err: {str(e)[:18]}", "unit_price": 0.0, "unit": unit}

def search_catalog_and_web(query):
    q = urllib.parse.quote(query)
    seen_codes, grouped = set(), {}
    for dom in ["world.openfoodfacts.org", "world.openbeautyfacts.org"]:
        try:
            resp = requests.get(f"https://{dom}/cgi/search.pl?search_terms={q}&search_simple=1&action=process&json=1&page_size=8", headers={"User-Agent": "ComparateurBEFR/3.0"}, timeout=6)
            for p in resp.json().get("products", []):
                code = p.get("code")
                name = (p.get("product_name_fr") or p.get("product_name") or "").strip()
                brand_raw = (p.get("brands") or "Autre marque").split(",")[0].strip()
                qty = (p.get("quantity") or "").strip()
                if not name or not code or code in seen_codes: continue
                seen_codes.add(code)
                brand = brand_raw.title() if brand_raw else "Autre marque"
                clean_name = name if name.lower().startswith(brand.lower()) else f"{brand} {name}"
                label = f"{clean_name} ({qty})" if qty else clean_name
                factor, unit, _ = parse_quantity_to_kg_or_l(qty, clean_name)
                grouped.setdefault(brand, []).append({"code": code, "brand": brand, "label": label, "factor": factor, "unit": unit})
        except Exception:
            pass
    return [{"brand": b, "items": grouped[b][:4]} for b in sorted(grouped.keys())]

HTML_PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Comparateur Temps Réel BE/FR</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 0; background: #f1f5f9; color: #0f172a; padding-bottom: 60px; }
  header { background: #1e3a8a; color: white; padding: 15px 20px; font-weight: 700; font-size: 1.15rem; display: flex; justify-content: space-between; align-items: center; }
  .wrap { max-width: 1250px; margin: 0 auto; padding: 15px; }
  .card { background: white; border-radius: 12px; padding: 16px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  .search-bar { display: flex; gap: 10px; }
  input[type=text] { flex: 1; padding: 12px; border: 2px solid #cbd5e1; border-radius: 8px; font-size: 1rem; }
  button { background: #1e3a8a; color: white; border: none; padding: 10px 16px; border-radius: 8px; font-weight: 700; cursor: pointer; }
  button.btn-green { background: #15803d; }
  button.btn-amber { background: #d97706; }
  button:disabled { opacity: 0.6; }
  .fav-grid { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .fav-pill { display: inline-flex; align-items: center; background: #eff6ff; border: 1px solid #bfdbfe; color: #1e3a8a; border-radius: 20px; padding: 6px 12px; font-size: 0.85rem; font-weight: 600; cursor: pointer; }
  .fav-pill:hover { background: #dbeafe; }
  .fav-del { margin-left: 8px; color: #dc2626; font-weight: 800; cursor: pointer; }
  .brand-group { border: 1px solid #cbd5e1; border-radius: 10px; margin-top: 12px; overflow: hidden; }
  .brand-title { background: #e2e8f0; padding: 8px 14px; font-weight: 800; color: #1e3a8a; font-size: 0.95rem; }
  .cand-row { display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; border-top: 1px solid #e2e8f0; background: white; gap: 10px; }
  .table-box { overflow-x: auto; background: white; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  table { width: 100%; border-collapse: collapse; min-width: 900px; }
  th, td { padding: 10px 8px; border-bottom: 1px solid #e2e8f0; text-align: center; vertical-align: top; }
  th { background: #f8fafc; font-size: 0.85rem; }
  td:first-child, th:first-child { text-align: left; position: sticky; left: 0; background: white; font-weight: 700; border-right: 2px solid #e2e8f0; min-width: 190px; }
  th:first-child { background: #f8fafc; }
  .best { background: #dcfce7 !important; }
  .prod-label { font-size: 0.76rem; color: #334155; font-weight: 600; display: block; margin-bottom: 3px; }
  .main-price { font-weight: 800; font-size: 1.05rem; color: #0f172a; display: block; }
  .best .main-price { color: #15803d; }
  .link-btn { display: inline-block; margin-top: 6px; font-size: 0.72rem; color: #2563eb; text-decoration: none; background: #eff6ff; padding: 3px 6px; border-radius: 4px; border: 1px solid #bfdbfe; }
  .tag { font-size: 0.7rem; padding: 2px 5px; border-radius: 4px; font-weight: 700; }
  .be { background: #fef08a; color: #854d0e; }
  .fr { background: #dbeafe; color: #1e40af; }
  .store-chip { display: inline-flex; align-items: center; gap: 6px; background: #e2e8f0; padding: 6px 10px; border-radius: 20px; margin: 4px; font-size: 0.85rem; cursor: pointer; }
  .store-chip.active { background: #1e3a8a; color: white; }
</style></head><body>
<header>
  <span>🛒 Comparateur Courses • BE / FR</span>
  <button class="btn-amber" id="refreshBtn" onclick="refreshAll()">🔄 Actualiser tous les prix</button>
</header>
<div class="wrap">
  <div class="card">
    <strong>⭐ Ma liste de base (cliquez sur un article pour l'ajouter et comparer ses prix) :</strong>
    <div id="favBox" class="fav-grid"></div>
    <hr style="border:0;border-top:1px solid #e2e8f0;margin:14px 0;">
    <div class="search-bar">
      <input type="text" id="prodInput" placeholder="Rechercher un nouvel article (ex: Nutella, Gel douche, Jambon)..." onkeypress="if(event.key==='Enter') searchCatalog()">
      <button id="searchBtn" onclick="searchCatalog()">🔍 Rechercher</button>
    </div>
    <div id="status" style="margin-top:8px; font-size:0.85rem; color:#2563eb; font-weight:600;"></div>
    <div id="candidatesBox"></div>
  </div>
  <div class="table-box"><table><thead id="tHead"></thead><tbody id="tBody"></tbody></table></div>
  <div class="card" style="margin-top:20px;">
    <strong>🏪 Magasins actifs (cliquez pour activer/désactiver) :</strong>
    <div id="storeChips" style="margin-top:10px;"></div>
    <div style="display:flex; gap:8px; margin-top:12px; flex-wrap:wrap;">
      <input type="text" id="newStoreName" placeholder="Nom magasin (ex: Cora Hornu)" style="max-width:200px;">
      <select id="newStoreCountry" style="padding:10px; border-radius:8px; border:1px solid #cbd5e1;"><option value="BE">🇧🇪 Belgique</option><option value="FR">🇫🇷 France</option></select>
      <input type="text" id="newStoreDomain" placeholder="Site web (ex: cora.be)" style="max-width:180px;">
      <button onclick="addStore()">+ Ajouter magasin</button>
    </div>
  </div>
</div>

<script>
let state = { stores: [], products: [], favorites: [] }, lastSearchGroups = [];
async function loadState() { const r = await fetch('/api/data'); state = await r.json(); render(); }
async function pickFav(idx) {
  const fav = state.favorites[idx], st = document.getElementById('status');
  st.textContent = `⏳ Recherche des prix actuels pour "${fav.label}"...`;
  const r = await fetch('/api/add_selected', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ items: [fav] }) });
  state = await r.json(); st.textContent = `✅ "${fav.label}" ajouté et comparé !`; render();
}
async function delFav(e, idx) {
  e.stopPropagation();
  const r = await fetch('/api/del_fav', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ idx }) });
  state = await r.json(); render();
}
async function refreshAll() {
  if (state.products.length === 0) return;
  const btn = document.getElementById('refreshBtn'), st = document.getElementById('status');
  btn.disabled = true; st.textContent = "⏳ Actualisation des prix de toute votre liste en cours...";
  const r = await fetch('/api/refresh_all', { method: 'POST' });
  state = await r.json(); btn.disabled = false; st.textContent = "✅ Tous les prix ont été actualisés !"; render();
}
async function searchCatalog() {
  const inp = document.getElementById('prodInput'), btn = document.getElementById('searchBtn'), st = document.getElementById('status'), box = document.getElementById('candidatesBox'), q = inp.value.trim();
  if (!q) return;
  btn.disabled = true; st.textContent = "⏳ Recherche dans le catalogue..."; box.innerHTML = "";
  const r = await fetch('/api/search_catalog', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ query: q }) });
  lastSearchGroups = await r.json(); btn.disabled = false;
  if (lastSearchGroups.length === 0) {
    st.textContent = "Aucune référence exacte. Ajoutez-le directement :";
    box.innerHTML = `<div class="cand-row"><span>${q}</span><button class="btn-green" onclick='addDirect("${q.replace(/"/g, "&quot;")}")'>🔍 Ajouter & Comparer</button></div>`;
    return;
  }
  st.textContent = "✅ Cochez les modèles souhaités :";
  let html = '';
  lastSearchGroups.forEach((grp, gIdx) => {
    html += `<div class="brand-group"><div class="brand-title">🏷️ Marque : ${grp.brand}</div>`;
    grp.items.forEach((it, iIdx) => { html += `<div class="cand-row"><label style="display:flex;align-items:center;gap:10px;cursor:pointer;flex:1;"><input type="checkbox" class="cand-chk" data-g="${gIdx}" data-i="${iIdx}" style="width:20px;height:20px;"><span><strong>${it.label}</strong> <small style="color:#64748b;">(au ${it.unit})</small></span></label></div>`; });
    html += `</div>`;
  });
  html += `<div style="margin-top:12px;text-align:right;"><button id="fetchBtn" class="btn-green" onclick="addSelected()">🔍 Chercher les prix & mémoriser</button></div>`;
  box.innerHTML = html;
}
async function addSelected() {
  const chks = document.querySelectorAll('.cand-chk:checked');
  if (chks.length === 0) return alert("Cochez au moins un modèle.");
  const btn = document.getElementById('fetchBtn'), st = document.getElementById('status'), selected = [];
  btn.disabled = true; st.textContent = "⏳ Interrogation des magasins en cours...";
  chks.forEach(c => selected.push(lastSearchGroups[c.dataset.g].items[c.dataset.i]));
  const r = await fetch('/api/add_selected', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ items: selected, save_fav: true }) });
  state = await r.json(); document.getElementById('prodInput').value = ''; document.getElementById('candidatesBox').innerHTML = ''; st.textContent = "✅ Ajouté et mémorisé !"; render();
}
async function addDirect(label) {
  const st = document.getElementById('status'); st.textContent = "⏳ Interrogation des magasins en cours...";
  const r = await fetch('/api/add_selected', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ items: [{ label, direct: true }], save_fav: true }) });
  state = await r.json(); document.getElementById('prodInput').value = ''; document.getElementById('candidatesBox').innerHTML = ''; st.textContent = "✅ Ajouté et mémorisé !"; render();
}
async function toggleStore(id) { const r = await fetch('/api/toggle_store', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ id }) }); state = await r.json(); render(); }
async function addStore() {
  const name = document.getElementById('newStoreName').value.trim(), country = document.getElementById('newStoreCountry').value, domain = document.getElementById('newStoreDomain').value.trim();
  if (!name) return;
  const r = await fetch('/api/add_store', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ name, country, domain }) });
  state = await r.json(); document.getElementById('newStoreName').value = ''; document.getElementById('newStoreDomain').value = ''; render();
}
async function editPrice(prodId, storeId, currentLabel, currentVal) {
  const val = prompt("Prix au kg / L (€) constaté :", currentVal || ""); if (val === null) return;
  const label = prompt("Précision (ex: Promo 2+1 ou format exact) :", currentLabel || "Prix relevé"); if (label === null) return;
  const r = await fetch('/api/edit_price', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ prodId, storeId, label, price: val }) });
  state = await r.json(); render();
}
async function delProd(prodId) { const r = await fetch('/api/del_product', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ prodId }) }); state = await r.json(); render(); }
function render() {
  document.getElementById('favBox').innerHTML = (state.favorites || []).map((f, i) => `<span class="fav-pill" onclick="pickFav(${i})">+ ${f.label} <span class="fav-del" onclick="delFav(event, ${i})">×</span></span>`).join('');
  const activeStores = state.stores.filter(s => s.active);
  document.getElementById('storeChips').innerHTML = state.stores.map(s => `<span class="store-chip ${s.active ? 'active' : ''}" onclick="toggleStore('${s.id}')">${s.active ? '✓' : '+'} ${s.name} (${s.country})</span>`).join('');
  document.getElementById('tHead').innerHTML = '<tr><th>Produit sélectionné</th>' + activeStores.map(s => `<th><span class="tag ${s.country.toLowerCase()}">${s.country}</span><br>${s.name}</th>`).join('') + '<th></th></tr>';
  document.getElementById('tBody').innerHTML = state.products.map(p => {
    let minUnit = Infinity;
    activeStores.forEach(s => { const e = p.results[s.id]; if (e && e.exact && e.exact.unit_price > 0 && e.exact.unit_price < minUnit) minUnit = e.exact.unit_price; });
    const cleanTerm = p.name.replace(/\([^)]*\)/g, '').replace(/[0-9.,]+(g|kg|ml|l|cl)\b/gi, '').trim().split(/\s+/).slice(0, 3).join(' ');
    const cells = activeStores.map(s => {
      const e = p.results[s.id], ex = e ? e.exact : null, isBest = (ex && ex.unit_price > 0 && ex.unit_price === minUnit);
      const searchLink = s.search_url ? `<a class="link-btn" href="${s.search_url}${encodeURIComponent(cleanTerm)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">🔍 Vérifier</a>` : `<a class="link-btn" href="https://google.com{encodeURIComponent(s.name + ' ' + cleanTerm + ' prix')}" target="_blank" rel="noopener" onclick="event.stopPropagation()">🔍 Google</a>`;
      let c = ex ? `<span class="prod-label">${ex.label}</span>${ex.unit_price > 0 ? `<span class="main-price">${ex.unit_price.toFixed(2)} €/${ex.unit}</span>` : ''}` : `<span style="color:#94a3b8;">-</span>`;
      return `<td class="${isBest ? 'best' : ''}" style="cursor:pointer;" onclick="editPrice(${p.id}, '${s.id}', '${ex ? ex.label.replace(/'/g, "\\'") : ''}', '${ex ? ex.unit_price : ''}')">${c}${searchLink}</td>`;
    }).join('');
    return `<tr><td>${p.name}</td>${cells}<td><button style="background:#dc2626;padding:5px 8px;" onclick="delProd(${p.id})">✕</button></td></tr>`;
  }).join('');
}
loadState();
</script></body></html>"""

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/api/data")
def get_data():
    return jsonify(load_data())

@app.route("/api/search_catalog", methods=["POST"])
def api_search_catalog():
    return jsonify(search_catalog_and_web(request.json.get("query", "").strip()))

@app.route("/api/add_selected", methods=["POST"])
def api_add_selected():
    data = load_data()
    save_fav = request.json.get("save_fav", False)
    for it in request.json.get("items", []):
        if it.get("direct"):
            factor, unit, _ = parse_quantity_to_kg_or_l("", it["label"])
        else:
            factor, unit = it.get("factor", 1.0), it.get("unit", "kg/L")
        if save_fav and not any(f["label"].lower() == it["label"].lower() for f in data["favorites"]):
            data["favorites"].append({"label": it["label"], "factor": factor, "unit": unit})
        results = {}
        for s in data["stores"]:
            if s["active"]:
                found = extract_price_from_web(it["label"], s, factor, unit)
                if found:
                    results[s["id"]] = {"exact": found, "promo": None}
        valid_prices = [v["exact"]["unit_price"] for v in results.values() if v["exact"]["unit_price"] > 0]
        if len(valid_prices) >= 2:
            min_p = min(valid_prices)
            results = {k: v for k, v in results.items() if v["exact"]["unit_price"] <= min_p * 2.5}
        data["products"] = [p for p in data["products"] if p["name"].lower() != it["label"].lower()]
        data["products"].append({"id": len(data["products"]) + 100 + len(it["label"]), "name": it["label"], "factor": factor, "unit": unit, "results": results})
    save_data(data)
    return jsonify(data)

@app.route("/api/refresh_all", methods=["POST"])
def api_refresh_all():
    data = load_data()
    for p in data["products"]:
        results = {}
        for s in data["stores"]:
            if s["active"]:
                found = extract_price_from_web(p["name"], s, p.get("factor", 1.0), p.get("unit", "kg/L"))
                if found:
                    results[s["id"]] = {"exact": found, "promo": None}
        valid_prices = [v["exact"]["unit_price"] for v in results.values() if v["exact"]["unit_price"] > 0]
        if len(valid_prices) >= 2:
            min_p = min(valid_prices)
            results = {k: v for k, v in results.items() if v["exact"]["unit_price"] <= min_p * 2.5}
        p["results"] = results
    save_data(data)
    return jsonify(data)

@app.route("/api/del_fav", methods=["POST"])
def api_del_fav():
    data = load_data()
    idx = request.json.get("idx", -1)
    if 0 <= idx < len(data["favorites"]):
        data["favorites"].pop(idx)
    save_data(data)
    return jsonify(data)

@app.route("/api/toggle_store", methods=["POST"])
def toggle_store():
    data = load_data()
    for s in data["stores"]:
        if s["id"] == request.json.get("id"):
            s["active"] = not s["active"]
    save_data(data)
    return jsonify(data)

@app.route("/api/add_store", methods=["POST"])
def add_store():
    data = load_data()
    name, country, domain = request.json.get("name"), request.json.get("country"), request.json.get("domain", "")
    data["stores"].append({"id": re.sub(r'\W+', '_', name.lower()), "name": name, "country": country, "brand_kw": name.split()[0], "domain": domain, "search_url": "", "active": True})
    save_data(data)
    return jsonify(data)

@app.route("/api/edit_price", methods=["POST"])
def edit_price():
    data = load_data()
    pid, sid = request.json.get("prodId"), request.json.get("storeId")
    label = request.json.get("label", "").strip() or "Prix relevé"
    raw = str(request.json.get("price", "")).replace(",", ".").strip()
    val = float(raw) if raw else None
    for p in data["products"]:
        if p["id"] == pid:
            p["results"][sid] = None if val is None else {"exact": {"label": label, "unit_price": val, "unit": p.get("unit", "kg/L")}, "promo": None}
    save_data(data)
    return jsonify(data)

@app.route("/api/del_product", methods=["POST"])
def del_product():
    data = load_data()
    data["products"] = [p for p in data["products"] if p["id"] != request.json.get("prodId")]
    save_data(data)
    return jsonify(data)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
