"""Télécharge les données brutes dans data/raw/ — à lancer avant prepare_data.py et prepare_corse.py.

Sources publiques, sans compte ni clé :
- éCO2mix de RTE, via ODRÉ (odre.opendatasoft.com, API Explore v2.1), agrégé côté serveur (jours en UTC) ;
- open data d'EDF pour la Corse (opendata.edf.fr, API data-fair).

Bibliothèque standard seulement : tourne tel quel dans la tâche GitHub de chaque nuit.
Une source qui ne répond pas fait échouer le script : on ne publie jamais des données à moitié téléchargées.
"""
import csv, json, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
ODRE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
EDF = "https://opendata.edf.fr/data-fair/api/v1/datasets"


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "edf-horizon/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except Exception as e:  # réseau ou 5xx : on réessaie
            if i == tries - 1:
                raise SystemExit(f"échec : {url}\n{e}")
            time.sleep(5 * (i + 1))


def odre(dataset, select, group_by, where=None):
    q = {"select": select, "group_by": group_by, "timezone": "UTC", "limit": -1}
    if where:
        q["where"] = where
    # limit=-1 n'est pas admis par /records : on passe par l'export JSON, sans plafond
    url = f"{ODRE}/{dataset}/exports/json?" + urllib.parse.urlencode(q)
    return get(url)


def save_json(name, results):
    if not results:
        raise SystemExit(f"{name} : aucune ligne reçue")
    with open(os.path.join(RAW, name), "w", encoding="utf-8") as f:
        json.dump({"total_count": len(results), "results": results}, f, ensure_ascii=False)
    print(f"{name} : {len(results)} lignes")


def edf(dataset, name):
    url = f"{EDF}/{dataset}/lines?size=5000"
    rows = []
    while url:
        page = get(url)
        rows += page["results"]
        url = page.get("next")
    if not rows:
        raise SystemExit(f"corse/{name} : aucune ligne reçue")
    # colonnes dans l'ordre du schéma, sous leur nom d'origine (celui de l'export CSV : « part_enr_ »)
    schema = [c for c in get(f"{EDF}/{dataset}")["schema"] if not c["key"].startswith("_")]
    with open(os.path.join(RAW, "corse", name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_NONNUMERIC)
        w.writerow([c.get("x-originalName") or c["key"] for c in schema])
        for r in rows:
            w.writerow(["" if r.get(c["key"]) is None else r[c["key"]] for c in schema])
    print(f"corse/{name} : {len(rows)} lignes")


NAT = ("avg(consommation) as c, avg(nucleaire) as nuc, avg(eolien) as eol, avg(solaire) as sol, "
       "avg(hydraulique) as hyd, avg(gaz) as gaz, avg(fioul) as fio, avg(charbon) as cha, "
       "avg(bioenergies) as bio, avg(taux_co2) as co2, avg(ech_physiques) as ech, max(consommation) as pic")
DAY = 'date_format(date_heure,"yyyy-MM-dd") as d'
MONTH = 'date_format(date_heure,"yyyy-MM") as ym'


def main():
    os.makedirs(os.path.join(RAW, "corse"), exist_ok=True)

    # --- France (RTE)
    daily = "d, " + NAT + ", min(consommation) as creux"
    save_json("daily_def.json", odre("eco2mix-national-cons-def", daily, DAY))
    save_json("daily_tr.json", odre("eco2mix-national-tr", daily, DAY))
    save_json("monthly_def.json", odre("eco2mix-national-cons-def", "ym, " + NAT, MONTH))
    save_json("profile.json", odre(
        "eco2mix-national-cons-def", "m, h, avg(consommation) as c",
        'date_format(date_heure,"MM") as m, date_format(date_heure,"HH") as h', "date_heure>='2021-01-01'"))
    save_json("regional.json", odre(
        "eco2mix-regional-cons-def",
        "r, code, y, avg(consommation) as c, avg(solaire) as sol, avg(nucleaire) as nuc, "
        "avg(hydraulique) as hyd, avg(thermique) as the, avg(bioenergies) as bio, avg(ech_physiques) as ech",
        'libelle_region as r, code_insee_region as code, date_format(date_heure,"yyyy") as y'))

    # --- Corse (EDF)
    edf("p57z3vkij2q8njk2z74ih-ne", "horaire.csv")
    edf("k18y10din3b036hq9tt7puwn", "temps-reel.csv")
    edf("98-2cczg8va3m84w8fiicd-l", "annuel.csv")
    edf("au6jf6py-06by0-lp6vxtdnc", "co2.csv")
    edf("309bjtsvjfa764dfu9l0xgtf", "communes.csv")


if __name__ == "__main__":
    sys.exit(main())
