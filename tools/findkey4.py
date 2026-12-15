import os
roots=[os.path.expanduser('~/.config'),os.path.expanduser('~/.openrouter'),os.path.expanduser('~/AppData/Roaming')]
hits=[]
for base in roots:
    if not os.path.isdir(base): continue
    for root,dirs,files in os.walk(base):
        dirs[:]=[d for d in dirs if d not in ('Cache','cache','Code Cache','GPUCache')]
        for name in files:
            if not name.lower().endswith(('.json','.env','.txt','.ini','.toml','.yaml','.yml')): continue
            path=os.path.join(root,name)
            try: text=open(path,encoding='utf-8',errors='ignore').read()
            except Exception: continue
            if 'sk-or-v1-' in text: hits.append(path)
print('user_config_hits',len(hits)); print(hits[:5])
