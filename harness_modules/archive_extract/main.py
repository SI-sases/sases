import os, zipfile, shutil
def run(params):
    src=(params.get('archive_path') or params.get('path') or '').strip()
    dest=(params.get('dest_dir') or params.get('dest') or '').strip()
    if not src or not dest: return {'success':False,'error':'missing archive_path/dest_dir'}
    src=os.path.abspath(src); dest=os.path.abspath(dest)
    if not os.path.isfile(src): return {'success':False,'error':'archive not found'}
    os.makedirs(dest,exist_ok=True)
    count=0
    try:
        with zipfile.ZipFile(src) as z:
            for name in z.namelist():
                target=os.path.abspath(os.path.join(dest,name))
                if not target.startswith(dest+os.sep) and target!=dest:
                    return {'success':False,'error':'unsafe archive path: '+name}
            z.extractall(dest); count=len(z.namelist())
        return {'success':True,'path':dest,'files':count}
    except Exception as e:
        return {'success':False,'error':str(e)[:500]}
