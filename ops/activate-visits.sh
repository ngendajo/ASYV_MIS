#!/usr/bin/env bash
# Run as root on the ASYV server, passing the reviewed production revision.
set -Eeuo pipefail
umask 022
base=/var/www/asyv_mis
repo=/srv/git/production_asyv.git
revision=$(git --git-dir="$repo" rev-parse --verify "${1:?release commit required}^{commit}")
[[ "$revision" == "$(git --git-dir="$repo" rev-parse refs/heads/master)" ]] || {
  echo "Production master changed. Check the release before continuing." >&2
  exit 1
}
exec 9>"$base/backups/activation.lock"
flock -n 9 || exit 1
old=$(readlink -e "$base/current")
[[ -L "$base/current" && -d "$old/backend" && -f "$base/frontend/dist/index.html" ]]
stamp=$(date +%Y%m%d_%H%M%S)
release="$base/releases/$stamp"
backup="$base/backups/$stamp"
dist="$base/frontend/dist"
stage="$base/frontend/stage-$stamp"
mkdir -m 700 "$backup"
printf '%s\n' "$old" > "$backup/previous_release"
mkdir -m 750 "$release"
git --git-dir="$repo" archive "$revision" | tar -x -C "$release"
chown -R root:asyvmis "$release"
chmod -R u=rwX,g=rX,o= "$release"
manage() {
  systemd-run --wait --pipe --collect --uid=asyvmis --working-directory="$release/backend" --property=EnvironmentFile=/etc/asyv_mis/production.env "$base/venv/bin/python" manage.py "$@"
}
nginx -t
manage check
echo "Building the website before switching releases"
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
cp -a "$release/frontend/." "$build/"
chown -R asyvmis:asyvmis "$build"
(
  cd "$build"
  runuser -u asyvmis -- env HOME="$build" npm ci --include=dev
  runuser -u asyvmis -- env HOME="$build" npm run build
)
test -s "$build/dist/index.html"
mkdir "$stage"
cp -R "$build/dist/." "$stage/"
chown -R root:www-data "$stage"
chmod -R u=rwX,go=rX "$stage"
echo "Applying additive visitor migrations"
manage migrate users --noinput
manage shell -c 'from users.models import DailyVisitor, OnlinePresence, SiteLoads, User
for model in (DailyVisitor, OnlinePresence, SiteLoads, User):
    model.objects.first()'
rollback() {
  trap - ERR
  echo "Activation failed. Restoring application files. Additive migrations retained." >&2
  ln -s "$old" "$base/restore-$stamp"
  mv -Tf "$base/restore-$stamp" "$base/current"
  if [[ -d "$backup/dist" ]]; then
    if [[ -d "$dist" ]]; then mv "$dist" "$stage.failed"; fi
    mv "$backup/dist" "$dist"
  fi
  systemctl restart asyv-mis.service
  exit 1
}
trap rollback ERR
ln -s "$release" "$base/new-$stamp"
mv -Tf "$base/new-$stamp" "$base/current"
systemctl restart asyv-mis.service
site() {
  curl --max-time 10 --resolve asyv.ac.rw:443:127.0.0.1 -sS "https://asyv.ac.rw$1" "${@:2}"
}
for attempt in {1..20}; do
  if site /api/health/ -f | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'; then break; fi
  sleep 2
done
site /api/health/ -f | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'
test "$(site /api/visits/statistics/ -o /dev/null -w '%{http_code}')" = 401
test "$(site /api/auth/online/ -X POST -o /dev/null -w '%{http_code}')" = 401
mv "$dist" "$backup/dist"
mv "$stage" "$dist"
site / -f | cmp - "$dist/index.html"
systemctl is-active --quiet asyv-mis.service
trap - ERR
echo "DEPLOYMENT SUCCESSFUL: $revision"
echo "Previous release: $old. Previous website: $backup/dist"
