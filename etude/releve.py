"""Relevé du marché des box Pokémon sur Vinted (annonces + vendeurs)."""
import json, os, re, time
import vinted_bot as v

RECHERCHES = ["box pokemon", "box mystere pokemon", "boite mystere pokemon", "mystery box pokemon",
              "box surprise pokemon", "box carte pokemon", "lot mystere pokemon", "pochette surprise pokemon"]
vin = v.Vinted()
base = "https://www.vinted.fr"
annonces, vendeurs = {}, {}
for q in RECHERCHES:
    params = {"order": "newest_first", "per_page": 96, "search_text": q}
    try:
        items = vin.search(base, params, set(), max_pages=3)
    except Exception as ex:
        print("erreur", q, ex); continue
    for it in items:
        t = v.norm(it.get("title") or "")
        if not re.search(r"(?<![a-z])(box|boite|mystere|mystery|surprise|pochette)(?![a-z])", t):
            continue
        if re.search(r"(?<![a-z])(booster box|display|etb|scelle|sealed|sigillato|switch|ds|jeu|figurine|peluche|peluches|gomme|gommes|chiikawa|sanrio|funko|lego|poster|vetement|t shirt|sweat|pyjama|plush|blind box|elite trainer|coffret dresseur)(?![a-z])", t):
            continue
        iid = str(it.get("id"))
        u = it.get("user") or {}
        annonces[iid] = {
            "titre": it.get("title"), "prix": v.amount(it.get("price")), "total": v.amount(it.get("total_item_price")),
            "favoris": it.get("favourite_count"), "vues": it.get("view_count"), "promu": it.get("promoted"),
            "vendeur": u.get("id"), "login": u.get("login"), "url": it.get("url"), "recherche": q,
        }
        if u.get("id"):
            vendeurs.setdefault(str(u["id"]), {"login": u.get("login"), "annonces": 0})
            vendeurs[str(u["id"])]["annonces"] += 1
    time.sleep(2)
# profils des vendeurs (évaluations = ventes approximatives)
for uid, d in sorted(vendeurs.items(), key=lambda x: -x[1]["annonces"])[:220]:
    p = vin.user(base, uid) or {}
    d.update({k: p.get(k) for k in ("feedback_count", "feedback_reputation", "item_count", "country_iso_code",
                                    "positive_feedback_count", "given_item_count", "taken_item_count")})
    time.sleep(0.4)
snap = {"t": time.time(), "heure": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "annonces": annonces, "vendeurs": vendeurs}
os.makedirs("releves", exist_ok=True)
json.dump(snap, open(f"releves/releve_{int(time.time())}.json", "w"), ensure_ascii=False)
print(len(annonces), "annonces de box,", len(vendeurs), "vendeurs")
