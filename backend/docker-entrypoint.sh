#!/bin/sh
# Lancé à chaque démarrage du conteneur backend : applique les migrations et
# crée les rôles/permissions manquants (seed_permissions n'écrase rien sans --sync).
set -e

python manage.py migrate --noinput
python manage.py seed_permissions

exec "$@"
