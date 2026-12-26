#!/bin/sh
# Type-check some modules on their own, without building the program:
#
#   tools/module.sh index/store logs/fields
#
# The compiler looks for modules beside its entry file, so this gives it an entry file among
# links to everything in src and to cinch-sqlite's modules.
set -eu
cd "$(dirname "$0")/.."

root=.work/module/$(printf '%s ' "$@" | cksum | cut -d ' ' -f 1)
rm -rf "$root"
mkdir -p "$root"
for entry in src/* .work/cinch-sqlite/src/*; do
    ln -s "../../../$entry" "$root/"
done
for module in "$@"; do
    printf 'import %s as %s\n' "$module" "$(basename "$module")-module"
done >"$root/entry.cinch"
printf '\nmain: Int\nmain = 0\n' >>"$root/entry.cinch"
sh tools/cinch.sh check "$root/entry.cinch"
rm -rf "$root"
