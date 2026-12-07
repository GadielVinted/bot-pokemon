"""Fusionne l'état local (seen.json, cache_prix.json) avec celui déjà poussé par un autre run.
Usage : python fusion.py <dossier_avec_nos_fichiers>   (à lancer dans le dépôt à jour)"""
import json, os, sys, time

def est_alerte(x):
    return isinstance(x, list) and len(x) == 2 and all(isinstance(v, (int, float)) for v in x) and x[0] > 1e9


def fus(a, b):  # a = nous, b = dépôt
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(b)
        for k, v in a.items():
            out[k] = fus(v, b[k]) if k in b else v
        return out
    if isinstance(a, list) and isinstance(b, list):
        if est_alerte(a) or est_alerte(b):
            # [heure d'envoi, prix] : on garde le plus récent ; les concaténer cassait l'anti-doublon
            return max((x for x in (a, b) if est_alerte(x)), key=lambda x: x[0])
        vus = set(json.dumps(x, sort_keys=True) for x in a)
        return [x for x in b if json.dumps(x, sort_keys=True) not in vus] + a
    return a

src = sys.argv[1]
for f in ("seen.json", "cache_prix.json", "feedback.json"):
    p = os.path.join(src, f)
    if not os.path.exists(p):
        continue
    nous = json.load(open(p))
    try:
        depot = json.load(open(f))
    except Exception:
        depot = None
    res = fus(nous, depot) if depot is not None else nous
    if f == "cache_prix.json" and isinstance(res.get("cartes"), dict):
        # même règle que CardCatalog.prune : sans ça, la fusion remettait les vieilles cotes et le fichier dépassait 100 Mo
        now = time.time()
        res["cartes"] = {k: v for k, v in res["cartes"].items()
                         if isinstance(v, dict) and now - v.get("t", 0) < (86400 if v.get("d") else 7 * 86400)}
    json.dump(res, open(f, "w"), ensure_ascii=False, separators=(",", ":"))
    print("fusionné", f)
