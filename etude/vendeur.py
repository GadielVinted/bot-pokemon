"""Analyse ponctuelle d'un vendeur Vinted : profil, avis (≈ ventes) et dressing. Usage : LOGIN=xxx python etude/vendeur.py"""
import json, os, re, time
import vinted_bot as vb

BASE = "https://www.vinted.fr"
LOGIN = os.environ.get("LOGIN", "").strip()
v = vb.Vinted()
out = {"login": LOGIN}


def essai(label, fn):
    try:
        r = fn()
        print(f"  {label} : ok")
        return r
    except Exception as ex:
        print(f"  {label} : échec {str(ex)[:150]}")
        return None


uid = os.environ.get("USER_ID", "").strip() or None
if not uid:
    for label, fn in [
        ("api users search", lambda: v._api_get(BASE, "/api/v2/users", {"search_text": LOGIN, "per_page": 20})),
        ("www users search", lambda: v._get(BASE, "/api/v2/users", {"search_text": LOGIN, "per_page": 20})),
    ]:
        d = essai(label, fn) or {}
        for u in d.get("users") or []:
            if (u.get("login") or "").lower() == LOGIN.lower():
                uid = u.get("id"); break
        if uid:
            break
if not uid:
    s, _, _ = v._session(BASE)
    for path in [f"/member/general/search?search_text={LOGIN}", f"/catalog?search_text={LOGIN}"]:
        r = essai("html " + path, lambda: s.get(BASE + path, timeout=20))
        if r is not None:
            m = re.search(r'"id\\?":(\d+),\\?"login\\?":\\?"' + re.escape(LOGIN) + r'\\?"', r.text, re.I) or \
                re.search(r'/member/(\d+)-' + re.escape(LOGIN.lower()), r.text, re.I)
            if m:
                uid = m.group(1); break
print("ID vendeur :", uid)
if not uid:
    raise SystemExit("vendeur introuvable")

prof = essai("profil", lambda: v._api_get(BASE, f"/api/v2/users/{uid}")) or essai("profil www", lambda: v._get(BASE, f"/api/v2/users/{uid}")) or {}
u = prof.get("user") or {}
out["profil"] = {k: u.get(k) for k in ["id", "login", "feedback_count", "positive_feedback_count", "feedback_reputation",
                                      "item_count", "given_item_count", "taken_item_count", "created_at", "last_loged_on_ts",
                                      "city", "country_title", "followers_count", "total_items_count"]}
print("PROFIL", json.dumps(out["profil"], ensure_ascii=False))

avis = []
for page in range(1, 11):
    d = essai(f"avis p{page}", lambda: v._api_get(BASE, "/api/v2/user_feedbacks", {"user_id": uid, "page": page, "per_page": 100, "by": "all"})) \
        or essai(f"avis www p{page}", lambda: v._get(BASE, "/api/v2/user_feedbacks", {"user_id": uid, "page": page, "per_page": 100, "by": "all"})) or {}
    fb = d.get("user_feedbacks") or []
    if page == 1 and fb:
        print("BRUT_AVIS", json.dumps(fb[:3], ensure_ascii=False)[:3000])
    for f in fb:
        avis.append({"date": f.get("created_at_ts") or f.get("created_at"), "note": f.get("rating"), "texte": (f.get("feedback") or "")[:200],
                     "item": (f.get("item") or {}).get("title") if isinstance(f.get("item"), dict) else f.get("item_title"),
                     "auto": f.get("system_feedback") or f.get("is_system"), "item_id": f.get("item_id"), "role": f.get("feedback_rate") ,
                     "type": f.get("type") or f.get("feedback_type"), "de": (f.get("user") or {}).get("login") if isinstance(f.get("user"), dict) else None})
    if len(fb) < 100:
        break
    time.sleep(2)
print("NB_AVIS", len(avis))
for a in avis:
    print("AVIS", json.dumps(a, ensure_ascii=False))

items = []
for page in range(1, 11):
    d = essai(f"dressing p{page}", lambda: v._api_get(BASE, f"/api/v2/wardrobe/{uid}/items", {"page": page, "per_page": 96, "order": "newest_first"})) \
        or essai(f"dressing www p{page}", lambda: v._get(BASE, f"/api/v2/wardrobe/{uid}/items", {"page": page, "per_page": 96, "order": "newest_first"})) or {}
    its = d.get("items") or []
    for i in its:
        p = i.get("price")
        items.append({"id": i.get("id"), "titre": i.get("title"), "prix": p.get("amount") if isinstance(p, dict) else p,
                      "vendu": i.get("is_closed") or i.get("is_sold"), "reserve": i.get("is_reserved"), "statut": i.get("item_closing_action") or i.get("status"),
                      "favoris": i.get("favourite_count"), "vues": i.get("view_count"),
                      "cree": i.get("created_at_ts") or (i.get("photo") or {}).get("high_resolution", {}).get("timestamp") if isinstance(i.get("photo"), dict) else i.get("created_at_ts")})
    if len(its) < 96:
        break
    time.sleep(2)
print("NB_ITEMS", len(items))
if items:
    print("BRUT_ITEM", json.dumps(d.get("items", [{}])[:1], ensure_ascii=False)[:3000])
for i in items:
    print("ITEM", json.dumps(i, ensure_ascii=False))

# prix et titre des articles évalués récemment (pages d'articles vendus encore en ligne)
s, _, _ = v._session(BASE)
for a in avis:
    if not a.get("item_id") or (a.get("date") or "") < os.environ.get("DEPUIS", "2026-10-01"):
        continue
    if os.environ.get("IDS") and str(a["item_id"]) not in os.environ["IDS"].split(","):
        continue
    info = {"item_id": a["item_id"], "date": a["date"]}
    try:
        r = s.get(f"{BASE}/items/{a['item_id']}", timeout=20, headers={"Accept": "text/html"})
        info["code"] = r.status_code
        head = r.text[:400000]
        for k, pat in [("titre", r'property="og:title"[^>]+content="([^"]*)"|content="([^"]*)"[^>]+property="og:title"'),
                       ("prix", r'itemprop="price"[^>]*content="([\d.]+)"|product:price:amount"[^>]*content="([\d.]+)"|\\?"price\\?":\{\\?"amount\\?":\\?"([\d.]+)'),
                       ("vendeur", r'"user_id\\?"\s*:\s*(\d+)')]:
            m = re.search(pat, head)
            if m:
                info[k] = next(g for g in m.groups() if g)
    except Exception as ex:
        info["err"] = str(ex)[:80]
    print("ART", json.dumps(info, ensure_ascii=False))
    time.sleep(float(os.environ.get('PAUSE', '1.5')))
    if info.get('code') == 429:
        time.sleep(30)
