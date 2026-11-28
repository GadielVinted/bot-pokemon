import os
import time

import vinted_bot

duree = float(os.environ.get("BOUCLE_MINUTES", "50"))
pause = float(os.environ.get("PAUSE_SECONDES", "120"))
fin = time.time() + duree * 60
tour = 0
while True:
    tour += 1
    print(f"===== Passage {tour} ({time.strftime('%H:%M:%S')}) =====", flush=True)
    try:
        vinted_bot.main()
    except Exception as ex:
        print("Erreur pendant le passage :", ex, flush=True)
    if time.time() + pause > fin:
        break
    time.sleep(pause)
print("Fin de la boucle, le lancement suivant prend le relais.")
