#!/bin/bash
dir=/home/common/plan-e-server
dirname="db db1 cache switch world log_svr login gm online proxy alliance"
for i in ${dirname}
do
    srcServer="eplan_$i"
    destServer="test_e_$i"

    if [ $i == "proxy" ];then
        sed -i "s/$srcServer/$destServer/g" $dir/$i/startup.sh
	elif [[ $i == "log_svr" ]];then
		sed -i "s/eplan_log/test_e_log/g" $dir/log_svr/src/startup.sh
    else
        sed -i "s/$srcServer/$destServer/g" $dir/$i/src/startup.sh
    fi


done

