#!/bin/bash
# End-to-end run in a real KOReader (1072x1448): fixture data, core flow, then checks files and log.
# usage: smoke.sh [DIR for screenshots]
here=$(cd "$(dirname "$0")" && pwd); S=${1:-/tmp/missal-smoke}; mkdir -p "$S"
export KO=$(mktemp -d) W=1072 H=1448 MISSAL=$S/data; k="$here/ko.sh"; fail=0
trap '"$k" stop; rm -rf "$KO"' EXIT
rm -rf "$S/data"; python3 "$here/make_fixture.py" "$S/data"; mkdir -p "$S/data/newmass"; touch "$S/data/newmass/offline"
cp "$S/data/my-devotionals/My_own_book.epub" "$KO/novel.epub"
cfg=$KO/home/cfg/koreader; set=$cfg/settings/missal.lua; ctx='require("missalreader").ctx'
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
last() { grep '^PROBE' "$KO/log" | tail -1 | cut -f2; }
probe() { "$k" lua "print('PROBE', $1)" 0.6; last; }
ui='require("apps/reader/readerui").instance'

export SET=",[\"chant\"]=false"
"$k" start "$KO/novel.epub"
"$k" lua "$ui.rolling:onGotoPage(5)"
"$k" event MissalToday; "$k" shot "$S/today.png"
"$k" event MissalMass 3
check "Mass opens" "probe '$ctx.kind .. \"=\" .. $ui.document.file' | grep -q 'mass.*/mass/.*epub'"
"$k" lua "$ui.rolling:onGotoPage(8)"; "$k" shot "$S/mass.png"
section=$(probe "$ui.toc:getTocTitleByPage(8)")
for l in side la en stacked; do "$k" lua "$ui.sursumcorda:setLayout('$l')" 3; "$k" shot "$S/layout-$l.png"; done
now=$(probe "$ui.toc:getTocTitleByPage($ui:getCurrentPage())")
check "layout changes keep the section ($section)" "[ '$section' = '$now' ]"
"$k" lua "$ui.sursumcorda.settings:saveSetting('chant', true) $ui.sursumcorda:reopen()" 4; "$k" shot "$S/chant.png"
check "chant copy is open" "probe '$ui.document.file' | grep -q cache/chant"
now=$(probe "$ui.toc:getTocTitleByPage($ui:getCurrentPage())")
check "same section with chant" "[ '$section' = '$now' ]"
"$k" lua "$ui.sursumcorda:searchDialog()"; "$k" type "queen mercy"; "$k" key Return; "$k" tap 990 170; "$k" shot "$S/search.png"
check "pinned from search" "grep -q salve '$set'"
"$k" event MissalToday; "$k" shot "$S/today-pinned.png"
"$k" lua "$ui.sursumcorda:leave()" 2
"$k" stop; KEEP=1 "$k" start
"$k" event MissalToday; "$k" shot "$S/restart.png"
check "still pinned after restart" "grep -q salve '$set'"
"$k" event MissalHour 3; "$k" lua "UIManager:quit()" 2
check "history holds only the book" "grep -q novel.epub '$cfg/history.lua' && [ \$(grep -c '\"file\"' '$cfg/history.lua') = 1 ]"
check "book kept its page" "grep -q last_xpointer '$KO/novel.sdr/metadata.epub.lua'"
check "no .sdr in the missal folder" "[ -z \"\$(find '$S/data' '$cfg' -name '*.sdr')\" ]"
check "no missal text in the statistics" "python3 -c \"
import sqlite3,sys;t=[r[0] for r in sqlite3.connect('$cfg/settings/statistics.sqlite3').execute('select title from book')];print(t);sys.exit(t!=['My own book'])\""
check "clean log" "! grep -nE 'ERROR|traceback|Missal: (cannot|no chant|.*not)|remote:' '$KO/log'"
exit $fail
