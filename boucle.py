import os
import subprocess
import time

import vinted_bot

EXTRA = {
    "it": ["ita", "italia", "carta", "carte pokemon ita", "rara", "rare holo ita", "ascesa eroica",
           "destino", "scintille", "evoluzioni", "regno", "corona", "rivali", "fiamme", "ossidiana",
           "carta pokemon", "carte pokemon italiane", "italiane", "italiana", "condizioni", "spedizione",
           "ottime", "ottimo", "perfette", "perfetta", "perfetto", "vendo", "nuova", "spedisco",
           "scarta", "assegnate", "debolezza", "resistenza", "costo di ritirata"],
    "es": ["esp", "espana", "cartas", "destinos", "llamas", "estado", "envio", "perfecto", "nuevo",
           "nueva", "debilidad", "resistencia"],
    "de": ["ger", "deu", "karte", "karten", "selten", "deutsche", "zustand", "versand", "sehr gut",
           "schwache", "ruckzug"],
    "pt": ["por", "portugal", "brasil", "carta pokemon pt"],
    "ja": ["japanisch", "japanische", "giapponese", "giapponesi", "japones", "japonesa", "japans",
           "japanse", "japansk", "japonska"],
    "ko": ["koreanisch", "coreana", "coreano", "koreaans"],
    "zh": ["chinesisch", "cinese", "chino", "china", "chinees"],
}
for lang, mots in EXTRA.items():
    liste = vinted_bot.LANG_MOTS.setdefault(lang, [])
    for m in mots:
        if m not in liste:
            liste.append(m)

if os.environ.get("RAILWAY_ENVIRONMENT"):
    duree = float(os.environ.get("BOUCLE_MINUTES", "52560000"))
else:
    duree = float(os.environ.get("BOUCLE_MINUTES", "50"))
pause = float(os.environ.get("PAUSE_SECONDES", "30"))
fin = time.time() + duree * 60
tour = 0
while True:
    tour += 1
    print(f"===== Passage {tour} ({time.strftime('%H:%M:%S')}) =====", flush=True)
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], timeout=60, check=True)
        subprocess.run(["git", "checkout", "origin/main", "--", "config.json"], timeout=30, check=True)
    except Exception as ex:
        print("Config non mise à jour :", ex, flush=True)
    try:
        vinted_bot.main()
    except Exception as ex:
        print("Erreur pendant le passage :", ex, flush=True)
    if time.time() + pause > fin:
        break
    time.sleep(pause)
print("Fin de la boucle, le lancement suivant prend le relais.")
