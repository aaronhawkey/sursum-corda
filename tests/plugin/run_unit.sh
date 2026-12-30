#!/bin/bash
# usage: run_unit.sh   env: KOREADER=folder with KOReader's luajit
here=$(cd "$(dirname "$0")" && pwd); lua="${KOREADER:-$HOME/koreader/lib/koreader}/luajit"
"$lua" "$here/test_logic.lua" && "$lua" "$here/test_get.lua"
