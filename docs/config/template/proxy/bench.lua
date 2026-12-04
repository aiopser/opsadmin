--程序名称
local program_name= string.match( get_program_name() ,"([^/]+)$" )
--内网ip
local ip=get_ip(1) ;
--公网ip
local public_ip=get_ip(2) ;

-- dir to store logs
log_dir = "./log/" 
-- log level
log_level = "8" 
-- max size of each log file
log_size = "104857600" 
-- max number of log files per log level
max_log_files = "100" 

-- size of the buffer to hold incoming/outcoming packets
shmq_length = "8388608" 
-- running mode of the program
run_mode = "background" 

-- mcast address
mcast_ip = "239.0.15.5" 
-- mcast port
mcast_port = "8800" 
-- interface on which arriving multicast datagrams will be received
mcast_incoming_if = "eth0" 
-- interface for outgoing multicast datagrams
mcast_outgoing_if = ip 
incoming_packet_max_size = "3276800" 

-- dll file
dll_file = "../bin/libproxy.so" 

-- bind file
LOG_PROTO_FLAG = "0" 
route_file = "./route.xml" 

------加载其它模块列表列表 以","分开-----begin-----
--DLL_FILE_LIST		 	 ./libuser_passwd_cache.so, ./libsu_change_log.so,./libmole_db.so
------加载其它模块列表------end----


--# mcast config for synchronize the name and ip address of a given service
addr_mcast_ip = "239.0.14.4" 
addr_mcast_port = "8801" 
--### interface on which arriving multicast datagrams will be received
addr_mcast_incoming_if = "eth0" 
--
addr_mcast_outgoing_if = "192.168.2.238"

--------------------------------
--bind
-- item 格式 { id, "server.name", "ip", port  } 
async_server_bind_map={ }
async_server_bind_map[0]={  52008, "eplan.dbproxy", ip, 52008 }
