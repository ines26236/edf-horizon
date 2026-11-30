"""Transforme les extractions brutes éCO2mix (ODRÉ / RTE) en jeux compacts pour l'appli.

Sources : eco2mix-national-cons-def (consolidé), eco2mix-national-tr (temps réel),
eco2mix-regional-cons-def. Les fichiers bruts sont dans data/raw/ (voir README).
"""
import json, calendar, os
from datetime import datetime, timezone
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.environ.get("DATA_OUT") or os.path.join(ROOT, "public", "data")
os.makedirs(OUT, exist_ok=True)

KEYS = ["c", "nuc", "eol", "sol", "hyd", "gaz", "fio", "cha", "bio", "co2", "ech", "pic", "creux"]

def load(name):
    with open(os.path.join(RAW, name), encoding="utf-8") as f:
        return json.load(f)["results"]

# --- Journalier : consolidé, puis temps réel pour les jours non couverts
daily = {}
for r in load("daily_def.json"):
    if r["d"] >= "2012-01-01" and r["c"] is not None:
        daily[r["d"]] = dict(r, src="def")
for r in load("daily_tr.json"):
    if r["d"] not in daily and r["c"] is not None:
        daily[r["d"]] = dict(r, src="tr")
days = sorted(daily)
# le dernier jour du temps réel est en cours (incomplet) : on l'écarte
if daily[days[-1]]["src"] == "tr":
    del daily[days[-1]]
    days = days[:-1]
last_day = days[-1]

def rnd(v, n=0):
    return None if v is None else round(v, n)

daily_rows = []
for d in days:
    r = daily[d]
    daily_rows.append([d] + [rnd(r[k]) if k != "co2" else rnd(r[k], 1) for k in KEYS] + [1 if r["src"] == "tr" else 0])

# --- Mensuel (moyenne des puissances journalières, MW) + énergie (TWh)
bym = defaultdict(list)
for d in days:
    bym[d[:7]].append(daily[d])
monthly = []
for ym in sorted(bym):
    rows = bym[ym]
    y, m = int(ym[:4]), int(ym[5:])
    ndays = calendar.monthrange(y, m)[1]
    avg = {k: sum((r[k] or 0) for r in rows) / len(rows) for k in KEYS if k not in ("pic", "creux")}
    monthly.append({
        "ym": ym,
        "complete": len(rows) == ndays,
        "days": len(rows),
        "twh": round(avg["c"] * ndays * 24 / 1e6, 3),
        "mw": {k: round(v, 1) for k, v in avg.items()},
        "pic": max(r["pic"] for r in rows),
        "tr": any(r["src"] == "tr" for r in rows),
    })

# --- Annuel (TWh par filière)
byy = defaultdict(list)
for d in days:
    byy[d[:4]].append(daily[d])
annual = []
for y in sorted(byy):
    rows = byy[y]
    e = {k: round(sum((r[k] or 0) for r in rows) * 24 / 1e6, 2) for k in ["c", "nuc", "eol", "sol", "hyd", "gaz", "fio", "cha", "bio", "ech"]}
    co2 = sum(r["co2"] for r in rows) / len(rows)
    annual.append({"y": int(y), "days": len(rows), "complete": len(rows) >= 365, "twh": e,
                   "co2": round(co2, 1), "pic": max(r["pic"] for r in rows)})

# --- Profil heure x mois (2021+)
profile = [[int(r["m"]), int(r["h"]), round(r["c"])] for r in load("profile.json")]

# --- Régions (MW moyens par an -> TWh)
regional = defaultdict(dict)
for r in load("regional.json"):
    y = int(r["y"])
    regional[r["code"]]["nom"] = r["r"]
    regional[r["code"]].setdefault("annees", {})[y] = {
        k: round((r[k] or 0) * 8.76 / 1000, 2) for k in ["c", "sol", "nuc", "hyd", "the", "bio", "ech"]
    }

meta = {"premier_jour": days[0], "dernier_jour": last_day,
        "source": "éCO2mix — RTE, via ODRÉ (opendata.reseaux-energies.fr)",
        "extrait_le": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}

def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))

dump("daily.json", {"cols": ["d"] + KEYS + ["tr"], "rows": daily_rows})
dump("monthly.json", monthly)
dump("annual.json", annual)
dump("profile.json", profile)
dump("regional.json", regional)
dump("meta.json", meta)

# Carte des régions : on ne garde que les 13 régions métropolitaines, coordonnées arrondies
# (les contours ne bougent pas : la tâche de la nuit, qui n'a pas le fichier source, garde la carte publiée)
GEO = os.path.join(RAW, "regions.geojson")
if os.path.exists(GEO):
    geo = json.load(open(GEO, encoding="utf-8"))
    def rcoords(c):
        return [rcoords(x) for x in c] if isinstance(c[0], list) else [round(c[0], 3), round(c[1], 3)]
    for f in geo["features"]:
        f["geometry"]["coordinates"] = rcoords(f["geometry"]["coordinates"])
    dump("regions.geo.json", geo)
print(f"{len(daily_rows)} jours ({days[0]} → {last_day}), {len(monthly)} mois, {len(annual)} années, {len(regional)} régions")
