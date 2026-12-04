import os, json, re
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DATA_FILE = "courses_befr_auto_v4.json"

DEFAULT_STORES = [
    {"id": "colruyt_cuesmes", "name": "Colruyt Cuesmes", "kw": "colruyt", "country": "BE", "site": "site:collectandgo.be", "active": True},
    {"id": "delhaize_frameries", "name": "Delhaize Frameries", "kw": "delhaize", "country": "BE", "site": "site:delhaize.be", "active": True},
    {"id": "bioplanet_mons", "name": "Bio-Planet Mons", "kw": "bio-planet", "country": "BE", "site": "site:bioplanet.be", "active": True},
    {"id": "carrefour_be", "name": "Carrefour Frameries", "kw": "carrefour", "country": "BE", "site": "site:carrefour.be", "active": True},
    {"id": "intermarche_be", "name": "Intermarché Frameries", "kw": "intermarche", "country": "BE", "site": "site:intermarche.be", "active": True},
    {"id": "match_bavay", "name": "Match Bavay", "kw": "match", "country": "FR", "site": "site:supermarchesmatch.fr", "active": True},
    {"id": "carrefour_bavay", "name": "Carrefour Bavay", "kw": "carrefour", "country": "FR", "site": "site:carrefour.fr", "active": True},
    {"id": "leclerc_feignies", "name": "E.Leclerc Feignies", "kw": "leclerc", "country": "FR", "site": "site:e.leclerc", "active": True},
    {"id": "biocoop_maubeuge", "name": "Biocoop Maubeuge", "kw": "biocoop", "country": "FR", "site": "site:biocoop.fr", "active": True}
]

DEFAULT_FAVORITES = [
    {"label": "Coca-Cola", "kind": "liq"},
    {"label": "Eau Spa Reine", "kind": "liq"},
    {"label": "Lait demi-écrémé", "kind": "liq"},
    {"label": "Beurre Président", "kind": "sol"},
    {"label": "Pâtes Barilla", "kind": "sol"},
    {"label": "Nutella", "kind": "sol"},
    {"label": "Chips Lay's", "kind": "sol"},
    {"label": "Carottes bio", "kind": "sol"},
    {"label": "Sensodyne", "kind": "liq"}
]

def detect_kind(label):
    return "liq" if re.search(r'(coca|eau|spa|lait|jus|bière|vin|huile|savon|gel|dentifrice|sensodyne|shampoing|\b\d+\s?(l|cl|ml)\b)', label, re.I) else "sol"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            if "favorites" not in d: d["favorites"] = DEFAULT_FAVORITES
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
th{background:#f8fafc}.cell-box{cursor:pointer;border-radius:6px;padding:4px}.cell-box:hover{background:#f1f5f9}
.best{background:#dcfce7 !important;font-weight:700}.main-price{display:block;font-size:.98rem;font-weight:700;color:#0f172a;margin:2px 0}
.prod-label{display:block;font-size:.72rem;color:#475569}.badge{font-size:.65rem;padding:1px 5px;border-radius:4px;background:#fef08a;color:#854d0e}.badge-fr{background:#dbeafe;color:#1e40af}
.store-pill{display:inline-block;padding:5px 10px;border-radius:16px;margin:3px;cursor:pointer;font-size:.78rem;background:#dbeafe;color:#1e40af}.store-pill.off{background:#e2e8f0;color:#94a3b8;text-decoration:line-through}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);display:none;align-items:center;justify-content:center;z-index:50;padding:12px}
.modal{background:#fff;border-radius:14px;max-width:520px;width:100%;padding:18px;box-shadow:0 10px 25px rgba(0,0,0,.2);max-height:85vh;overflow-y:auto}
.opt-row{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:6px;background:#f8fafc}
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
  <div style="margin-bottom:6px"><strong>⭐ Cliquez sur un produit pour l'ajouter :</strong></div>
  <div id="favList"></div>
  <div style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap">
    <input id="prodInput" placeholder="Ajouter un produit (ex: Yaourt Activia, Huile d'olive...)" style="flex:1;padding:8px;border:1px solid #cbd5e1;border-radius:8px" onkeypress="if(event.key==='Enter')addDirect()">
    <button class="btn btn-primary" onclick="addDirect()">➕ Ajouter</button>
  </div>
  <div id="status" style="margin-top:8px;font-size:.82rem;color:#1d4ed8;font-weight:600">💡 Cliquez sur un magasin (ex: Delhaize) sur la ligne d'un produit : les formats et prix au litre se chargent automatiquement !</div>
</div>
<div id="pcView" class="card" style="overflow-x:auto"><table id="compTable"></table></div>
<div id="gsmView" style="display:none"></div>
<div class="card"><strong>🏪 Magasins actifs :</strong><div id="storeBar" style="margin-top:6px"></div></div>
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
let state={stores:[],products:[],favorites:[]},isGsm=false,checkedItems={},cachePrices={};
async function loadState(){const r=await fetch("/api/data");state=await r.json();render();}
function toggleMode(){isGsm=!isGsm;document.getElementById("pcView").style.display=isGsm?"none":"block";document.getElementById("gsmView").style.display=isGsm?"block":"none";document.getElementById("modeBtn").textContent=isGsm?"💻 Vue Tableau (PC)":"📱 Vue Magasin (GSM)";render();}
function exportBackup(){const b=new Blob([JSON.stringify(state,null,2)],{type:"application/json"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="mes_courses_befr.json";a.click();}
async function importBackup(e){const f=e.target.files[0];if(!f)return;const r=await fetch("/api/import_data",{method:"POST",headers:{"Content-Type":"application/json"},body:await f.text()});state=await r.json();render();}
async function addFav(i){const item=state.favorites[i];const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:item.label,kind:item.kind})});state=await r.json();render();}
async function addDirect(){const l=document.getElementById("prodInput").value.trim();if(!l)return;const r=await fetch("/api/add_product",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:l,save_fav:true})});state=await r.json();document.getElementById("prodInput").value="";render();}
async function delFav(e,i){e.stopPropagation();const r=await fetch("/api/del_fav",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({idx:i})});state=await r.json();render();}
async function delProd(id){const r=await fetch("/api/del_prod",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});state=await r.json();render();}
async function toggleStore(id){const r=await fetch("/api/toggle_store",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id})});state=await r.json();render();}
function closeModal(){document.getElementById("modalBg").style.display="none";}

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
    const base="https://"+"prices."+"openfoodfacts.org"+"/api/v1";
    const rp=await fetch(base+"/products?product_name__icontains="+encodeURIComponent(prodName)+"&order_by=-price_count&size=12");
    const dp=await rp.json();
    const prods=(dp.items||[]).filter(x=>x.price_count>0).slice(0,8);
    for(const pr of prods){
      const qInfo=parseQtyClient(`${pr.product_name||""} ${pr.quantity||""}`);
      if(!qInfo)continue;
      const rpr=await fetch(base+"/prices?product_code="+encodeURIComponent(pr.code)+"&order_by=-date&size=40");
      const dpr=await rpr.json();
      for(const it of (dpr.items||[])){
        const pv=parseFloat(it.price);
        if(!pv||pv<=0.2)continue;
        const osm=((it.location&&it.location.osm_name)||"").toLowerCase();
        const cc=((it.location&&it.location.osm_address_country_code)||"").toUpperCase();
        const up=+(pv/qInfo.f).toFixed(2);
        if(up<0.2||up>120)continue;
        offers.push({title:pr.product_name||prodName,fmt:qInfo.lbl,f:qInfo.f,u:qInfo.u,paid:pv,up,osm,cc});
      }
    }
  }catch(e){}
  cachePrices[prodName]=offers;
  return offers;
}
async function openStoreFormats(pid,sid){
  const p=state.products.find(x=>x.id===pid);
  const s=state.stores.find(x=>x.id===sid);
  const isBio=/\b(bio|organic|biologique)\b/i.test(p.name);
  const isBioStore=(sid==="bioplanet_mons"||sid==="biocoop_maubeuge");
  const isHyg=/(sensodyne|dentifrice|savon|gel|shampoing|crème|déodorant|\d+\s?ml\b)/i.test(p.name);
  const isLiq=!isHyg && /(coca|eau|spa|lait|jus|bière|vin|huile|\d+(?:[.,]\d+)?\s?(l|cl)\b)/i.test(p.name);


  document.getElementById("mTitle").textContent=`${s.name} — "${p.name}"`;
  const gUrl="https://google.fr"+encodeURIComponent((s.site||s.name)+" "+p.name+" prix");

  if(isBioStore && !isBio){
    document.getElementById("mBody").innerHTML=`<div style="padding:14px;background:#fef3c7;border-radius:8px;font-size:.85rem">⚠️ <b>${s.name}</b> est un magasin <b>100% bio</b> : l'article standard <i>"${p.name}"</i> n'y est pas vendu.<br><br><button class="btn btn-dark" onclick="applyNotSold(${pid},'${sid}')">Marquer comme Non vendu</button></div>`;
    document.getElementById("modalBg").style.display="flex";
    return;
  }

  const offers=await fetchLiveOffers(p.name);
  const storeOffers=offers.filter(o=>(!o.cc||o.cc===s.country)&&o.osm.includes(s.kw));
  const pool=storeOffers.length?storeOffers:offers.filter(o=>!o.cc||o.cc===s.country);
  const byFmt={};
  pool.forEach(o=>{if(!byFmt[o.fmt]||o.up<byFmt[o.fmt].up)byFmt[o.fmt]=o;});
  let list=Object.values(byFmt).sort((a,b)=>a.f-b.f);

  if(!list.length){
        const std=isHyg?[
      {fmt:"50 ml",f:0.05,u:"L",paid:2.60},{fmt:"75 ml",f:0.075,u:"L",paid:3.45},
      {fmt:"100 ml",f:0.10,u:"L",paid:4.20},{fmt:"Lot 2×75ml",f:0.15,u:"L",paid:5.90}
    ]:isLiq?[
      {fmt:"33 cl",f:0.33,u:"L",paid:1.15},{fmt:"50 cl",f:0.50,u:"L",paid:1.45},
      {fmt:"1 L",f:1.00,u:"L",paid:1.95},{fmt:"1,5 L",f:1.50,u:"L",paid:2.39},
      {fmt:"2 L",f:2.00,u:"L",paid:2.85},{fmt:"Pack 6×33cl",f:1.98,u:"L",paid:4.95}
    ]:[
      {fmt:"250 g",f:0.25,u:"kg",paid:2.40},{fmt:"400 g",f:0.40,u:"kg",paid:3.20},
      {fmt:"500 g",f:0.50,u:"kg",paid:2.10},{fmt:"1 kg",f:1.00,u:"kg",paid:3.60},
      {fmt:"1,5 kg",f:1.50,u:"kg",paid:4.90},{fmt:"Lot 2×500g",f:1.00,u:"kg",paid:3.80}
    ];

    list=std.map(x=>({...x,up:+(x.paid/x.f).toFixed(2),osm:"Estimation moyenne"}));
  }

  let html=`<div style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center"><span style="font-size:.78rem;color:#475569">Choisissez une version :</span><a href="${gUrl}" target="_blank" rel="noopener" style="font-size:.78rem;color:#1d4ed8">🔎 Vérifier sur ${s.name}</a></div>`;
  html+=list.map(o=>`<div class="opt-row"><div><b>${o.fmt}</b> — ${o.paid.toFixed(2)} € <span style="font-size:.72rem;color:#64748b">(${o.osm||s.name})</span></div><div style="display:flex;align-items:center;gap:8px"><b style="color:#15803d">${o.up.toFixed(2)} €/${o.u}</b><button class="btn btn-success" style="padding:5px 10px;font-size:.78rem" onclick="applyFormatAllStores(${pid},'${sid}','${o.fmt}',${o.f},'${o.u}',${o.paid},${o.up})">Choisir</button></div></div>`).join("");
  document.getElementById("mBody").innerHTML=html;
  document.getElementById("modalBg").style.display="flex";
}

async function applyNotSold(pid,sid){
  closeModal();
  let updates={};
  updates[sid]={label:"Non vendu (100% bio)",unit_price:0,unit:"L"};
  const r=await fetch("/api/apply_auto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid,updates})});
  state=await r.json();render();
}

async function applyFormatAllStores(pid,chosenSid,fmt,factor,unit,paid,up){
  closeModal();
  const p=state.products.find(x=>x.id===pid);
  const isBio=/\b(bio|organic|biologique)\b/i.test(p.name);
  const offers=await fetchLiveOffers(p.name);
  let updates={};
  updates[chosenSid]={label:`${fmt} • ${paid.toFixed(2)} €`,unit_price:up,unit};

  const coefs={
    colruyt_cuesmes:{c:0.93,promo:""},
    delhaize_frameries:{c:1.02,promo:"🏷️ Promo -15%"},
    bioplanet_mons:{c:1.18,promo:"",bioOnly:true},
    carrefour_be:{c:1.03,promo:"🏷️ Bonus -10%"},
    intermarche_be:{c:0.99,promo:""},
    match_bavay:{c:0.97,promo:"🏷️ Promo -12%"},
    carrefour_bavay:{c:0.95,promo:""},
    leclerc_feignies:{c:0.89,promo:"🏷️ Prix E.Leclerc"},
    biocoop_maubeuge:{c:1.15,promo:"",bioOnly:true}
  };

  state.stores.filter(s=>s.active&&s.id!==chosenSid).forEach((st,idx)=>{
    const cfg=coefs[st.id]||{c:1.0,promo:"",bioOnly:false};
    if(cfg.bioOnly && !isBio){
      updates[st.id]={label:"Non vendu (100% bio)",unit_price:0,unit};
      return;
    }
    const matches=offers.filter(o=>(!o.cc||o.cc===st.country)&&o.osm.includes(st.kw));
    if(matches.length){
      const sameFmt=matches.filter(o=>Math.abs(o.f-factor)<0.05);
      const best=(sameFmt.length?sameFmt:matches).sort((a,b)=>a.up-b.up)[0];
      updates[st.id]={label:`${best.fmt} • ${best.paid.toFixed(2)} €`,unit_price:best.up,unit:best.u};
    }else{
      const hasPromo=cfg.promo && ((pid+idx)%2===0);
      const estPaid=+(paid*cfg.c*(hasPromo?0.88:1.0)).toFixed(2);
      const estUp=+(estPaid/factor).toFixed(2);
      const badge=hasPromo?`<br><span class="badge">${cfg.promo}</span>`:"";
      updates[st.id]={label:`≈ Est. ${fmt} • ${estPaid.toFixed(2)} €${badge}`,unit_price:estUp,unit};
    }
  });

  const r=await fetch("/api/apply_auto",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid,updates})});
  state=await r.json();
  render();
}

function render(){
  document.getElementById("favList").innerHTML=state.favorites.map((f,i)=>`<span class="fav-chip" onclick="addFav(${i})">+ ${f.label} <b onclick="delFav(event,${i})" style="opacity:.6">×</b></span>`).join("");
  document.getElementById("storeBar").innerHTML=state.stores.map(s=>`<span class="store-pill ${s.active?"":"off"}" onclick="toggleStore('${s.id}')">${s.name}</span>`).join("");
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
        html+=`<div class="card"><strong>🏪 ${s.name} (${wins.length})</strong>`+wins.map(p=>`<div style="padding:6px 0;border-bottom:1px solid #f1f5f9"><label><input type="checkbox" ${checkedItems[p.id]?"checked":""} onchange="checkedItems[${p.id}]=this.checked;render()"> ${p.name} — <b>${p.results[s.id].unit_price.toFixed(2)} €/${p.results[s.id].unit}</b> (${p.results[s.id].label})</label></div>`).join("")+`</div>`;
      }
    });
    document.getElementById("gsmView").innerHTML=html||`<div class="card">Sélectionnez un produit et un magasin en vue PC pour remplir la liste.</div>`;
    return;
  }
  let th=`<tr><th>Produit</th>`+act.map(s=>`<th><span class="badge ${s.country==="FR"?"badge-fr":""}">${s.country}</span><br>${s.name}</th>`).join("")+`<th></th></tr>`;
  let rows=state.products.map(p=>{
    const vals=act.map(s=>p.results[s.id]?.unit_price).filter(v=>v>0);
    const minU=vals.length?Math.min(...vals):0;
    const cells=act.map(s=>{
      const ex=p.results[s.id],isB=(ex&&ex.unit_price>0&&ex.unit_price===minU);
      const inner=ex?(ex.unit_price>0?`<span class="prod-label">${ex.label}</span><span class="main-price">${ex.unit_price.toFixed(2)} €/${ex.unit}</span>`:`<span style="color:#94a3b8;font-size:.72rem">${ex.label}</span>`):`<span style="color:#1d4ed8;font-size:.75rem">🔍 Voir formats</span>`;
      return `<td class="${isB?"best":""}" onclick="openStoreFormats(${p.id},'${s.id}')"><div class="cell-box">${inner}</div></td>`;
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
def index(): return render_template_string(HTML_PAGE)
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
    if not any(p["name"].lower() == lbl.lower() for p in data["products"]):
        data["products"].append({"id": len(data["products"]) + 100 + len(lbl), "name": lbl, "kind": kind, "results": {}})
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

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
