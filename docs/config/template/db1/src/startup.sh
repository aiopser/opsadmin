#!/bin/bash
export LD_LIBRARY_PATH=/usr/local/lib:$LD_LIBRARY_PATH
ps ux | grep zjy_e_db | grep -v grep | awk '{print $2}' | xargs -I^ kill -9  ^
case "$1" in
    "c" | "C" | "clean" | "Clean" ) rm -rf ../log/* ; rm -f core core.* ;;
    * ) ;;
esac
./zjy_e_db ../conf/bench.conf ../bin/libdb.so
