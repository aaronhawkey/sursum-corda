#!/bin/bash
# Drive a real KOReader with the plugin in its own Xvfb. State lives in $KO (default /tmp/kot).
# ko.sh start [FILE]    (env: MISSAL=data folder, W H DPI, KEEP=1 keeps the settings of the last run)
# ko.sh event NAME | lua CODE    (through remote.koplugin)
# ko.sh tap X Y | hold X Y | swipe X1 Y1 X2 Y2 | type TEXT | key K | shot OUT.png | errors | stop
KO=${KO:-/tmp/kot}; here=$(cd "$(dirname "$0")" && pwd); src=${KOREADER:-$HOME/koreader/lib/koreader}
[ -f "$KO/display" ] && export DISPLAY=$(cat "$KO/display")
case $1 in
start)
  shift; "$0" stop
  [ -n "$KEEP" ] || rm -rf "$KO/home"
  C=$KO/home/cfg/koreader; mkdir -p "$C/plugins" "$C/settings"
  export EMULATE_READER_W=${W:-1072} EMULATE_READER_H=${H:-1448} EMULATE_READER_DPI=${DPI:-300}
  # Next to KOReader's own plugins, as on the Kindle: the loading order decides who sees an event first.
  src=$(realpath "$src"); [ -d "$KO/app" ] || cp -as "$src" "$KO/app"; src=$KO/app
  rm -rf "$src/plugins/sursumcorda.koplugin"; cp -r "$here/../../plugin/sursumcorda.koplugin" "$src/plugins/"
  rm -rf "$C/plugins/remote.koplugin"; cp -r "$here/remote.koplugin" "$C/plugins/"; export KO_REMOTE=$KO/remote
  [ -n "$REALNEWMASS" ] || cp "$here/newmass_stub.lua" "$src/plugins/sursumcorda.koplugin/newmass.lua"
  if [ ! -f "$C/settings.reader.lua" ]; then
    printf 'return {["quickstart_shown_version"]=209900000000,["color_rendering"]=false,["home_dir"]="%s"}\n' "$KO/home" > "$C/settings.reader.lua"
    printf 'return {["missal_dir"]="%s"%s}\n' "${MISSAL:-/tmp/mfix}" "$SET" > "$C/settings/missal.lua"
  fi
  rm -f "$KO/dn" "$KO/remote"; Xvfb -displayfd 3 -screen 0 ${EMULATE_READER_W}x${EMULATE_READER_H}x24 -nolisten tcp 3>"$KO/dn" 2>/dev/null & echo $! > "$KO/xpid"
  until [ -s "$KO/dn" ]; do sleep 0.1; done; echo ":$(cat "$KO/dn")" > "$KO/display"; export DISPLAY=$(cat "$KO/display")
  export HOME=$KO/home XDG_CONFIG_HOME=$KO/home/cfg KO_MULTIUSER=1 XDG_DOCUMENTS_DIR=$KO/home SDL_VIDEODRIVER=x11
  cd "$src" || exit 1; echo "=== start $*" >> "$KO/log"
  setsid ./luajit reader.lua $DEBUGFLAG "$@" >> "$KO/log" 2>&1 & echo $! > "$KO/pid"
  sleep ${WAIT:-4} ;;
stop) for p in pid xpid; do [ -f "$KO/$p" ] && kill "$(cat "$KO/$p")" 2>/dev/null; rm -f "$KO/$p"; [ $p = pid ] && sleep 0.7; done; mkdir -p "$KO" ;;
tap) xdotool mousemove "$2" "$3" mousedown 1; sleep 0.08; xdotool mouseup 1; sleep ${4:-0.9} ;;
hold) xdotool mousemove "$2" "$3" mousedown 1; sleep 1; xdotool mouseup 1; sleep 0.8 ;;
swipe) xdotool mousemove "$2" "$3" mousedown 1; for i in 1 2 3 4; do xdotool mousemove $(( $2 + ($4-$2)*i/4 )) $(( $3 + ($5-$3)*i/4 )); sleep 0.03; done; xdotool mouseup 1; sleep 0.9 ;;
type) xdotool type --delay 60 "$2"; sleep 0.4 ;;
key) xdotool key "$2"; sleep 0.6 ;;
shot) import -window root -colorspace Gray "$2" ;;
lua) echo "$2" > "$KO/remote.tmp"; mv "$KO/remote.tmp" "$KO/remote"; sleep ${3:-1.2} ;;
event) "$0" lua "UIManager:broadcastEvent(Event:new('$2'))" $3 ;;
errors) grep -nE "ERROR|WARN|error|traceback" "$KO/log" | grep -vE "${IGNORE:-zzzz}" ;;
esac
