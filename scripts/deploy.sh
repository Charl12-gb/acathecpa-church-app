#!/usr/bin/env bash
# Déploie ACATHECPA sur l'hébergement LWS (cPanel) : le site (Vue) dans
# public_html, l'API (Django) dans ~/acathecpa-api.
#
#   ./scripts/deploy.sh                    déploie la dernière version de main (GitHub)
#   ./scripts/deploy.sh --essai            montre ce qui changerait, sans rien modifier en ligne
#                                          (l'API part seulement dans le dossier d'attente)
#   ./scripts/deploy.sh --version 4068f30  déploie une version précise (retour en arrière)
#   ./scripts/deploy.sh --sans-tests       saute les tests (à éviter)
#
# Étapes :
#   1. connexion au serveur, puis récupération de la version sur GitHub
#      (les fichiers modifiés en local et les commits non poussés ne partent jamais) ;
#   2. tests du site et de l'API, puis construction du site ;
#   3. envoi de l'API dans un dossier d'attente du serveur, installation des
#      dépendances et vérification avec le .env de production : en cas
#      d'erreur, le code en ligne n'est pas touché ;
#   4. sauvegarde de la base, installation de la nouvelle API, ajout au .env des
#      nouvelles variables de backend/.env.example (le nom seul, sans valeur),
#      migrations, redémarrage ;
#   5. envoi du site, vérification que le site et l'API répondent, puis rappel
#      des variables ajoutées dont il faut compléter la valeur.
#
# Jamais touchés : les valeurs du .env, les médias de l'API, .well-known.
# Retour en arrière : --version remet le code d'une version précédente ; la base
# n'est pas remise en arrière (sauvegarde avant chaque déploiement dans ~/archives).
#
# Prérequis : Node et npm, Docker lancé (tests de l'API), le fichier
# scripts/deploy.conf (identifiant cPanel), la clé ~/.ssh/acathecpa_deploy
# autorisée dans cPanel, et l'adresse IP de ce Mac autorisée sur le port 22
# dans le pare-feu LWS.

set -euo pipefail

# --- Réglages ----------------------------------------------------------------
# L'identifiant cPanel reste hors du dépôt (public) : il se met dans
# scripts/deploy.conf, ignoré par git (modèle : scripts/deploy.conf.example).
CONF="$(cd "$(dirname "$0")" && pwd)/deploy.conf"
# shellcheck source=/dev/null
if [ -f "$CONF" ]; then . "$CONF"; fi
SSH_HOST="${DEPLOY_SSH_HOST:-acathecpa.org}"
SSH_USER="${DEPLOY_SSH_USER:-}"
SSH_KEY="${DEPLOY_SSH_KEY:-$HOME/.ssh/acathecpa_deploy}"
BRANCH="${DEPLOY_BRANCH:-main}"
REMOTE_HOME="/home/$SSH_USER"
API_DIR="$REMOTE_HOME/acathecpa-api"
API_DOCROOT="$REMOTE_HOME/public_html/backend"
WEB_DIR="$REMOTE_HOME/public_html"
VENV="$REMOTE_HOME/virtualenv/acathecpa-api/3.12"
STAGING="$REMOTE_HOME/.deploy/api"
API_URL="https://api.acathecpa.org"
SITE_URL="https://acathecpa.org"
BACKEND_IMAGE="acathecpa-backend"

# --- Affichage ---------------------------------------------------------------
if [ -t 1 ]; then B=$'\033[1m'; G=$'\033[32m'; R=$'\033[31m'; Y=$'\033[33m'; N=$'\033[0m'; else B=; G=; R=; Y=; N=; fi
step() { printf '\n%s==> %s%s\n' "$B" "$*" "$N"; }
ok()   { printf '  %s✓%s %s\n' "$G" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
die()  { printf '\n%s✗ %s%s\n' "$R" "$*" "$N" >&2; exit 1; }

# --- Options -----------------------------------------------------------------
ESSAI=0; TESTS=1; VERSION=""
while [ $# -gt 0 ]; do
  case "$1" in
    --essai) ESSAI=1 ;;
    --sans-tests) TESTS=0 ;;
    --version) [ $# -ge 2 ] || die "--version attend un numéro de version (commit)"; VERSION="$2"; shift ;;
    -h|--help) sed -n '2,/^$/p' "$0" | sed -E 's/^# ?//'; exit 0 ;;
    *) die "option inconnue : $1 (voir --help)" ;;
  esac
  shift
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
g() { git -c safe.directory='*' -C "$ROOT" "$@"; }

WORK="$(cd "$(mktemp -d /tmp/acathecpa-deploy.XXXXXX)" && pwd -P)"
WT=""
SSH_OPTS="-i $SSH_KEY -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ControlMaster=auto -o ControlPath=$WORK/ssh-%C -o ControlPersist=600"
TARGET="$SSH_USER@$SSH_HOST"
# shellcheck disable=SC2086  # SSH_OPTS est volontairement découpé
remote() { ssh $SSH_OPTS "$TARGET" "$@"; }

cleanup() {
  ssh -o "ControlPath=$WORK/ssh-%C" -O exit "$TARGET" >/dev/null 2>&1 || true
  if [ -n "$WT" ]; then g worktree remove --force "$WT" >/dev/null 2>&1 || true; fi
  rm -rf "$WORK"
  g worktree prune >/dev/null 2>&1 || true
}
trap cleanup EXIT

# --- 0. Outils ---------------------------------------------------------------
[ -n "$SSH_USER" ] || die "identifiant cPanel manquant : copie scripts/deploy.conf.example en scripts/deploy.conf et complète-le"
for c in git ssh rsync curl node npm; do
  command -v "$c" >/dev/null || die "outil manquant sur ce Mac : $c"
done
[ -f "$SSH_KEY" ] || die "clé SSH introuvable : $SSH_KEY"
if [ "$TESTS" = 1 ]; then
  docker info >/dev/null 2>&1 || die "Docker n'est pas lancé (il sert aux tests de l'API) : lance Docker Desktop, ou ajoute --sans-tests"
  docker image inspect "$BACKEND_IMAGE" >/dev/null 2>&1 || die "image Docker $BACKEND_IMAGE introuvable : lance « docker compose build backend » à la racine du projet"
fi

# --- 1. Serveur et version ---------------------------------------------------
step "Connexion au serveur"
remote true 2>/dev/null || die "connexion SSH impossible à $SSH_HOST.
  Le pare-feu LWS n'autorise que les adresses IP déclarées : si l'adresse IP de ce Mac
  a changé, ajoute la nouvelle (port 22, accès entrant) dans le panneau LWS, puis relance."
remote "test -d '$API_DIR' && test -f '$API_DIR/.env' && test -x '$VENV/bin/python' && test -d '$API_DOCROOT'" \
  || die "le serveur n'a pas la structure attendue ($API_DIR, son .env, $VENV, $API_DOCROOT)"
ONLINE="$(remote "cat '$API_DIR/.deploy-version' 2>/dev/null" || true)"
ok "connecté à $TARGET"

step "Version à déployer"
g fetch --quiet origin "$BRANCH" || die "impossible de récupérer $BRANCH depuis GitHub"
REF="${VERSION:-origin/$BRANCH}"
COMMIT="$(g rev-parse --verify --quiet "$REF^{commit}")" || die "version inconnue : $REF"
SHORT="$(g rev-parse --short "$COMMIT")"
echo "  à déployer : $(g log -1 --format='%h  %s  (%ad)' --date=format:'%d/%m/%Y %H:%M' "$COMMIT")"
if [ -n "$ONLINE" ]; then
  echo "  en ligne   : $(g log -1 --format='%h  %s' "$ONLINE" 2>/dev/null || echo "$ONLINE")"
  if [ "$ONLINE" = "$COMMIT" ]; then warn "cette version est déjà en ligne : elle sera redéployée"; fi
else
  echo "  en ligne   : version inconnue (premier déploiement par ce script)"
fi
if [ -z "$VERSION" ]; then
  AHEAD="$(g rev-list --count "origin/$BRANCH..$BRANCH" 2>/dev/null || echo 0)"
  if [ "$AHEAD" -gt 0 ]; then warn "$AHEAD commit(s) de $BRANCH pas encore poussé(s) sur GitHub : ils ne partiront pas"; fi
  if [ -n "$(g status --porcelain)" ]; then warn "des fichiers modifiés en local ne partiront pas : seul ce qui est sur GitHub est déployé"; fi
fi

# --- 2. Tests et construction -----------------------------------------------
step "Préparation de la version $SHORT"
WT="$WORK/src"
g worktree add --quiet --detach "$WT" "$COMMIT"
# Variables attendues par l'API (noms seuls), séparées par des virgules.
ENV_KEYS="$(grep -oE '^[A-Z_][A-Z0-9_]*=' "$WT/backend/.env.example" 2>/dev/null | tr -d '=' | paste -sd, - || true)"
if [ -d "$ROOT/front/node_modules" ] && cmp -s "$ROOT/front/package-lock.json" "$WT/front/package-lock.json"; then
  ln -s "$ROOT/front/node_modules" "$WT/front/node_modules"
  ok "dépendances du site : celles du projet (même package-lock.json)"
else
  (cd "$WT/front" && npm ci --no-audit --no-fund --loglevel=error) >"$WORK/npm.log" 2>&1 \
    || { tail -20 "$WORK/npm.log"; die "installation des dépendances du site impossible"; }
  ok "dépendances du site installées"
fi

if [ "$TESTS" = 1 ]; then
  step "Tests"
  (cd "$WT/front" && npm run --silent test:unit) >"$WORK/tests-site.log" 2>&1 \
    || { tail -40 "$WORK/tests-site.log"; die "tests du site en échec : rien n'a été envoyé"; }
  ok "site : $(grep -E 'Tests +[0-9]+ passed' "$WORK/tests-site.log" | tail -1 | sed -E 's/\x1b\[[0-9;]*m//g; s/^ *Tests *//')"
  docker run --rm --entrypoint "" -v "$WT/backend:/app" -w /app "$BACKEND_IMAGE" \
    python -m pytest -q -p no:cacheprovider >"$WORK/tests-api.log" 2>&1 \
    || { tail -40 "$WORK/tests-api.log"; die "tests de l'API en échec : rien n'a été envoyé (s'il manque un paquet : docker compose build backend)"; }
  ok "API : $(tail -1 "$WORK/tests-api.log" | sed -E 's/=//g; s/^ *//; s/ *$//')"
else
  warn "tests sautés (--sans-tests)"
fi

step "Construction du site"
(cd "$WT/front" && env -u VITE_API_URL npm run --silent build) >"$WORK/build.log" 2>&1 \
  || { tail -40 "$WORK/build.log"; die "construction du site en échec : rien n'a été envoyé"; }
DIST="$WT/front/dist"
[ -f "$DIST/index.html" ] || die "construction incomplète : index.html absent"
grep -rqF "$API_URL" "$DIST/assets" || die "le site construit ne pointe pas vers $API_URL : rien n'a été envoyé"
ok "site construit ($(du -sh "$DIST" | cut -f1 | tr -d ' '))"

# --- 3. API : dossier d'attente, dépendances, vérification -------------------
# Documentation fonctionnelle (/documentation) : hors du dépôt, qui est public.
# Elle part depuis ce Mac ; absente ici, celle du serveur est gardée telle quelle.
DOC_SRC="$ROOT/backend/apps/documentation"
DOC_SENT=0
if ls "$DOC_SRC/contenu"/[0-9][0-9]-*.md >/dev/null 2>&1; then
  mkdir -p "$WT/backend/apps/documentation"
  cp -R "$DOC_SRC/contenu" "$WT/backend/apps/documentation/"
  [ -d "$DOC_SRC/captures" ] && cp -R "$DOC_SRC/captures" "$WT/backend/apps/documentation/"
  DOC_SENT=1
fi

step "Envoi de l'API dans le dossier d'attente du serveur"
remote "mkdir -p '$STAGING' && ln -sfn '$API_DIR/.env' '$STAGING/.env'"
rsync -rlt -z --delete -e "ssh $SSH_OPTS" \
  --exclude '.env' --exclude '.env.*' --exclude 'media/' --exclude '__pycache__/' --exclude '*.pyc' \
  --exclude '.pytest_cache/' --exclude 'Dockerfile' --exclude 'docker-entrypoint.sh' --exclude '.DS_Store' \
  "$WT/backend/" "$TARGET:$STAGING/" >/dev/null || die "envoi de l'API impossible : rien n'a changé en ligne"
ok "API envoyée (hors ligne)"
if [ "$DOC_SENT" = 1 ]; then
  ok "documentation jointe depuis ce Mac : $(ls "$DOC_SRC/contenu"/[0-9][0-9]-*.md | wc -l | tr -d ' ') chapitres, $(ls "$DOC_SRC/captures" 2>/dev/null | wc -l | tr -d ' ') captures"
else
  warn "documentation absente sur ce Mac (backend/apps/documentation/contenu) : celle du serveur est gardée"
fi

if [ "$ESSAI" = 1 ]; then MODE="essai"; step "Vérification de l'API sur le serveur (essai)"
else MODE="deploie"; step "Installation de l'API sur le serveur"; fi
remote bash -s -- "$MODE" "$COMMIT" "$API_DIR" "$STAGING" "$VENV" "$API_DOCROOT" "$REMOTE_HOME" "${ENV_KEYS:-,}" "$DOC_SENT" <<'SERVEUR' || die "déploiement de l'API interrompu (voir ci-dessus)"
set -euo pipefail
MODE=$1; COMMIT=$2; API_DIR=$3; STAGING=$4; VENV=$5; API_DOCROOT=$6; HOME_DIR=$7; ENV_KEYS=$8; DOC_SENT=${9:-0}
PY="$VENV/bin/python"; PIP="$VENV/bin/pip"
export PYTHONDONTWRITEBYTECODE=1
say()  { printf '  %s\n' "$*"; }
fail() { printf '  ✗ %s\n' "$*" >&2; exit 1; }

LOCK="$HOME_DIR/.deploy/verrou"
mkdir "$LOCK" 2>/dev/null || fail "un autre déploiement est en cours. S'il s'est arrêté net, supprime le dossier $LOCK puis relance."
trap 'rmdir "$LOCK" 2>/dev/null || true' EXIT

# Ce que le serveur garde d'un déploiement à l'autre : jamais remplacé ni supprimé.
KEEP=(--exclude '/.env' --exclude '/media/' --exclude '/tmp/' --exclude '/staticfiles/' --exclude '/public/'
      --exclude '/passenger_wsgi.py' --exclude '/.htaccess' --exclude '/stderr.log' --exclude '/.deploy-version')
# Documentation non envoyée cette fois : on garde celle qui est en ligne.
if [ "$DOC_SENT" != 1 ]; then
  KEEP+=(--exclude '/apps/documentation/contenu/' --exclude '/apps/documentation/captures/')
fi

# 1. Dépendances
if [ "$MODE" = essai ]; then
  # Essai : les paquets manquants vont dans un dossier temporaire, jamais dans l'environnement en ligne.
  WOULD="$("$PIP" install --disable-pip-version-check --dry-run -r "$STAGING/requirements.txt" </dev/null 2>&1 | grep -E '^Would install' || true)"
  WOULD="${WOULD#Would install }"
  if [ -n "$WOULD" ]; then
    say "paquets à installer : $WOULD"
    TMPPKG="$HOME_DIR/.deploy/paquets-essai"
    rm -rf "$TMPPKG"
    trap 'rm -rf "$TMPPKG"; rmdir "$LOCK" 2>/dev/null || true' EXIT
    SPECS=()
    for w in $WOULD; do SPECS+=("${w%-*}==${w##*-}"); done
    OUT="$("$PIP" install --disable-pip-version-check --quiet --no-deps --target "$TMPPKG" "${SPECS[@]}" </dev/null 2>&1)" \
      || fail "ces paquets ne s'installent pas sur le serveur :
$OUT"
    export PYTHONPATH="$TMPPKG"
    say "✓ ils s'installent bien (essai dans un dossier temporaire)"
  else
    say "paquets : rien à installer"
  fi
else
  OUT="$("$PIP" install --disable-pip-version-check --quiet -r "$STAGING/requirements.txt" </dev/null 2>&1)" \
    || fail "installation des dépendances impossible, le code en ligne n'a pas été touché :
$OUT"
  say "✓ dépendances à jour"
fi

# 2. Vérification de la nouvelle version avec le .env de production
cd "$STAGING"
OUT="$("$PY" manage.py check </dev/null 2>&1)" || fail "la nouvelle version ne passe pas la vérification Django, le code en ligne n'a pas été touché :
$OUT"
say "✓ vérification Django : aucun problème"
PLAN="$("$PY" manage.py migrate --plan </dev/null 2>&1)" || fail "lecture des migrations impossible :
$PLAN"
MIGS="$(printf '%s\n' "$PLAN" | grep -E '^[a-z_0-9]+\.[0-9]{4}' || true)"
if [ -n "$MIGS" ]; then
  say "migrations à appliquer ($(printf '%s\n' "$MIGS" | wc -l | tr -d ' ')) :"
  printf '%s\n' "$MIGS" | sed 's/^/      /'
else
  say "aucune migration à appliquer"
fi

# Variables de backend/.env.example absentes du .env en ligne
MISSING=()
IFS=',' read -r -a WANTED <<<"$ENV_KEYS"
for k in "${WANTED[@]}"; do
  [ -n "$k" ] || continue
  grep -qE "^[[:space:]]*(export[[:space:]]+)?$k=" "$API_DIR/.env" || MISSING+=("$k")
done

if [ "$MODE" = essai ]; then
  # Les caches Python (__pycache__) sont recréés tout seuls : on ne les montre pas.
  CHANGES="$(rsync -rlc --delete -n -i "${KEEP[@]}" "$STAGING/" "$API_DIR/" </dev/null | grep -vE '^(\.|cd)|__pycache__' || true)"
  NEWF="$(printf '%s\n' "$CHANGES" | grep -c '^>f+' || true)"
  MODF="$(printf '%s\n' "$CHANGES" | grep -c '^>f[^+]' || true)"
  DELF="$(printf '%s\n' "$CHANGES" | grep -cE '^\*deleting +.*[^/]$' || true)"
  if [ ${#MISSING[@]} -gt 0 ]; then
    say "variables à ajouter au .env en ligne, sans valeur (${#MISSING[@]}) : ${MISSING[*]}"
  else
    say "aucune variable à ajouter au .env en ligne"
  fi
  say "fichiers de l'API : $NEWF nouveaux (+), $MODF modifiés (~), $DELF supprimés (-)"
  # La documentation compte des centaines de captures : un total suffit.
  DOCF="$(printf '%s\n' "$CHANGES" | grep -E 'apps/documentation/(contenu|captures)/.+[^/]$' | grep -c . || true)"
  [ "$DOCF" -gt 0 ] && say "dont documentation (texte et captures) : $DOCF fichiers"
  printf '%s\n' "$CHANGES" | grep -vE '/$' | grep -vE 'apps/documentation/(contenu|captures)/' | sed -E 's/^>f\+[^ ]* +/      + /; s/^>f[^ ]* +/      ~ /; s/^\*deleting +/      - /' | head -80
  exit 0
fi

# 3. Sauvegarde de la base
mkdir -p "$HOME_DIR/archives" && chmod 700 "$HOME_DIR/archives"
DUMP="$HOME_DIR/archives/db-avant-deploiement-$(date +%Y%m%d-%H%M%S).sql.gz"
CNF="$(mktemp)"; chmod 600 "$CNF"
"$PY" - "$API_DIR/.env" >"$CNF" <<'PYCNF'
import sys
from dotenv import dotenv_values
e = dotenv_values(sys.argv[1])
print("[client]")
print("user=%s" % e["DB_USER"])
print('password="%s"' % e["DB_PASSWORD"])
print("host=%s" % (e.get("DB_HOST") or "localhost"))
print("port=%s" % (e.get("DB_PORT") or "3306"))
PYCNF
DBN="$("$PY" -c "import sys; from dotenv import dotenv_values; print(dotenv_values(sys.argv[1])['DB_NAME'])" "$API_DIR/.env")"
DUMPER="$(command -v mariadb-dump || command -v mysqldump)"
if ! "$DUMPER" --defaults-extra-file="$CNF" --single-transaction --routines --triggers --no-tablespaces "$DBN" </dev/null 2>/dev/null | gzip >"$DUMP"; then
  rm -f "$CNF" "$DUMP"; fail "sauvegarde de la base impossible : rien n'a changé en ligne"
fi
rm -f "$CNF"; chmod 600 "$DUMP"
zcat "$DUMP" | tail -1 | grep -q 'Dump completed' || fail "sauvegarde de la base incomplète ($DUMP) : rien n'a changé en ligne"
ls -1t "$HOME_DIR"/archives/db-avant-deploiement-*.sql.gz | tail -n +11 | xargs -r rm -f
say "✓ base sauvegardée : $DUMP"

# 4. Installation du code, migrations, fichiers statiques
# Comparaison sur le contenu (-c) : seuls les fichiers réellement modifiés sont remplacés.
rsync -rlc --delete "${KEEP[@]}" "$STAGING/" "$API_DIR/" </dev/null
chmod 755 "$API_DIR"
say "✓ code installé"

# Nouvelles variables : ajoutées au .env avec le nom seul. Vides, les valeurs par
# défaut de l'API s'appliquent jusqu'à ce qu'elles soient complétées.
: >"$HOME_DIR/.deploy/cles-ajoutees"
if [ ${#MISSING[@]} -gt 0 ]; then
  mkdir -p "$HOME_DIR/backups-env" && chmod 700 "$HOME_DIR/backups-env"
  ENV_SAVE="$HOME_DIR/backups-env/backend.env.$(date +%Y%m%d-%H%M%S)"
  cp -p "$API_DIR/.env" "$ENV_SAVE" && chmod 600 "$ENV_SAVE"
  {
    printf '\n# Ajoutées par le déploiement du %s (version %s) : valeurs à compléter.\n' "$(date '+%d/%m/%Y')" "${COMMIT:0:7}"
    printf '# Explications dans backend/.env.example. Vides, les valeurs par défaut restent en vigueur.\n'
    for k in "${MISSING[@]}"; do printf '%s=\n' "$k"; done
  } >>"$API_DIR/.env"
  printf '%s\n' "${MISSING[@]}" >"$HOME_DIR/.deploy/cles-ajoutees"
  say "✓ .env : ${#MISSING[@]} variable(s) ajoutée(s) sans valeur (sauvegarde : $ENV_SAVE)"
fi
cd "$API_DIR"
OUT="$("$PY" manage.py migrate --noinput </dev/null 2>&1)" || fail "MIGRATIONS EN ÉCHEC : le nouveau code est en place mais la base n'est pas à jour.
$OUT
  Sauvegarde de la base faite juste avant : $DUMP"
say "✓ migrations appliquées"
"$PY" manage.py collectstatic --noinput -v 0 </dev/null || say "! fichiers statiques non collectés (sans gravité pour le site)"
if [ -L "$API_DOCROOT/static" ] || [ ! -e "$API_DOCROOT/static" ]; then ln -sfn "$API_DIR/staticfiles" "$API_DOCROOT/static"; fi
printf '%s\n' "$COMMIT" >"$API_DIR/.deploy-version"
mkdir -p "$API_DIR/tmp" && touch "$API_DIR/tmp/restart.txt"
printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$COMMIT" >>"$HOME_DIR/.deploy/historique.log"
say "✓ API redémarrée"
SERVEUR

# --- 4. Site -----------------------------------------------------------------
if [ "$ESSAI" = 1 ]; then
  step "Site (essai)"
  N_SITE="$(rsync -rlc -n -v -e "ssh $SSH_OPTS" "$DIST/" "$TARGET:$WEB_DIR/" | grep -cvE '^(Transfer starting|sent |total size|$)' || true)"
  ok "fichiers du site qui seraient envoyés : $N_SITE"
  step "Essai terminé : rien n'a été modifié en ligne."
  echo "  Pour déployer pour de bon : ./scripts/deploy.sh${VERSION:+ --version $VERSION}"
  exit 0
fi

step "Envoi du site"
# index.html part en dernier : il ne pointe vers les nouveaux fichiers qu'une fois ceux-ci en place.
rsync -rlt -z -e "ssh $SSH_OPTS" --exclude '/index.html' "$DIST/" "$TARGET:$WEB_DIR/" >/dev/null \
  || die "envoi du site impossible (l'API est déjà à jour) : relance le script"
rsync -lt -z -e "ssh $SSH_OPTS" "$DIST/index.html" "$TARGET:$WEB_DIR/index.html" >/dev/null \
  || die "envoi de index.html impossible (l'API est déjà à jour) : relance le script"
# Les anciens fichiers du site restent 30 jours, pour les pages déjà ouvertes.
remote "find '$WEB_DIR/assets' -type f -mtime +30 -delete" || true
ok "site envoyé"

# --- 5. Vérifications --------------------------------------------------------
step "Vérifications"
CODE=000
for _ in 1 2 3 4 5 6 7 8 9 10; do
  CODE="$(curl -s -o /dev/null -w '%{http_code}' "$API_URL/api/v1/courses/" || true)"
  [ "$CODE" = 200 ] && break
  sleep 3
done
[ "$CODE" = 200 ] || die "l'API ne répond pas correctement ($API_URL/api/v1/courses/ → $CODE).
  Revenir à la version précédente : ./scripts/deploy.sh --version ${ONLINE:-<commit>}"
ok "API : $API_URL répond"
SITE_CODE="$(curl -s -o "$WORK/index-en-ligne.html" -w '%{http_code}' "$SITE_URL/" || true)"
[ "$SITE_CODE" = 200 ] || die "le site ne répond pas correctement ($SITE_URL → $SITE_CODE)"
if cmp -s "$WORK/index-en-ligne.html" "$DIST/index.html"; then ok "site : $SITE_URL sert la nouvelle version"
else warn "site : $SITE_URL répond, mais pas encore avec la nouvelle page (cache ?)"; fi

step "Version $SHORT en ligne."
if [ -n "$ONLINE" ] && [ "$ONLINE" != "$COMMIT" ]; then
  echo "  En cas de souci : ./scripts/deploy.sh --version $(g rev-parse --short "$ONLINE" 2>/dev/null || echo "$ONLINE")"
fi

ADDED="$(remote "cat '$REMOTE_HOME/.deploy/cles-ajoutees' 2>/dev/null" || true)"
if [ -n "$ADDED" ]; then
  printf '\n%s! À ne pas oublier :%s ces variables ont été ajoutées sans valeur au .env en ligne\n' "$Y$B" "$N"
  printf '  (%s/.env). Complète celles dont tu as besoin (explications dans backend/.env.example) :\n' "$API_DIR"
  printf '%s\n' "$ADDED" | sed 's/^/    - /'
  echo "  Puis redémarre l'API : cPanel → Setup Python App → acathecpa-api → Restart."
fi
exit 0
