#!/bin/sh
# usage: tools/fetch_icons.sh name [name...]   (name-filled → filled set)
cd "$(dirname "$0")/../_shared/icons" || exit 1
for n in "$@"; do
  base=${n%-filled}; dir=outline; [ "$n" != "$base" ] && dir=filled
  curl -sf --max-time 15 -o "$n.svg" "https://cdn.jsdelivr.net/npm/@tabler/icons@3.42.0/icons/$dir/$base.svg" || echo "MISSING $n"
done
