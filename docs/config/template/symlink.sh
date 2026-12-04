#!/bin/bash
dir=/home/common/plan-e-server
dirname="db db1 cache switch world log_svr login gm online proxy alliance"
linkname="test"
for i in ${dirname}
do
    dodir="$i/src"
    if [[ $i == "proxy" ]];then
        dodir="$i"
    elif [[ $i == "log_svr" ]];then	
        dodir="log"
    fi


    if [ -L "$dir/$dodir/eplan_$i" ];then
        #echo "Rename $dir/$dodir symbolic link"
        cd $dir/$dodir && mv "eplan_$i" "${linkname}_e_$i"
        cd -
        sleep 2
    fi
done
