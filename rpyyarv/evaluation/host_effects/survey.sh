#!/bin/bash
set -u
here=$(cd "$(dirname "$0")" && pwd)
rpyyarv=$(cd "$here/../.." && pwd)
src=$(dirname "$rpyyarv")
build=${BUILD:-$src/build}
out=${1:-$(mktemp -d)}
clang=${CLANG:-clang}
link=${LLVM_LINK:-$(command -v llvm-link llvm-link-18 | head -1)}
dis=${LLVM_DIS:-$(command -v llvm-dis llvm-dis-18 | head -1)}
python2=${PYTHON2:-$(command -v python2 pypy2 | head -1)}

for tool in "$clang" "$link" "$dis" "$python2"; do
  command -v "$tool" > /dev/null || { echo "no survey: a tool is missing (clang, llvm-link, llvm-dis, Python 2)"; exit; }
done
[ -f "$build/Makefile" ] || { echo "no survey: no configured build in $build"; exit; }

mkdir -p "$out/ir"
arch=$(sed -n 's/^arch *= *//p' "$build/Makefile" | head -1)
unicode=$(ls -d "$src"/enc/unicode/*/ | sort -V | tail -1)
defs=$(sed -n 's/^DEFS *= *//p' "$build/Makefile")
export clang out flags="-O1 -w -g0 -fPIC -fno-strict-overflow -fvisibility=hidden \
 -DRUBY_EXPORT -D_FORTIFY_SOURCE=0 -Dmodular_gc_dir=\"\" $defs -I$build \
 -I$build/.ext/include/$arch -I$src/include -I$src -I$src/prism \
 -I$build/prism -I$unicode"

compile() {
  "$clang" -S -emit-llvm $flags -o "$out/ir/${1//\//_}.ll" "$2" 2> /dev/null ||
    echo "not compiled: $1"
}
export -f compile

{
  cd "$build" || exit
  for object in *.o prism/*.o enc/ascii.o enc/us_ascii.o enc/unicode.o enc/utf_8.o; do
    unit=${object%.o}
    case $unit in main|miniinit|dmyenc|dmyext|dmydln|goruby) continue;; esac
    for file in "$src/$unit.c" "$src/missing/$unit.c" "$build/$unit.c"; do
      [ -f "$file" ] && { echo "$unit $file"; break; }
    done
  done
  echo "boot_shim $rpyyarv/boot_shim.c"
} | xargs -P "${JOBS:-4}" -L1 bash -c 'compile "$0" "$1"'

while :; do
  twice=$("$link" "$out"/ir/*.ll -o "$out/host.bc" 2>&1 | sed -n "s/.*named '\([^']*\)'.*/\1/p" | head -1)
  [ -n "$twice" ] || break
  sed -i "s/@$twice\b/@shim_$twice/g" "$out/ir/boot_shim.ll"
done
"$dis" "$out/host.bc" -o "$out/host.ll" || exit
(cd "$rpyyarv" && PYTHONPATH="$rpyyarv/pypy:$src" "$python2" "$here/declarations.py") > "$out/declarations.json" || exit
python3 "$here/survey.py" "$out/host.ll" "$out/declarations.json"
exit 0
