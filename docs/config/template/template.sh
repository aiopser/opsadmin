#!/bin/bash
dir=$(cd $(dirname $0);pwd)
dirname="cache db gm log_svr login online proxy switch world alliance igg_server_sdk"
dest="/home/common/plan-e-server"
for i in ${dirname}
do
    dodir="$i/conf"
    if test $i = "proxy";then
        dodir="$i"
    fi

    cd ${dir}/$dodir && cp -af ./* ${dest}/$dodir
done

cp -af ${dir}/db1 ${dest}
