import os, subprocess
def run(params):
    path=(params.get('path') or params.get('target') or '').strip()
    if not path: return {'success':False,'error':'missing path'}
    path=os.path.abspath(path)
    if not os.path.exists(path): return {'success':False,'error':'not found: '+path}
    args=params.get('args') or []
    if not isinstance(args,list): args=[]
    try:
        p=subprocess.Popen([path]+[str(a) for a in args],cwd=os.path.dirname(path) or None)
        return {'success':True,'pid':p.pid,'path':path}
    except Exception as e:
        return {'success':False,'error':str(e)[:500]}
