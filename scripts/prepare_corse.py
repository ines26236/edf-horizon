"""Données électriques de la Corse — open data EDF (opendata.edf.fr, API data-fair).

Jeux : production par filière au pas horaire 2019-2024 (p57z3vkij2q8njk2z74ih-ne),
temps réel 14 jours (k18y10din3b036hq9tt7puwn), production annuelle (98-2cczg8va3m84w8fiicd-l),
émissions de CO2 (au6jf6py-06by0-lp6vxtdnc), consommation par commune (309bjtsvjfa764dfu9l0xgtf).
La Corse n'étant pas interconnectée au réseau continental, la production totale (câbles compris)
est la charge que le réseau insulaire doit servir.
"""
import csv, json, os, calendar
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "corse")
OUT = os.environ.get("DATA_OUT") or os.path.join(ROOT, "public", "data")
PARIS = ZoneInfo("Europe/Paris")

def rows(name):
    with open(os.path.join(RAW, name), encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)

def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0

KEYS = ["tot", "hyd", "eol", "bio", "sol", "the", "imp"]

# --------------------------------------------------------------- horaire 2019-2024
hourly = []
for r in rows("horaire.csv"):
    tot = num(r["production_totale_mw"])
    if tot <= 0:  # 3 heures nulles au changement d'heure
        continue
    t = datetime.fromisoformat(r["date_heure"]).astimezone(PARIS)
    if not 2019 <= t.year <= 2024:  # heure locale : on écarte l'heure qui déborde sur 2025
        continue
    hourly.append((t, {
        "tot": tot,
        "hyd": num(r["hydraulique_mw"]) + num(r["micro_hydraulique_mw"]),
        "eol": max(0, num(r["eolien_mw"])),
        "bio": num(r["bioenergies_mw"]),
        "sol": max(0, num(r["photovoltaique_mw"])),
        "the": num(r["thermique_mw"]),
        "imp": num(r["importations_mw"]),
    }))

def avg(lst):
    return {k: round(sum(x[k] for x in lst) / len(lst), 1) for k in KEYS}

byday = defaultdict(list)
bymonth = defaultdict(list)
prof = defaultdict(list)
for t, v in hourly:
    byday[t.strftime("%Y-%m-%d")].append(v)
    bymonth[t.strftime("%Y-%m")].append(v)
    prof[(t.month, t.hour)].append(v["tot"])

daily = [[d] + [avg(byday[d])[k] for k in KEYS] + [round(max(x["tot"] for x in byday[d]))] for d in sorted(byday)]
monthly = []
for ym in sorted(bymonth):
    a = avg(bymonth[ym])
    y, m = int(ym[:4]), int(ym[5:])
    monthly.append({"ym": ym, "mw": a, "gwh": round(a["tot"] * calendar.monthrange(y, m)[1] * 24 / 1000, 1)})
profile = [[m, h, round(sum(v) / len(v), 1)] for (m, h), v in sorted(prof.items())]
peak_t, peak_v = max(hourly, key=lambda x: x[1]["tot"])

# --------------------------------------------------------------- annuel + CO2
co2 = {int(r["annee"]): num(r["emissions_realisees_kt"]) for r in rows("co2.csv")}
annual = []
for r in rows("annuel.csv"):
    y = int(r["annee_prod"])
    g = lambda k: round(num(r[k]) / 1000, 1)  # MWh -> GWh
    tot = g("total")
    annual.append({
        "y": y, "tot": tot,
        "hyd": g("hydraulique"), "eol": g("eolien"), "bio": g("bioenergie"), "sol": g("solaire_photovoltaique"),
        "the": round(g("moteurs_diesel") + g("turbines_a_combustion_fioul"), 1), "imp": g("liaisons"),
        "enr": round(num(r["part_enr_"]), 1),
        "co2kt": co2.get(y), "gkwh": round(co2[y] * 1000 / tot, 0) if y in co2 else None,
    })
co2_series = [{"y": y, "kt": v} for y, v in sorted(co2.items())]

annual.sort(key=lambda x: x["y"])

# --------------------------------------------------------------- temps réel (14 jours, 15 min)
rt = []
for r in rows("temps-reel.csv"):
    rt.append([r["date"][:16], round(num(r["total"]), 1), round(num(r["hydraulique"]) + num(r["micro_hydro"]), 1), round(max(0, num(r["eolien"])), 1),
               round(num(r["bioenergies"]), 1), round(max(0, num(r["photovoltaique"])), 1), round(num(r["moteur_diesel"]) + num(r["tac"]), 1), round(num(r["liaisons"]), 1)])
rt.sort(key=lambda x: x[0])  # l'API ne garantit pas l'ordre

# --------------------------------------------------------------- communes (dernière année)
com = defaultdict(float)
sect = defaultdict(float)
last = max(int(r["annee"]) for r in rows("communes.csv"))
for r in rows("communes.csv"):
    if int(r["annee"]) != last:
        continue
    com[r["commune"].title()] += num(r["consommation_mwh"])
    sect[r["secteur"]] += num(r["consommation_mwh"])
top = sorted(com.items(), key=lambda x: -x[1])
communes = {"annee": last, "total_gwh": round(sum(com.values()) / 1000, 1), "nb": len(com),
            "top": [[n, round(v / 1000, 1)] for n, v in top[:12]],
            "secteurs": [[s, round(v / 1000, 1)] for s, v in sorted(sect.items(), key=lambda x: -x[1])]}

out = {
    "source": "EDF — open data Corse (opendata.edf.fr)",
    "cols": ["d"] + KEYS + ["pic"],
    "daily": daily, "monthly": monthly, "annual": annual, "co2": co2_series, "profile": profile,
    "peak": {"t": peak_t.strftime("%Y-%m-%d %H:00"), "mw": round(peak_v["tot"])},
    "realtime": {"cols": ["t"] + KEYS, "rows": rt}, "communes": communes,
}
with open(os.path.join(OUT, "corse.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
print(f"Corse : {len(hourly)} heures, {len(daily)} jours, {len(monthly)} mois, {len(rt)} quarts d'heure temps réel, {communes['nb']} communes ({last})")
print("pic", out["peak"], "dernier annuel", annual[-1])
print("communes", communes["top"][:4], communes["secteurs"])
