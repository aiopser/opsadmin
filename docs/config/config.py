#!/usr/bin/python3
import json
import os
import shutil
from jinja2 import Environment, FileSystemLoader


def get_dirs(dirPath,suffix):                             
    res = []
    for root,dirs,files in os.walk(dirPath):
        for file in files:
            if file.endswith(suffix):                      
                res.append(root)          
    return res
            
def get_files(dirPath, oldSuffix, newSuffix):             
    res = []
    for root,dirs,files in os.walk(dirPath):
        for file in files:
            if file.endswith(oldSuffix):                    
                new_name = file.replace(oldSuffix, newSuffix)    
                shutil.copyfile(os.path.join(root, file), os.path.join(root, new_name)) 
                res.append(new_name)
    return res

def get_path():                                             
    path = os.path.abspath('../..')    
    return path 


def load_file():                                            
    with open('./config.json', 'r') as f:
        con = json.load(f)
    return con
    

def render_file(temdir,temfile,config):   
    for i,dir in enumerate(temdir):                         
        env = Environment(loader = FileSystemLoader(dir))   
        for j,file in enumerate(temfile):                  
            if i == j:                                      
                template = env.get_template(file)            
                content = template.render(config)           
                with open(dir + '/' +  file, 'w') as fp:    
                    fp.write(content)
                
                
if __name__ == '__main__':               
    render_file(get_dirs(get_path(),'.j2'), get_files(get_path(),'.j2',''), load_file())               
                            
                
