# ACATHECPA

Plateforme de formation : API Django REST Framework ([backend/](backend/)) et front Vue 3 / Vite ([front/](front/)).

## Lancer le projet avec Docker

Prérequis : Docker Desktop. Sur Mac, le dossier du projet doit faire partie des dossiers partagés
(Docker Desktop → Settings → Resources → File sharing) s'il n'est pas sous `/Users`.

```bash
docker compose up -d --build
```

Au démarrage, le backend applique les migrations et crée les rôles et permissions manquants.
Pour une base neuve, lancer une fois :

```bash
docker compose exec backend python manage.py seed_categories
docker compose exec backend python manage.py seed_default_user --email=admin@acathecpa.local --password=Admin123
docker compose exec backend python manage.py seed_demo_data   # facultatif : cours, contenus, profs et étudiant de démo
```

| Service | Adresse |
|---|---|
| Front | http://localhost:5173 |
| API | http://localhost:8000/api/v1/ |
| Swagger | http://localhost:8000/api/docs/ |
| phpMyAdmin | http://localhost:8081 |
| E-mails envoyés (Mailpit) | http://localhost:8025 |
| MariaDB (depuis le Mac) | `127.0.0.1:3307`, utilisateur `acathecpa` / `acathecpa` (root : `root`) |

Comptes de démo : `admin@acathecpa.local` / `Admin123` (admin), `student@example.com` et
`prof1@example.com` / `password123`.

`seed_default_user` crée un super admin. Pour en faire un admin :

```bash
docker compose exec backend python manage.py shell -c "from apps.accounts.models import User; from apps.permissions.models import Role; User.objects.filter(email='admin@acathecpa.local').update(role=Role.objects.get(name='admin'))"
```

Le code est monté dans les conteneurs : toute modification recharge l'API et le front.
Les fichiers envoyés vont dans `backend/media/`. La base est stockée dans le volume Docker `acathecpa_db_data`.

### Configuration

Les valeurs propres à Docker (base, e-mails, CORS, `VITE_API_URL`) sont dans
[docker-compose.yml](docker-compose.yml) et priment sur `backend/.env`. Celui-ci reste lu pour le
reste, par exemple les clés Jitsi des sessions en direct (voir [backend/.env.example](backend/.env.example)).
En local, aucun e-mail ne part réellement : Mailpit les capture tous.

### Paiement (FeexPay, mode sandbox)

Les cours, articles et podcasts payants se règlent par FeexPay (Mobile Money ou carte bancaire).
En local, c'est la **sandbox** FeexPay : aucun argent réel ne circule.

1. Créer un compte sur <https://sandbox-app.feexpay.me>, puis noter la clé API (`test_key_…`) et
   l'identifiant de la boutique (*shop*).
2. Copier [.env.example](.env.example) en `.env` à la racine du projet et y mettre ces deux valeurs.
3. Relancer l'API : `docker compose up -d backend`.

Numéros de test de la sandbox (Mobile Money) : un numéro qui finit par `00` réussit, `01` échoue,
`05` reste en attente puis réussit. Carte de test : `4000 0000 0000 0000`.

Un paiement n'est jamais validé par le navigateur : l'API interroge FeexPay et ne débloque le
cours ou le contenu qu'une fois la transaction confirmée (montant et référence vérifiés). Le
webhook (`POST /api/v1/payments/webhook/feexpay`) ne sert qu'à déclencher cette vérification ; en
local, FeexPay ne peut pas le joindre, la page de paiement interroge donc l'API toutes les 4 secondes.

Sans clé, la fenêtre de paiement indique que le paiement en ligne n'est pas disponible. Pour tester
sans FeexPay, mettre `PAYMENT_PROVIDER=simulation` dans `.env` : les paiements sont alors simulés
(refusé par l'API dès que `DJANGO_DEBUG=False`).

En production : `FEEXPAY_BASE_URL=https://api-v2.feexpay.me`, les clés `fp_…` du compte réel, et le
secret du webhook (`FEEXPAY_WEBHOOK_SECRET`) configuré dans le tableau de bord FeexPay.

### Commandes utiles

```bash
docker compose ps                                   # état des services
docker compose logs -f backend                      # journaux (backend, front, db…)
docker compose stop                                 # arrêter
docker compose down                                 # arrêter et supprimer les conteneurs (la base est conservée)
docker compose down -v                              # idem, en effaçant la base

docker compose exec backend python manage.py <commande>
docker compose exec backend pytest                  # tests du backend
docker compose exec front npm run test:unit         # tests unitaires du front
```

Après un changement de `package.json` ou de `requirements.txt` :

```bash
docker compose up -d --build --renew-anon-volumes front   # dépendances du front
docker compose up -d --build backend                      # dépendances du backend
```

### Reprendre la base XAMPP

Démarrer MySQL dans XAMPP, puis (le mot de passe root de XAMPP est vide par défaut) :

```bash
/Applications/XAMPP/xamppfiles/bin/mysqldump -uroot -p acathecpa > acathecpa.sql
docker compose exec -T db mariadb -uroot -proot acathecpa < acathecpa.sql
docker compose restart backend
```

Les fichiers envoyés sur l'ancienne installation sont déjà dans `backend/media/`.

## Documentation fonctionnelle (`/documentation`)

Le guide complet de l'application, page par page, avec des captures d'écran, est
affiché sur la page `/documentation`. Elle demande un code d'accès, vérifié par
l'API : le texte et les captures ne sont envoyés qu'après le bon code (accès
valable 12 heures, 10 codes faux au plus par quart d'heure).

- Code : `DOCUMENTATION_ACCESS_CODE` dans le `.env` (à la racine en local avec
  Docker, `~/acathecpa-api/.env` en ligne). Vide : la page reste fermée. Changer
  le code coupe les accès déjà donnés. Ne jamais l'écrire dans le dépôt (public).
- Texte : un fichier Markdown par chapitre dans
  `backend/apps/documentation/contenu/` (`NN-nom.md`, affichés dans l'ordre des
  numéros). Encadrés : `> **Astuce** :`, `> **À savoir** :`, `> **Important** :`,
  `> **Attention** :`.
- Captures : `backend/apps/documentation/captures/NN-nom.jpg`, insérées avec
  `![Légende](captures/NN-nom.jpg)`.
- Ces deux dossiers ne sont **pas dans git** (le dépôt est public) : ils restent sur
  le Mac qui déploie et sur le serveur. `scripts/deploy.sh` les envoie depuis le
  Mac ; s'ils sont absents, la documentation en ligne est gardée telle quelle.
  Pensez à les sauvegarder.

## Mise en production (LWS)

Le site et l'API sont hébergés chez LWS (cPanel). Le déploiement se lance depuis le Mac :

```bash
./scripts/deploy.sh --essai     # montre ce qui changerait, sans rien modifier en ligne
./scripts/deploy.sh             # déploie la dernière version de main sur GitHub
```

Seul ce qui est poussé sur GitHub part : les fichiers modifiés en local et les commits non poussés
restent sur le Mac. Le script lance les tests du site et de l'API (Docker doit être lancé), construit
le site, sauvegarde la base, installe l'API, applique les migrations, puis vérifie que le site et
l'API répondent. Détail des étapes : `./scripts/deploy.sh --help`.

Nouvelle variable d'environnement : l'ajouter dans [backend/.env.example](backend/.env.example).
Au déploiement suivant, le script l'ajoute au `.env` en ligne avec son nom seul, sans valeur, et
rappelle à la fin les variables à compléter (puis redémarrer l'API : cPanel → Setup Python App →
acathecpa-api → Restart). Tant qu'une variable est vide, l'API applique sa valeur par défaut, sauf
`DJANGO_SECRET_KEY` (refusée si vide) et `DJANGO_DEBUG` (vide = désactivé).

Prérequis :

- `scripts/deploy.conf`, copié depuis [scripts/deploy.conf.example](scripts/deploy.conf.example)
  et complété avec l'identifiant cPanel. Ce fichier est ignoré par git : le dépôt est public ;
- la clé SSH `~/.ssh/acathecpa_deploy` autorisée dans cPanel ;
- l'adresse IP du Mac autorisée sur le port 22 dans le pare-feu du panneau LWS. Si la connexion
  SSH échoue, c'est en général que l'adresse IP a changé.

Sur le serveur :

| Élément | Emplacement |
|---|---|
| Site (Vue) | `~/public_html` |
| API (Django) | `~/acathecpa-api`, hors du dossier web (appli Python cPanel « acathecpa-api ») |
| Réglages de l'API | `~/acathecpa-api/.env` : le déploiement n'y ajoute que les noms des nouvelles variables |
| Fichiers envoyés | `~/acathecpa-api/media`, servis via le lien `~/public_html/backend/media` |
| Sauvegardes de la base | `~/archives/db-avant-deploiement-*.sql.gz` (les 10 dernières) |
| Historique des déploiements | `~/.deploy/historique.log` |

Retour en arrière : `./scripts/deploy.sh --version <commit>` remet le code d'une version
précédente. La base n'est pas remise en arrière ; en cas de besoin, la sauvegarde prise juste avant
le déploiement est dans `~/archives`.
