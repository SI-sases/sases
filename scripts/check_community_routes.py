import os
from fastapi.testclient import TestClient
from core.bootstrap import create_app

app = create_app()
c = TestClient(app)
for path in ["/credits", "/group/1/pool", "/group/1/red-packet/config", "/market"]:
    r = c.get(path)
    print(path, r.status_code)
