import os, json, re
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DATA_FILE = "courses_befr_autonome.json"

DEFAULT_STORES = [
    {"id": "colruyt_cuesmes", "name": "Colruyt Cuesmes", "country": "BE", "search_url": "https://google.com+", "active": True},
    {"id": "delhaize_frameries", "name": "Delhaize Frameries", "country": "BE", "search_url": "https://delhaize.be", "active": True},
    {"id": "bioplanet_mons", "name": "Bio-Planet Mons", "country": "BE", "search_url": "https://google.com+", "active": True},
    {"id": "carrefour_be", "name": "Carrefour Frameries", "country": "BE", "search_url": "https://carrefour.be", "active": True},
    {"id": "intermarche_be", "name": "Intermarché Frameries", "country": "BE", "search_url": "https://google.com+", "active": True},
    {"id": "match_bavay", "name": "Match Bavay", "country": "FR", "search_url": "https://google.com+", "active": True},
    {"id": "carrefour_bavay", "name": "Carrefour Bavay", "country": "FR", "search_url": "https://carrefour.fr", "active": True},
    {"id": "leclerc_feignies", "name": "E.Leclerc Feignies", "country": "FR", "search_url": "https://google.com+", "active": True},
    {"id": "biocoop_maubeuge", "name": "Biocoop Maubeuge", "country": "FR", "search_url": "https://google.com+", "active": True}
]

DEFAULT_FAVORITES = [
    {"label": "Coca-Cola Original (1.5L)", "factor": 1.5, "unit": "L"},
    {"label": "Eau Spa Reine (1.5L)", "factor": 1.5, "unit": "L"},
    {"label": "Lait demi-écrémé (1L)", "factor": 1.0, "unit": "L"},
    {"label": "Beurre Président (250g)", "factor": 0.25, "unit": "kg"},
    {"label": "Pâtes Barilla Spaghetti (500g)", "factor": 0.5, "unit": "kg"},
    {"label": "Nutella (400g)", "factor": 0.4, "unit": "kg"},
    {"label": "Chips Lay's Nature (200g)", "factor": 0.2, "unit": "kg"},
    {"label": "Carottes bio (1kg)", "factor": 1.0, "unit": "kg"},
    {"label": "Sensodyne Repair & Protect (75ml)", "factor": 0.075, "unit": "L"}
]

def parse_qty(text):
    mp = re.search(r'(\d+)\s?[x×*]\s?(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', text, re.I)
    if mp:
        cnt, val, u = int(mp.group(1)), float(mp.group(2).replace(",", ".")), mp.group(3).lower()
        tot, lbl = cnt * val, f"Pack {cnt} × {val:g} {mp.group(3)}"
        if u in ["g", "gr"] and tot > 0: return tot / 1000.0, "kg", lbl
        if u == "kg" and tot > 0: return tot, "kg", lbl
        if u == "ml" and tot > 0: return tot / 1000.0, "L", lbl
        if u == "cl" and tot > 0: return tot / 100.0, "L", lbl
        if u in ["l", "litre", "litres"] and tot > 0: return tot, "L", lbl
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|ml|cl|litre|litres)\b', text, re.I)
    if not m: return 1.0, "pièce", "À l'unité"
    val, u = float(m.group(1).replace(",", ".")), m.group(2).lower()
    lbl = f"Format {val:g} {m.group(2)}"
    if u in ["g", "gr"] and val > 0: return val / 1000.0, "kg", lbl
    if u == "kg" and val > 0: return val, "kg", lbl
    if u == "ml" and val > 0: return val / 1000.0, "L", lbl
    if u == "cl" and val > 0: return val / 100.0, "L", lbl
    if u in ["l", "litre", "litres"] and val > 0: return val, "L", lbl
    return 1.0, "pièce", "À l'unité"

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
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Comparateur Courses BE / FR</title>
<style>
body{font-family:system-ui,sans-serif;background:#f1f5f9;margin:0;padding:12px;color:#1e293b}
.card{background:#fff;border-radius:12px;padding:14px;box-shadow:0 2px 6px rgba(0,0,0,.06);margin-bottom:12px}
.top-bar{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
.btn{border:none;border-radius:8px;padding:8px 12px;font-weight:600;cursor:pointer;font-size:.85rem}
.btn-primary{background:#1d4ed8;color:#fff}.btn-success{background:#15803d;color:#fff}.btn-dark{background:#334155;color:#fff}
.fav-chip{display:inline-flex;align-items:center;gap:6px;background:#e2e8f0;padding:6px 10px;border-radius:20px;margin:4px;cursor:pointer;font-size:.82rem}
.fav-chip:hover{background:#cbd5e1}
table{width:100%;border-collapse:collapse;font-size:.8rem}th,td{border:1px solid #e2e8f0;padding:7px 5px;text-align:center;vertical-align:top}
th{background:#f8fafc}.best{background:#dcfce7;font-weight:700}.main-price{display:block;font-size:.98rem;font-weight:700;color:#0f172a;margin:3px 0}
.prod-label{display:block;font-size:.72rem;color:#475569}.link-btn{display:inline-block;font-size:.72rem;padding:3px 7px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;color:#1e293b;text-decoration:none;cursor:pointer;margin:2px}
.link-btn:hover{background:#e2e8f0}
.badge{font-size:.65rem;padding:1px 5px;border-radius:4px;background:#fef08a;color:#854d0e}.badge-fr{background:#dbeafe;color:#1e40af}
.store-pill{display:inline-block;padding:5px 10px;border-radius:16px;margin:3px;cursor:pointer;font-size:.78rem;background:#dbeafe;color:#1e40af}.store-pill.off{background:#e2e8f0;color:#94a3b8;text-decoration:line-through}
</style>
</head>
<body>
<div class="card top-bar">
  <strong>🛒 Comparateur BE / FR (Frameries ↔ Bavay)</strong>
  <div style="display:flex;gap:6px;flex-wrap:wrap">
    <button class="btn btn-dark" id="modeBtn" onclick="toggleMode()">📱 Vue Magasin (GSM)</button>
    <button class="btn btn-success" onclick="exportBackup()">💾 Sauver</button>
    <label class="btn btn-primary" style="margin:0">📂 Charger<input type="file" accept=".json" style="display:none" onchange="importBackup(event)"></label>
  </div>
</div>

<div class="card">
  <div style="margin-bottom:6px"><strong>⭐ Cliquez sur un produit pour l'ajouter au tableau :</strong></div>
  <div id="favList"></div>
  <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap">
    <input id="prodInput" placeholder="Nouveau produit (ex: Yaourt Activia 4x125g, Savon Dove 250ml...)" style="flex:1;padding:8px;border:1px solid #cbd5e1;border-radius:8px" onkeypress="if(event.key==='Enter')addDirect()">
    <button class="btn btn-primary" onclick="addDirect()">➕ Ajouter au tableau</button>
  </div>
  <div style="margin-top:8px;font-size:.78rem;color:#64748b">💡 Astuce : cliquez sur <b>🔍 Catalogue</b> pour voir les formats et prix du magasin, puis sur <b>✏️</b> pour noter le prix (ex: <code>2.49</code> ou <code>4.80 6x33cl</code> — le prix au kg/L se calcule tout seul !).</div>
</div>

<div id="pcView" class="card" style="overflow-x:auto"><table id="compTable"></table></div>
<div id="gsmView" style="display:none"></div>
<div class="card"><strong>🏪 Magasins affichés (cliquez pour masquer/afficher) :</strong><div id="storeBar" style="margin-top:6px"></div></div>

<script>
let state={stores:[],products:[],favorites:[]},isGsm=false,checkedItems={};
async function loadState(){
  const r=await fetch("/api/data");
  state=await r.json();
  render();
}
function toggleMode(){
  isGsm=!isGsm;
  document.getElementById("pcView").style.display=isGsm?"none":"block";
  document.getElementById("gsmView").style.display=isGsm?"block":"none";
  document.getElementById("modeBtn").textContent=isGsm?"💻 Vue Tableau (PC)":"📱 Vue Magasin (GSM)";
  render();
}
function exportBackup(){
  const b=new Blob([JSON.stringify(state,null,2)],{type:"application/json"});
  const a=document.createElement("a");
  a.href=URL.createObjectURL(b);
  a.download="mes_courses_befr.json";
  a.click();
}
async function importBackup(e){
  const f=e.target.files[0];if(!f)return;
  const r=await fetch("/api/import_data",{method:"POST",headers:{"Content-Type":"application/json"},body:await f.text()});
  state=await r.json();render();
}
async function addFav(i){
  const item=state.favorites[i];
  const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:item.label,factor:item.factor,unit:item.unit})});
  state=await r.json();render();
}
async function addDirect(){
  const l=document.getElementById("prodInput").value.trim();if(!l)return;
  const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:l,direct:true,save_fav:true})});
  state=await r.json();document.getElementById("prodInput").value="";render();
}
async function delFav(e,i){
  e.stopPropagation();
  const r=await fetch("/api/del_fav",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({idx:i})});
  state=await r.json();render();
}
async function delProd(id){
  const r=await fetch("/api/del_prod",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});
  state=await r.json();render();
}
async function toggleStore(id){
  const r=await fetch("/api/toggle_store",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});
  state=await r.json();render();
}
async function editPrice(pid,sid){
  const p=state.products.find(x=>x.id===pid);
  const s=state.stores.find(x=>x.id===sid);
  const raw=prompt(`${s.name} - ${p.name} : Prix paye (ex: 2.49) ou prix + format (ex: 4.80 6x33cl)`);
  if(raw===null||!raw.trim())return;
  const r=await fetch("/api/edit_price",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid,sid,raw:raw.trim()})});
  state=await r.json();render();
}
function render(){
  document.getElementById("favList").innerHTML=state.favorites.map((f,i)=>
    `<span class="fav-chip" onclick="addFav(${i})">+ ${f.label} <b onclick="delFav(event,${i})" style="opacity:.6">×</b></span>`
  ).join("");
  document.getElementById("storeBar").innerHTML=state.stores.map(s=>
    `<span class="store-pill ${s.active?"":"off"}" onclick="toggleStore('${s.id}')">${s.name}</span>`
  ).join("");
  const act=state.stores.filter(s=>s.active);
  if(isGsm){
    let html="";
    act.forEach(s=>{
      const wins=state.products.filter(p=>{
        const vals=act.map(st=>p.results[st.id]?.unit_price).filter(v=>v>0);
        const minU=vals.length?Math.min(...vals):0;
        return p.results[s.id]?.unit_price===minU && minU>0;
      });
      if(wins.length){
        html+=`<div class="card"><strong>🏪 ${s.name} (${wins.length})</strong>`+wins.map(p=>
          `<div style="padding:6px 0;border-bottom:1px solid #f1f5f9"><label><input type="checkbox" ${checkedItems[p.id]?"checked":""} onchange="checkedItems[${p.id}]=this.checked;render()"> ${p.name} — <b>${p.results[s.id].unit_price.toFixed(2)} €/${p.results[s.id].unit}</b> (${p.results[s.id].label})</label></div>`
        ).join("")+`</div>`;
      }
    });
    document.getElementById("gsmView").innerHTML=html||`<div class="card">Ajoutez des produits et saisissez leurs prix pour voir la liste par magasin.</div>`;
    return;
  }
  let th=`<tr><th>Produit</th>`+act.map(s=>`<th><span class="badge ${s.country==="FR"?"badge-fr":""}">${s.country}</span><br>${s.name}</th>`).join("")+`<th></th></tr>`;
  let rows=state.products.map(p=>{
    const term=p.name.split("(")[0].trim();
    const vals=act.map(s=>p.results[s.id]?.unit_price).filter(v=>v>0);
    const minU=vals.length?Math.min(...vals):0;
    const cells=act.map(s=>{
      const ex=p.results[s.id],isB=(ex&&ex.unit_price>0&&ex.unit_price===minU);
        const urls={
        colruyt_cuesmes:"https://collectandgo.be",
        delhaize_frameries:"https://delhaize.be",
        bioplanet_mons:"https://bioplanet.be",
        carrefour_be:"https://carrefour.be",
        intermarche_be:"https://intermarche.be",
        match_bavay:"https://supermarchesmatch.fr",
        carrefour_bavay:"https://carrefour.fr",
        leclerc_feignies:"https://e.leclerc",
        biocoop_maubeuge:"https://biocoop.fr"
      };
      const targetUrl=(urls[s.id]||"https://google.com")+encodeURIComponent(term);
      const c=ex?`<span class="prod-label">${ex.label}</span><span class="main-price">${ex.unit_price.toFixed(2)} €/${ex.unit}</span>`:`<span style="color:#94a3b8">-</span>`;
      return `<td class="${isB?"best":""}">${c}<div><button type="button" class="link-btn" onclick="window.open('${targetUrl}','_blank')">🔍 Catalogue</button><button type="button" class="link-btn" onclick="editPrice(${p.id},'${s.id}')">✏️</button></div></td>`;
    }).join("");

    return `<tr><td><b>${p.name}</b></td>${cells}<td><button class="btn" style="background:#dc2626;color:#fff;padding:4px 8px" onclick="delProd(${p.id})">×</button></td></tr>`;
  }).join("");
  document.getElementById("compTable").innerHTML=th+(rows||`<tr><td colspan="${act.length+2}" style="padding:20px;color:#64748b">Cliquez sur un produit ci-dessus pour commencer.</td></tr>`);
}
loadState();
</script>
</body>
</html>"""

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/api/data")
def api_data():
    return jsonify(load_data())

@app.route("/api/import_data", methods=["POST"])
def api_import_data():
    d = request.json
    save_data(d)
    return jsonify(d)

@app.route("/api/add_product", methods=["POST"])
def api_add_product():
    data = load_data()
    lbl = request.json.get("label", "").strip()
    if request.json.get("direct"):
        factor, unit, _ = parse_qty(lbl)
    else:
        factor, unit = request.json.get("factor", 1.0), request.json.get("unit", "kg/L")
    if request.json.get("save_fav") and not any(f["label"].lower() == lbl.lower() for f in data["favorites"]):
        data["favorites"].append({"label": lbl, "factor": factor, "unit": unit})
    if not any(p["name"].lower() == lbl.lower() for p in data["products"]):
        data["products"].append({"id": len(data["products"]) + 100 + len(lbl), "name": lbl, "factor": factor, "unit": unit, "results": {}})
    save_data(data)
    return jsonify(data)

@app.route("/api/del_fav", methods=["POST"])
def api_del_fav():
    data = load_data()
    idx = request.json.get("idx", -1)
    if 0 <= idx < len(data["favorites"]): data["favorites"].pop(idx)
    save_data(data)
    return jsonify(data)

@app.route("/api/del_prod", methods=["POST"])
def api_del_prod():
    data = load_data()
    pid = request.json.get("id")
    data["products"] = [p for p in data["products"] if p["id"] != pid]
    save_data(data)
    return jsonify(data)

@app.route("/api/toggle_store", methods=["POST"])
def api_toggle_store():
    data = load_data()
    sid = request.json.get("id")
    for s in data["stores"]:
        if s["id"] == sid: s["active"] = not s["active"]
    save_data(data)
    return jsonify(data)

@app.route("/api/edit_price", methods=["POST"])
def api_edit_price():
    data = load_data()
    pid, sid, raw = request.json.get("pid"), request.json.get("sid"), request.json.get("raw", "")
    m_price = re.search(r'(\d+(?:[.,]\d+)?)', raw)
    if not m_price: return jsonify(data)
    paid = float(m_price.group(1).replace(",", "."))
    rest = raw[m_price.end():].strip()
    for p in data["products"]:
        if p["id"] == pid:
            if rest:
                factor, unit, cond = parse_qty(rest)
            else:
                factor, unit, cond = p.get("factor", 1.0), p.get("unit", "kg/L"), parse_qty(p["name"])[2]
            unit_price = round(paid / factor, 2) if factor > 0 else paid
            p["results"][sid] = {"label": f"{cond} • {paid:.2f} €", "unit_price": unit_price, "unit": unit}
    save_data(data)
    return jsonify(data)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
