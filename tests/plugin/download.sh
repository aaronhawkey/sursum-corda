#!/bin/bash
# First start without any texts, download over TLS with a redirect and broken connections, then use them.
# usage: download.sh DIST_DIR [DIR for screenshots]   (DIST_DIR: made by tools/make_release.py)
here=$(cd "$(dirname "$0")" && pwd); D=$(realpath "$1"); S=${2:-/tmp/missal-download}; mkdir -p "$S"
export KO=$(mktemp -d) W=1072 H=1448 MISSAL=/nonexistent; k="$here/ko.sh"; fail=0; C=$KO/home/cfg/koreader; M=$C/missal
trap '"$k" stop; kill $srv 2>/dev/null; rm -rf "$KO"' EXIT
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$KO/key" -out "$KO/cert" -days 2 -subj /CN=localhost 2>/dev/null
python3 "$here/server.py" "$D" --tls "$KO/cert" "$KO/key" > "$KO/port" 2> "$S/server.log" & srv=$!
until [ -s "$KO/port" ]; do sleep 0.1; done
export SET=",[\"download_url\"]=\"https://127.0.0.1:$(cat "$KO/port")/latest/\""
plug='local FM, RU = require("apps/filemanager/filemanager"), require("apps/reader/readerui") local p = (FM.instance or RU.instance).sursumcorda'
get() { "$k" lua "$plug local G=require('missalget') local m=assert(G.fetchManifest()) G.run(m, G.missing(m), function() p:refreshToday() end)" "$1"; }
wait_done() { for i in $(seq 60); do sleep 0.5; [ -d "$M" ] && [ ! -e "$M/download.status" ] && return; done; }
"$k" start
"$k" event MissalToday; "$k" shot "$S/first.png"
"$k" lua "$plug p:download()" 4; "$k" shot "$S/choice.png"
get 1.6; "$k" shot "$S/progress.png"
"$k" lua "require('ffi/util').terminateSubProcess(require('missalget').pid)" 3; "$k" shot "$S/stopped.png"
check "stopped part-way" "[ ! -e '$M/index/chant.json' ]"
"$k" key Escape; get 1; wait_done; sleep 2; "$k" shot "$S/done.png"
check "all files are there" "[ \$(find '$M' -type f ! -name packs.json | wc -l) = \$(python3 -c \"import json;print(sum(p['files'] for p in json.load(open('$D/manifest.json'))['packs']))\") ]"
check "connection was resumed" "grep -q 'bytes=[1-9]' '$S/server.log'"
check "same bytes" "(cd '$M' && unzip -qo -d '$KO/x' '$D/missal-calendar.zip' && diff -r mass '$KO/x/mass' && diff -r hours '$KO/x/hours')"
check "nothing left over" "[ -z \"\$(find '$M' -name '*.new' -o -name '*.tmp' -o -name download)\" ]"
"$k" lua "$plug p:download()" 3; "$k" shot "$S/uptodate.png"; "$k" key Escape
"$k" event MissalMass 5; "$k" shot "$S/mass.png"
check "today's Mass opens" "'$k' lua \"print('PROBE', require('missalreader').ctx.kind)\"; grep -q 'PROBE.*mass' '$KO/log'"
# a damaged pack is refused, and the old texts stay
mkdir "$KO/bad"; cp "$D"/*.json "$D"/missal-{prayers,calendar,chant}.zip "$KO/bad/"
python3 - "$KO/bad" "$M" <<'P'
import json, sys
d, m = sys.argv[1:]
j = json.load(open(d + "/manifest.json"))
b = bytearray(open(d + "/missal-prayers.zip", "rb").read()); b[1000] ^= 1; open(d + "/missal-prayers.zip", "wb").write(b)
json.dump({p["id"]: p["sha256"] for p in j["packs"] if p["id"] != "prayers"}, open(m + "/packs.json", "w"))
P
kill $srv; : > "$KO/port"; python3 "$here/server.py" "$KO/bad" > "$KO/port" 2>/dev/null & srv=$!
until [ -s "$KO/port" ]; do sleep 0.1; done
"$k" lua "require('missaldata').settings:saveSetting('download_url', 'http://127.0.0.1:$(cat "$KO/port")/latest/')"
get 1; wait_done; sleep 2; "$k" shot "$S/damaged.png"
check "damaged pack is not installed" "! grep -q prayers '$M/packs.json' && [ -s '$M/index/prayers.json' ]"
check "clean log" "! grep -nE 'ERROR|traceback|remote:|download failed' '$KO/log'"
cp "$KO/log" "$S/log"
exit $fail
