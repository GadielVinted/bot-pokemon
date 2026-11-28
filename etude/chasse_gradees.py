"""Chasse aux cartes gradées FR/JP note >= 9 + photos des meilleures candidates."""
import json, os, re, time
import vinted_bot as v

RECH = ["psa 10 pokemon", "pca 10 pokemon", "pokemon psa 9", "pokemon pca 9", "carte gradée pokemon", "lot carte gradée pokemon",
        "pokemon collect aura", "pokemon cgc 10", "psa 10 japonaise pokemon", "pca 10 japonaise", "lot psa pokemon", "lot pca pokemon",
        "pokemon gradée fr", "dracaufeu psa", "pikachu psa", "noctali psa", "mew psa", "lugia psa", "pokemon bgs"]
vin = v.Vinted(); base = "https://www.vinted.fr"
cands = {}
for q in RECH:
    try:
        items = vin.search(base, {"order": "newest_first", "per_page": 96, "search_text": q}, set(), max_pages=2)
    except Exception as ex:
        print("erreur", q, ex); continue
    for it in items:
        t = v.norm(it.get("title") or "")
        if not v.find_words(t, v.GRADEE_MOTS):
            continue
        notes = [float(m.group(2).replace(",", ".")) for m in v.GRADE_RE.finditer(t.replace("9 5", "9.5"))]
        notes = [n for n in notes if n <= 10]
        if not notes or min(notes) < 9:
            continue
        lang, _ = v.detect_language(t)
        if lang not in (None, "fr", "ja"):
            continue
        photos = [p.get("full_size_url") or p.get("url") for p in (it.get("photos") or []) if isinstance(p, dict)]
        cands[str(it["id"])] = {"titre": it.get("title"), "prix": v.amount(it.get("price")), "total": v.amount(it.get("total_item_price")),
                                "notes": notes, "langue": lang, "url": it.get("url"), "favoris": it.get("favourite_count"),
                                "vendeur": (it.get("user") or {}).get("id"), "login": (it.get("user") or {}).get("login"),
                                "photos": [p for p in photos if p][:4], "recherche": q, "vu": time.strftime("%H:%M", time.gmtime())}
    time.sleep(1.5)
os.makedirs("chasse/photos", exist_ok=True)
# fusion avec les candidates déjà connues (passées en argument via le fichier existant)
anc = {}
if os.path.exists("chasse_prec.json") and os.path.getsize("chasse_prec.json") > 0:
    anc = json.load(open("chasse_prec.json"))
anc.update(cands)
# profils vendeurs + photos des nouvelles candidates (max 40 par passage)
def priorite(k):
    c = anc[k]; t = (c["titre"] or "").lower()
    soc = 0 if any(x in t for x in ("psa", "cgc", "bgs")) else 1
    return (0 if c["langue"] in ("fr", "ja") else 1, soc, -max(c["notes"]), c["total"] or 999)
nouv = sorted([k for k in anc if not os.path.exists(f"chasse_prec_photos/{k}") and anc[k]["langue"] in ("fr", "ja")],
              key=priorite)[:45]
for k in nouv:
    c = anc[k]
    if c.get("vendeur"):
        p = vin.user(base, c["vendeur"]) or {}
        c["vendeur_eval"] = p.get("feedback_count"); c["vendeur_note"] = p.get("feedback_reputation"); c["pays"] = p.get("country_iso_code")
    for i, u in enumerate(c["photos"][:3]):
        try:
            r = v.requests.get(u, timeout=20, headers={"User-Agent": v.HEADERS["User-Agent"]})
            if r.ok and len(r.content) < 3_000_000:
                os.makedirs(f"chasse/photos/{k}", exist_ok=True)
                open(f"chasse/photos/{k}/{i}.jpg", "wb").write(r.content)
        except Exception:
            pass
    time.sleep(0.5)
json.dump(anc, open("chasse/candidates.json", "w"), ensure_ascii=False, indent=1)
print(len(cands), "candidates ce passage,", len(anc), "au total,", len(nouv), "nouvelles avec photos")
