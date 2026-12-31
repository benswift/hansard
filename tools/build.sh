#!/bin/sh
# Build a program:
#
#   tools/build.sh hansard            optimised, as .work/hansard
#   tools/build.sh --quick hansard    in a few seconds, for trying things out
#   tools/build.sh hansard FILE       somewhere else
#
# The compiler normally links its standard library as a finished object. These builds
# compile the library with the program instead. The optimised one is about half as fast
# again, because LLVM can inline the library. The quick one fails to link otherwise: the
# program names a function, data/list.elem.lam0@O.app, that the finished object lacks.
set -eu
cd "$(dirname "$0")/.."

export CINCH_BASE_ARTIFACT=0
level=3
if [ "$1" = --quick ]; then
    level=0
    shift
fi
program=$1
output=${2:-.work/$program}

# The compiler writes beside its entry file and beside its output, so each build gets its
# own folder of links.
root=.work/build/$(printf '%s' "$level.$output" | tr '/' '-')
rm -rf "$root"
mkdir -p "$root"
for entry in src/* .work/cinch-sqlite/src/*; do
    ln -s "../../../$entry" "$root/"
done
sh tools/cinch.sh build "$root/$program.cinch" --opt-level "$level" --native-object .work/sqlite3.o -o "$root/program"
mv "$root/program" "$output"
rm -rf "$root"
