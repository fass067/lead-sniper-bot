# Lead Sniper Bot (n8n + Reddit -> Telegram)

Surveille automatiquement toutes les 30 minutes (10h00–02h30 heure de Turquie) les nouvelles annonces payantes sur :
- **n8n Community Jobs** (`community.n8n.io/c/jobs/13.rss`)
- **Reddit** : `r/forhire`, `r/n8n`, `r/esp32`, `r/arduino`, `r/slavelabour`

Filtre automatiquement les concurrents (`[For Hire]`, `[Available]`, `US only`, `Senior`, `Unpaid`) et envoie uniquement les vrais leads sur Telegram.

## Déploiement (3 minutes)
1. Crée un nouveau repo GitHub nommé `lead-sniper-bot` (Privé ou Public).
2. Upload les fichiers de ce zip (`sniper.py`, `seen.json`, `.github/workflows/sniper.yml`).
3. Va dans **Settings → Actions → General → Workflow permissions** → coche **Read and write permissions** → **Save**.
4. Va dans **Settings → Secrets and variables → Actions** → ajoute :
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. Va dans l'onglet **Actions → Lead Sniper Bot → Run workflow** pour le premier test manuel.
