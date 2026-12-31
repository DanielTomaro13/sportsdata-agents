#!/bin/sh
# Publish the tool catalogue to the public site (sportsdata-ai.com).
#
#   python3 scripts/gen-catalogue.py       # first, after a sportsdata-mcp release
#   sh scripts/deploy-site.sh --dry-run    # show what would change, push nothing
#   sh scripts/deploy-site.sh              # publish it
#
# The site's pages live in the PUBLIC repo, sportsdata-site, and are edited there. The only
# thing this repo makes for the site is site/catalogue.json, so that is the only file this
# script copies. It used to copy index.html, terms.html, privacy.html and the demo recording
# as well, which put old pages back over newer ones. Do not add them again.
#
# It stops if the copy here lists fewer tools or providers than the live site, because that
# means it is out of date. If a release really did remove some, run it with ALLOW_FEWER=1.
set -eu

DRY=""
case "${1:-}" in
  "") ;;
  --dry-run) DRY=1 ;;
  *) echo "usage: sh scripts/deploy-site.sh [--dry-run]" >&2; exit 2 ;;
esac

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
NEW="$REPO_DIR/site/catalogue.json"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

git clone -q --depth 1 "${SITE_REMOTE:-https://github.com/DanielTomaro13/sportsdata-site.git}" "$WORK/site"
cd "$WORK/site"

python3 - "$NEW" catalogue.json demo-fallback.json "${ALLOW_FEWER:-}" <<'PY'
import datetime, json, pathlib, re, sys

new, live, demo, allow = sys.argv[1:5]


def count(path):
    providers = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))["providers"]
    return len(providers), sum(len(p["tools"]) for p in providers)


(np, nt), (lp, lt) = count(new), count(live)
print(f"live site: {lp} providers, {lt} tools\nthis repo: {np} providers, {nt} tools")
if (np < lp or nt < lt) and not allow:
    sys.exit("stopped: the copy here is behind the live site. Run python3 scripts/gen-catalogue.py first.")
pathlib.Path(live).write_bytes(pathlib.Path(new).read_bytes())
if (np, nt) != (lp, lt):
    # the recorded demo carries the same two counts; the rest of that file is left alone
    path = pathlib.Path(demo)
    text = path.read_text(encoding="utf-8")
    for key, value in (("providers", np), ("tools", nt), ("as_of", f'"{datetime.date.today()}"')):
        text = re.sub(rf'("{key}": )("[^"]*"|\d+)', rf"\g<1>{value}", text, count=1)
    path.write_text(text, encoding="utf-8")
PY

# write the new counts into the pages, using the site's own script
python3 scripts/build_shell.py

git add -A
if git diff --cached --quiet; then
  echo "nothing to publish: the live site already has this catalogue"
  exit 0
fi
git --no-pager diff --cached --stat
if [ -n "$DRY" ]; then
  echo "dry run: nothing was pushed"
  exit 0
fi
# noreply author: never leak a personal email into the public repo's history
git -c user.name="DanielTomaro13" -c user.email="DanielTomaro13@users.noreply.github.com" \
    commit -q -m "Update the tool catalogue"
git push -q origin HEAD:main
echo "published: https://sportsdata-ai.com in about a minute"
