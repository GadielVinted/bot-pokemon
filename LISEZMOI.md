File d'attente de vérification sur photos pour le bot 4 (06/12).

Le bot 4 ne peut pas regarder les photos lui-même. Pour chaque annonce qui passe les contrôles
texte, il télécharge ses photos dans la branche Git « verif-bot4 » (un dossier par annonce).
Une tâche planifiée où Claude regarde les photos écrit ensuite verdict.json dans le dossier :
  {"authentique": true/false, "raison": "...", "points": ["code style FB7499-010 = Phenom Elite", ...]}
À chaque passage, le bot envoie sur Telegram les annonces jugées authentiques, une seule fois.
