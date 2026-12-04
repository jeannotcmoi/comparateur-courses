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
    {"label": "Coca-Cola Original (1.5L)", "factor": 1.5, "unit": "L"},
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
            if "favorites" not in d: d["favorites"] = DEFAULT_FAVORITES
            url_map = {s["id"]: s.get("search_url", "") for s in DEFAULT_STORES}
            for s in d.get("stores", []):
                if s["id"] in url_map: s["search_url"] = url_map[s["id"]]
            return d
    return {"stores": DEFAULT_STORES, "products": [], "favorites": DEFAULT_FAVORITES}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def parse_quantity_to_kg_or_l(qty_str, full_name=""):
    combined = f"{qty_str} {full_name}"
    m_pack = re.search(r'(\d+)\s?[x×*]\s?(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', combined, re.IGNORECASE)
    if m_pack:
        count, val, u = int(m_pack.group(1)), float(m_pack.group(2).replace(",", ".")), m_pack.group(3).lower()
        total, pack_txt = count * val, f"Vendu par {count} × {val:g} {m_pack.group(3)}"
        if u in ["g", "gr"] and total > 0: return total / 1000.0, "kg", pack_txt
        if u == "kg" and total > 0: return total, "kg", pack_txt
        if u == "ml" and total > 0: return total / 1000.0, "L", pack_txt
        if u == "cl" and total > 0: return total / 100.0, "L", pack_txt
        if u in ["l", "litre", "litres"] and total > 0: return total, "L", pack_txt

    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', combined, re.IGNORECASE)
    if not m: return 1.0, "pièce", "Vendu à l'unité"
    val, u = float(m.group(1).replace(",", ".")), m.group(2).lower()
    if u in ["l", "litre", "litres"] and val > 25.0: return 1.0, "pièce", "Vendu à l'unité"
    single_txt = f"Vendu en {val:g} {m.group(2)}"
    if u in ["g", "gr"] and val > 0: return val / 1000.0, "kg", single_txt
    if u == "kg" and val > 0: return val, "kg", single_txt
    if u == "ml" and val > 0: return val / 1000.0, "L", single_txt
    if u == "cl" and val > 0: return val / 100.0, "L", single_txt
    if u in ["l", "litre", "litres"] and val > 0: return val, "L", single_txt
    return 1.0, "pièce", "Vendu à l'unité"

def extract_price_from_web(query, store, factor, unit, fmt="all"):
    base_name = re.sub(r'\([^)]*\)', '', query).strip()
    clean_words = [w for w in re.sub(r'[-]', ' ', base_name).split() if len(w) >= 3 and not re.match(r'^\d+(?:[.,]\d+)?(ml|g|l|kg|cl)?$', w, re.I)]
    search_term = " ".join(clean_words[:3])
    brand_kw = (store.get("brand_kw") or store["name"].split()[0]).lower().split()[0]
    if "leclerc" in brand_kw: brand_kw = "leclerc"
    if "bio-planet" in brand_kw or "bioplanet" in brand_kw: brand_kw = "bio-planet"
    country_code = "BE" if store.get("country") == "BE" else "FR"

    try:
        headers = {"User-Agent": "ComparateurCoursesBEFR/1.0"}
        off_url = f"https://openfoodfacts.org{urllib.parse.quote(search_term)}&search_simple=1&action=process&json=1&page_size=10"
        r_off = requests.get(off_url, headers=headers, timeout=8)
        if r_off.status_code != 200:
            return None
        products = r_off.json().get("products", [])
        variants = []

        for prod in products[:8]:
            code = prod.get("code", "")
            if not code:
                continue
            p_name = prod.get("product_name_fr") or prod.get("product_name") or search_term
            qty_str = prod.get("quantity") or ""
            wf, wu, cond = parse_quantity_to_kg_or_l(qty_str, f"{p_name} {qty_str}")
            if wu == "pièce":
                wf, wu, cond = factor, unit, parse_quantity_to_kg_or_l("", query)[2]

            pr_url = f"https://openfoodfacts.org{code}&location_osm_address_country_code={country_code}&order_by=-date&size=15"
            r_pr = requests.get(pr_url, headers=headers, timeout=8)
            if r_pr.status_code != 200:
                continue
            for item in r_pr.json().get("items", []):
                loc = item.get("location") or {}
                osm_name = (loc.get("osm_name") or "").lower()
                if brand_kw not in osm_name:
                    continue
                price_val = item.get("price")
                if not price_val or float(price_val) <= 0.15:
                    continue
                v = float(price_val)
                u_price = round(v / wf, 2)
                if 0.15 <= u_price <= 150.0:
                    variants.append({"cond": f"{cond} ({v:.2f} €)", "unit_price": u_price, "unit": wu, "date": item.get("date", "")})
                    break

        if not variants:
            return None
        variants.sort(key=lambda x: x["unit_price"])
        best = variants[0]
        others, seen = [], {best["cond"]}
        for v in variants[1:]:
            if v["cond"] not in seen and len(others) < 2:
                seen.add(v["cond"])
                others.append(f"{v['cond']} → {v['unit_price']:.2f} €/{v['unit']}")
        extra = ("<br><span style='color:#64748b;font-size:0.68rem'>Autres : " + " | ".join(others) + "</span>") if others else ""
        return {"label": best["cond"] + extra, "unit_price": best["unit_price"], "unit": best["unit"], "is_alt": False}
    except Exception:
        return None

def filter_row_results(results):
    norms = sorted([v["exact"]["unit_price"] for v in results.values() if v["exact"]["unit_price"] > 0 and not v["exact"].get("is_alt")])
    if len(norms) >= 2:
        med = norms[len(norms) // 2]
        results = {k: v for k, v in results.items() if (not v["exact"].get("is_alt") and med * 0.55 <= v["exact"]["unit_price"] <= med * 2.2) or (v["exact"].get("is_alt") and med * 0.55 <= v["exact"]["unit_price"] < norms[0])}
    return results

def fetch_all_stores_parallel(label, stores, factor, unit, fmt):
    base_name = re.sub(r'\([^)]*\)', '', label).strip()
    clean_words = [w for w in base_name.split() if len(w) >= 3 and w.lower() not in {"original", "demi", "écrémé", "vierge", "extra", "moulu", "pepper", "salt", "repair", "protect"} and not re.match(r'^\d+(?:[.,]\d+)?(ml|g|l|kg|cl)?$', w, re.I)]
    search_term = clean_words[0] if clean_words else base_name.split()[0]
    headers = {"User-Agent": "ComparateurCoursesBEFR/1.0"}
    results = {}

    try:
        by_store = {s["id"]: [] for s in stores if s["active"]}
        p_url = f"https://openfoodfacts.org{urllib.parse.quote(search_term)}&order_by=-price_count&size=8"
        rp = requests.get(p_url, headers=headers, timeout=10)
        if rp.status_code != 200:
            results["colruyt_cuesmes"] = {"exact": {"label": f"⚠️ HTTP {rp.status_code}", "unit_price": 0.01, "unit": unit, "is_alt": False}, "promo": None}
            return results
        prods = [p for p in rp.json().get("items", []) if p.get("price_count", 0) > 0][:5]
        if not prods:
            results["colruyt_cuesmes"] = {"exact": {"label": f"⚠️ 0 produit ({search_term})", "unit_price": 0.01, "unit": unit, "is_alt": False}, "promo": None}
            return results

        all_items = []
        for prod in prods:
            code = prod.get("code", "")
            if not code:
                continue
            p_name = prod.get("product_name") or search_term
            qty_str = prod.get("quantity") or ""
            wf, wu, cond = parse_quantity_to_kg_or_l(qty_str, f"{p_name} {qty_str}")
            if wu == "pièce":
                wf, wu, cond = factor, unit, parse_quantity_to_kg_or_l("", label)[2]

            u_prices = f"https://openfoodfacts.org{code}&order_by=-date&size=50"
            r = requests.get(u_prices, headers=headers, timeout=10)
            if r.status_code != 200:
                continue
            for item in r.json().get("items", []):
                all_items.append(item)
                loc = item.get("location") or {}
                osm = (loc.get("osm_name") or "").lower()
                cc = (loc.get("osm_address_country_code") or "").upper()
                pv = item.get("price")
                if not pv or float(pv) <= 0.15:
                    continue
                v = float(pv)
                up = round(v / wf, 2)
                if not (0.15 <= up <= 150.0):
                    continue
                for s in stores:
                    if not s["active"]:
                        continue
                    if cc and cc != s["country"]:
                        continue
                    bkw = (s.get("brand_kw") or s["name"].split()[0]).lower().split()[0]
                    if bkw in osm or ("leclerc" in bkw and "leclerc" in osm) or ("bio-planet" in bkw and "bio" in osm):
                        by_store[s["id"]].append({"cond": f"{cond} ({v:.2f} €)", "unit_price": up, "unit": wu})

        for sid, variants in by_store.items():
            if not variants:
                continue
            variants.sort(key=lambda x: x["unit_price"])
            best = variants[0]
            others, seen = [], {best["cond"]}
            for v in variants[1:]:
                if v["cond"] not in seen and len(others) < 2:
                    seen.add(v["cond"])
                    others.append(f"{v['cond']} → {v['unit_price']:.2f} €/{v['unit']}")
            extra = ("<br><span style='color:#64748b;font-size:0.68rem'>Autres : " + " | ".join(others) + "</span>") if others else ""
            results[sid] = {"exact": {"label": best["cond"] + extra, "unit_price": best["unit_price"], "unit": best["unit"], "is_alt": False}, "promo": None}

        if not results:
            sample = ", ".join(list({((i.get("location") or {}).get("osm_name") or "?") for i in all_items[:5]}))
            results["colruyt_cuesmes"] = {"exact": {"label": f"⚠️ {len(all_items)} prix ({sample[:35]})", "unit_price": 0.01, "unit": unit, "is_alt": False}, "promo": None}
    except Exception as e:
        results["colruyt_cuesmes"] = {"exact": {"label": f"⚠️ Err: {str(e)[:25]}", "unit_price": 0.01, "unit": unit, "is_alt": False}, "promo": None}
    return filter_row_results(results)

HTML_PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Comparateur Temps Réel BE/FR</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 0; background: #f1f5f9; color: #0f172a; padding-bottom: 60px; }
  header { background: #1e3a8a; color: white; padding: 12px 16px; font-weight: 700; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
  .wrap { max-width: 1250px; margin: 0 auto; padding: 12px; }
  .card { background: white; border-radius: 12px; padding: 14px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  .search-bar { display: flex; gap: 8px; flex-wrap: wrap; }
  input[type=text], select { padding: 11px; border: 2px solid #cbd5e1; border-radius: 8px; font-size: 0.95rem; }
  input[type=text] { flex: 1; min-width: 200px; }
  button { background: #1e3a8a; color: white; border: none; padding: 10px 14px; border-radius: 8px; font-weight: 700; cursor: pointer; font-size: 0.9rem; }
  button.btn-green { background: #15803d; }
  button.btn-amber { background: #d97706; }
  button.btn-purple { background: #6d28d9; }
  button:disabled { opacity: 0.6; }
  .fav-grid { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .fav-pill { display: inline-flex; align-items: center; background: #eff6ff; border: 1px solid #bfdbfe; color: #1e3a8a; border-radius: 20px; padding: 5px 11px; font-size: 0.82rem; font-weight: 600; cursor: pointer; }
  .fav-del { margin-left: 7px; color: #dc2626; font-weight: 800; }
  .brand-group { border: 1px solid #cbd5e1; border-radius: 10px; margin-top: 10px; overflow: hidden; }
  .brand-title { background: #e2e8f0; padding: 8px 12px; font-weight: 800; color: #1e3a8a; font-size: 0.9rem; }
  .cand-row { display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; border-top: 1px solid #e2e8f0; background: white; }
  .table-box { overflow-x: auto; background: white; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  table { width: 100%; border-collapse: collapse; min-width: 900px; }
  th, td { padding: 10px 8px; border-bottom: 1px solid #e2e8f0; text-align: center; vertical-align: top; }
  th { background: #f8fafc; font-size: 0.85rem; }
  td:first-child, th:first-child { text-align: left; position: sticky; left: 0; background: white; font-weight: 700; border-right: 2px solid #e2e8f0; min-width: 185px; }
  th:first-child { background: #f8fafc; }
  .best { background: #dcfce7 !important; }
  .prod-label { font-size: 0.74rem; color: #334155; font-weight: 600; display: block; margin-bottom: 3px; }
  .main-price { font-weight: 800; font-size: 1.02rem; color: #0f172a; display: block; }
  .best .main-price { color: #15803d; }
  .link-btn { display: inline-block; margin-top: 5px; font-size: 0.7rem; color: #2563eb; text-decoration: none; background: #eff6ff; padding: 2px 6px; border-radius: 4px; border: 1px solid #bfdbfe; }
  .tag { font-size: 0.68rem; padding: 2px 5px; border-radius: 4px; font-weight: 700; }
  .be { background: #fef08a; color: #854d0e; }
  .fr { background: #dbeafe; color: #1e40af; }
  .store-chip { display: inline-flex; align-items: center; gap: 5px; background: #e2e8f0; padding: 5px 10px; border-radius: 20px; margin: 3px; font-size: 0.82rem; cursor: pointer; }
  .store-chip.active { background: #1e3a8a; color: white; }
  .gsm-card { background: white; border-radius: 12px; padding: 14px; margin-bottom: 14px; border-left: 5px solid #15803d; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  .gsm-item { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid #f1f5f9; font-size: 1rem; }
  .gsm-item input[type=checkbox] { width: 24px; height: 24px; accent-color: #15803d; }
  .done-txt { text-decoration: line-through; color: #94a3b8; }
</style></head><body>
<header>
  <span>🛒 Comparateur BE / FR</span>
  <div style="display:flex; gap:6px; flex-wrap:wrap;">
    <button class="btn-purple" id="modeBtn" onclick="toggleMode()">📱 Vue Magasin (GSM)</button>
    <button class="btn-amber" id="refreshBtn" onclick="refreshAll()">🔄 Actualiser</button>
    <button class="btn-green" onclick="exportBackup()">💾 Sauver</button>
  </div>
</header>
<div class="wrap">
  <div id="pcView">
    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
        <strong>⭐ Ma liste de base (1 clic pour comparer) :</strong>
        <select id="fmtSelect" style="font-weight:600; background:#f8fafc;">
          <option value="all">📦 Tous conditionnements</option>
          <option value="bottle">🍾 Bouteille (sauf promo canette)</option>
          <option value="can">🥫 Canette / Petit format</option>
          <option value="pack">📚 Pack / Lot multiple</option>
          <option value="single">1️⃣ Paquet simple (sauf promo lot)</option>
        </select>
      </div>
      <div id="favBox" class="fav-grid"></div>
      <hr style="border:0;border-top:1px solid #e2e8f0;margin:12px 0;">
      <div class="search-bar">
        <input type="text" id="prodInput" placeholder="Ajouter un produit (ex: Nutella, Gel douche, Jambon)..." onkeypress="if(event.key==='Enter') addDirect()">
        <button id="searchBtn" onclick="addDirect()">🔍 Rechercher</button>
      </div>
      <div id="status" style="margin-top:8px; font-size:0.85rem; color:#2563eb; font-weight:600;"></div>
      <div id="candidatesBox"></div>
    </div>
    <div class="table-box"><table><thead id="tHead"></thead><tbody id="tBody"></tbody></table></div>
    <div class="card" style="margin-top:16px;">
      <strong>🏪 Magasins actifs :</strong>
      <div id="storeChips" style="margin-top:8px;"></div>
      <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
        <input type="text" id="newStoreName" placeholder="Nom magasin (ex: Cora Hornu)" style="max-width:190px;">
        <select id="newStoreCountry"><option value="BE">🇧🇪 BE</option><option value="FR">🇫🇷 FR</option></select>
        <input type="text" id="newStoreDomain" placeholder="Site (ex: cora.be)" style="max-width:160px;">
        <button onclick="addStore()">+ Ajouter</button>
        <label style="background:#475569;color:white;padding:10px 14px;border-radius:8px;font-weight:700;cursor:pointer;font-size:0.9rem;">📂 Charger sauvegarde <input type="file" accept=".json" style="display:none;" onchange="importBackup(event)"></label>
      </div>
    </div>
  </div>
  <div id="gsmView" style="display:none;"></div>
  </div>
  <script>
let state={stores:[],products:[],favorites:[]},isGsm=false,checkedItems={},selectedFavs=new Set();
async function loadState(){const r=await fetch('/api/data');state=await r.json();render();}
function toggleMode(){isGsm=!isGsm;document.getElementById('pcView').style.display=isGsm?'none':'block';document.getElementById('gsmView').style.display=isGsm?'block':'none';document.getElementById('modeBtn').textContent=isGsm?'💻 Vue Tableau (PC)':'📱 Vue Magasin (GSM)';render();}
function exportBackup(){const b=new Blob([JSON.stringify(state,null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='mes_courses_befr.json';a.click();}
async function importBackup(e){const f=e.target.files[0];if(!f)return;const r=await fetch('/api/import_data',{method:'POST',headers:{'Content-Type':'application/json'},body:await f.text()});state=await r.json();render();}
function toggleFavSelect(i){selectedFavs.has(i)?selectedFavs.delete(i):selectedFavs.add(i);render();}
async function launchSelectedFavs(){if(!selectedFavs.size)return;const items=Array.from(selectedFavs).map(i=>state.favorites[i]);document.getElementById('status').textContent='⏳ Recherche...';const r=await fetch('/api/add_selected',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items,fmt:document.getElementById('fmtSelect').value})});state=await r.json();selectedFavs.clear();document.getElementById('status').textContent='✅ Terminé !';render();}
async function delFav(e,i){e.stopPropagation();const r=await fetch('/api/del_fav',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({idx:i})});selectedFavs.clear();state=await r.json();render();}
async function refreshAll(){if(!state.products.length)return;document.getElementById('status').textContent='⏳ Actualisation...';const r=await fetch('/api/refresh_all',{method:'POST'});state=await r.json();document.getElementById('status').textContent='✅ Actualisé !';render();}
async function addDirect(){const l=document.getElementById('prodInput').value.trim();if(!l)return;document.getElementById('status').textContent='⏳ Recherche...';const r=await fetch('/api/add_selected',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:[{label:l,direct:true}],save_fav:true,fmt:document.getElementById('fmtSelect').value})});state=await r.json();document.getElementById('prodInput').value='';document.getElementById('status').textContent='✅ Ajouté !';render();}
async function editPrice(pid,sid,cur){const v=prompt('Prix au kg / L (€) :',cur||'');if(v===null)return;const l=prompt('Précision :','Prix relevé');if(l===null)return;const r=await fetch('/api/edit_price',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prodId:pid,storeId:sid,label:l,price:v})});state=await r.json();render();}
async function delProd(pid){const r=await fetch('/api/del_product',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prodId:pid})});state=await r.json();render();}
function toggleCheck(id){checkedItems[id]=!checkedItems[id];render();}
function render(){
  document.getElementById('favBox').innerHTML=(state.favorites||[]).map((f,i)=>{const s=selectedFavs.has(i);return '<span class="fav-pill" style="'+(s?'background:#1e3a8a;color:#fff':'')+'" onclick="toggleFavSelect('+i+')">'+(s?'✓ ':'+ ')+f.label+'<span class="fav-del" style="'+(s?'color:#fca5a5':'')+'" onclick="delFav(event,'+i+')">×</span></span>';}).join('')+(selectedFavs.size?'<button class="btn-green" style="margin-left:8px" onclick="launchSelectedFavs()">🚀 Comparer ('+selectedFavs.size+')</button>':'');
  const act=state.stores.filter(s=>s.active);
  document.getElementById('storeChips').innerHTML=state.stores.map(s=>'<span class="store-chip '+(s.active?'active':'')+'" data-id="'+s.id+'" onclick="toggleStore(this.dataset.id)">'+(s.active?'✓ ':'+ ')+s.name+' ('+s.country+')</span>').join('');
  document.getElementById('tHead').innerHTML='<tr><th>Produit</th>'+act.map(s=>'<th><span class="tag '+s.country.toLowerCase()+'">'+s.country+'</span><br>'+s.name+'</th>').join('')+'<th></th></tr>';
  const byStore={};act.forEach(s=>byStore[s.id]=[]);
  document.getElementById('tBody').innerHTML=state.products.map(p=>{
    let minU=Infinity,bestS=null;
    act.forEach(s=>{const e=p.results[s.id];if(e&&e.exact&&e.exact.unit_price>0&&e.exact.unit_price<minU){minU=e.exact.unit_price;bestS=s.id;}});
    if(bestS)byStore[bestS].push({p,info:p.results[bestS].exact});
    const term = p.name.split('(')[0].trim().split(' ').slice(0, 3).join(' ');
    const cells=act.map(s=>{
      const e=p.results[s.id],ex=e?e.exact:null,isB=(ex&&ex.unit_price>0&&ex.unit_price===minU);
      const baseUrl = s.search_url || ('https://google.com' + encodeURIComponent(s.name + ' '));
      const link = '<a class="link-btn" href="' + baseUrl + encodeURIComponent(term) + '" target="_blank" rel="noopener">🔍 Vérifier</a>';
      const edit='<button type="button" class="link-btn" style="margin-left:4px" data-pid="'+p.id+'" data-sid="'+s.id+'" data-val="'+(ex?ex.unit_price:'')+'" onclick="editPrice(Number(this.dataset.pid),this.dataset.sid,this.dataset.val)">✏️</button>';
      const c=ex?'<span class="prod-label">'+ex.label+'</span>'+(ex.unit_price>0?'<span class="main-price">'+ex.unit_price.toFixed(2)+' €/'+ex.unit+'</span>':''):'<span style="color:#94a3b8">-</span>';
      return '<td class="'+(isB?'best':'')+'">'+c+'<div>'+link+edit+'</div></td>';
    }).join('');
    return '<tr><td>'+p.name+'</td>'+cells+'<td><button style="background:#dc2626;padding:5px 8px" onclick="delProd('+p.id+')">✕</button></td></tr>';
  }).join('');
  document.getElementById('gsmView').innerHTML=act.filter(s=>byStore[s.id].length>0).map(s=>'<div class="gsm-card"><h3 style="margin:0 0 8px;color:#1e3a8a">🏪 '+s.name+' ('+s.country+')</h3>'+byStore[s.id].map(it=>'<label class="gsm-item"><input type="checkbox" '+(checkedItems[it.p.id]?'checked':'')+' onchange="toggleCheck('+it.p.id+')"><div class="'+(checkedItems[it.p.id]?'done-txt':'')+'"><strong>'+it.p.name+'</strong><br><small style="color:#15803d">'+it.info.label+' • <strong>'+it.info.unit_price.toFixed(2)+' €/'+it.info.unit+'</strong></small></div></label>').join('')+'</div>').join('')||'<div class="card">Ajoutez des articles en vue PC pour générer votre liste par magasin.</div>';
}
loadState();
</script></body></html>"""

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/api/data")
def get_data():
    return jsonify(load_data())

@app.route("/api/import_data", methods=["POST"])
def import_data():
    data = request.json
    if isinstance(data, dict) and "stores" in data and "products" in data:
        save_data(data)
    return jsonify(load_data())

@app.route("/api/search_catalog", methods=["POST"])
def api_search_catalog():
    return jsonify(search_catalog_and_web(request.json.get("query", "").strip()))

from concurrent.futures import ThreadPoolExecutor

def fetch_all_stores_parallel(label, stores, factor, unit, fmt):
    active_stores = [s for s in stores if s["active"]]
    results = {}
    with ThreadPoolExecutor(max_workers=9) as executor:
        futures = {executor.submit(extract_price_from_web, label, s, factor, unit, fmt): s for s in active_stores}
        for fut in futures:
            s = futures[fut]
            try:
                found = fut.result()
                if found:
                    results[s["id"]] = {"exact": found, "promo": None}
            except Exception:
                pass
    return filter_row_results(results)

@app.route("/api/add_selected", methods=["POST"])
def api_add_selected():
    data = load_data()
    save_fav = request.json.get("save_fav", False)
    fmt = request.json.get("fmt", "all")
    for it in request.json.get("items", []):
        if it.get("direct"):
            factor, unit, _ = parse_quantity_to_kg_or_l("", it["label"])
        else:
            factor, unit = it.get("factor", 1.0), it.get("unit", "kg/L")
        if save_fav and not any(f["label"].lower() == it["label"].lower() for f in data["favorites"]):
            data["favorites"].append({"label": it["label"], "factor": factor, "unit": unit})
        results = fetch_all_stores_parallel(it["label"], data["stores"], factor, unit, fmt)
        data["products"] = [p for p in data["products"] if p["name"].lower() != it["label"].lower()]
        data["products"].append({"id": len(data["products"]) + 100 + len(it["label"]), "name": it["label"], "factor": factor, "unit": unit, "fmt": fmt, "results": results})
    save_data(data)
    return jsonify(data)

@app.route("/api/refresh_all", methods=["POST"])
def api_refresh_all():
    data = load_data()
    for p in data["products"]:
        p["results"] = fetch_all_stores_parallel(p["name"], data["stores"], p.get("factor", 1.0), p.get("unit", "kg/L"), p.get("fmt", "all"))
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
