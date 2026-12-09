import os, hashlib, shutil, urllib.request, urllib.parse, ipaddress, socket
TIMEOUT=120

def _bad_url(url):
    p=urllib.parse.urlparse(url)
    if p.scheme not in ('http','https'): return True
    h=p.hostname
    if not h: return True
    if h in ('localhost','127.0.0.1','0.0.0.0'): return True
    try:
        ip=ipaddress.ip_address(h)
        if ip.is_private or ip.is_loopback or ip.is_link_local: return True
    except ValueError: pass
    try:
        ip=ipaddress.ip_address(socket.gethostbyname(h))
        if ip.is_private or ip.is_loopback or ip.is_link_local: return True
    except Exception: pass
    return False

def run(params):
    url=(params.get('url') or '').strip()
    save_path=(params.get('save_path') or params.get('path') or '').strip()
    if not url: return {'success':False,'error':'missing url'}
    if not save_path: return {'success':False,'error':'missing save_path'}
    if _bad_url(url): return {'success':False,'error':'URL denied'}
    save_path=os.path.abspath(save_path)
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    h=hashlib.sha256(); size=0
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'SASES/1.0'})
        with urllib.request.urlopen(req,timeout=TIMEOUT) as r, open(save_path,'wb') as f:
            status=getattr(r,'status',200)
            while True:
                chunk=r.read(1024*1024)
                if not chunk: break
                f.write(chunk); h.update(chunk); size+=len(chunk)
        return {'success':True,'path':save_path,'size':size,'sha256':h.hexdigest(),'status':status}
    except Exception as e:
        return {'success':False,'error':str(e)[:500]}
