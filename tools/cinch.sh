#!/bin/sh
# Run the compiler with the setting that every build here needs. One of its passes can call a
# statement's functions wrongly: https://github.com/iand675/cinch/pull/400 fixes it.
# workaround: closure-with-old-layout
set -eu
exec cinch "$@" --no-specialise-arguments
