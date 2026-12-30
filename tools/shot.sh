#!/bin/bash
# usage: shot.sh OUT.png FILE [PAGE_TURNS]   env: W H DPI PLUGIN=dir-to-koplugin WAIT
set -e
OUT=$(realpath -m "$1"); FILE=$(realpath "$2"); N=${3:-0}
KO0=$HOME; T=$(mktemp -d); export HOME=$T XDG_CONFIG_HOME=$T/cfg KO_MULTIUSER=1 XDG_DOCUMENTS_DIR=$T SDL_VIDEODRIVER=x11
export EMULATE_READER_W=${W:-1072} EMULATE_READER_H=${H:-1448} EMULATE_READER_DPI=${DPI:-300}
mkdir -p $T/cfg/koreader; printf 'return {["quickstart_shown_version"]=209900000000,["color_rendering"]=false}\n' > $T/cfg/koreader/settings.reader.lua
[ -n "$PLUGIN" ] && mkdir -p $T/cfg/koreader/plugins && cp -r "$PLUGIN" $T/cfg/koreader/plugins/
exec 9< <(exec Xvfb -displayfd 1 -screen 0 ${EMULATE_READER_W}x${EMULATE_READER_H}x24 -nolisten tcp 2>/dev/null & echo "PID $!"; wait)
while read -r l <&9; do case "$l" in PID*) XP=${l#PID };; *) export DISPLAY=:$l; break;; esac; done
trap 'kill $KP 2>/dev/null; wait $KP 2>/dev/null; kill $XP 2>/dev/null; rm -rf $T || true' EXIT
[ -n "$XP" ] || read -r _ XP <&9
cd "${KOREADER:-$KO0/koreader/lib/koreader}"
./luajit reader.lua "$FILE" > ${LOG:-$T/log} 2>&1 & KP=$!
sleep ${WAIT:-6}
for ((i=0;i<N;i++)); do xdotool key Right; sleep 0.4; done
sleep 0.5; import -window root "$OUT"
