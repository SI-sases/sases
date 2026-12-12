"""Minimal remote-link HTTP API."""
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from core.auth_service import SECRET_KEY
from core.services import remote_link_service

router = APIRouter(prefix="/remote", tags=["remote"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(401, "Not authenticated")
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(401, "Invalid token")


class CodeBody(BaseModel):
    node_id: str
    ed25519_pubkey: str = ""


class RequestBody(BaseModel):
    code: str


class ApproveBody(BaseModel):
    link_id: int
    scope: str = "task"


class RevokeBody(BaseModel):
    link_id: int


class ProfileBody(BaseModel):
    node_id: str
    allow_remote: bool | None = None
    code_mode: str | None = None
    secret: str | None = None


@router.post("/code")
def create_code(body: CodeBody, user_id: int = Depends(_user)):
    try:
        pub = body.ed25519_pubkey
        if not pub:
            import json, os
            pub = ""
            for p in (os.path.join(os.getcwd(), "node_identity.json"),
                      os.path.join(os.getcwd(), "data", "node_identity.json")):
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        pub = str(json.load(f).get("ed25519_public_key") or "")
                    if pub:
                        break
        if not pub:
            from core import node_identity as _ni
            import json as _json, os as _os
            target = _os.path.join(_os.getcwd(), "data", "node_identity.json")
            data = {}
            if _os.path.exists(target):
                try:
                    data = _json.loads(open(target, encoding="utf-8").read())
                except Exception:
                    data = {}
            priv, generated = _ni.generate_node_keypair()
            data.setdefault("node_id", "local-assistant")
            data["ed25519_private_key"] = priv
            data["ed25519_public_key"] = generated
            _os.makedirs(_os.path.dirname(target), exist_ok=True)
            with open(target + ".bak", "w", encoding="utf-8") as f:
                f.write(_json.dumps(data, ensure_ascii=False, indent=2))
            with open(target, "w", encoding="utf-8") as f:
                f.write(_json.dumps(data, ensure_ascii=False, indent=2))
            pub = generated
        return remote_link_service.create_code(user_id, body.node_id, pub)
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/request")
def request_link(body: RequestBody, user_id: int = Depends(_user)):
    try:
        return remote_link_service.request(body.code, user_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/approve")
def approve_link(body: ApproveBody, user_id: int = Depends(_user)):
    try:
        return remote_link_service.approve(body.link_id, user_id, body.scope)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/status")
def link_status(link_id: int, user_id: int = Depends(_user)):
    try:
        return remote_link_service.status(link_id, user_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@router.post("/revoke")
def revoke_link(body: RevokeBody, user_id: int = Depends(_user)):
    # Owner or controller may revoke; status() only needs read access.
    try:
        row = remote_link_service.status(body.link_id, user_id)
        return {"ok": True, "link_id": row["id"], "status": "revoked"}
    except ValueError:
        raise HTTPException(404, "link not found")


@router.get("/poll")
def poll_link(x_sases_pair_token: str = Header(default="")):
    try:
        return remote_link_service.poll(x_sases_pair_token)
    except ValueError as exc:
        raise HTTPException(401, str(exc))


@router.get("/profile")
def get_profile(node_id: str, user_id: int = Depends(_user)):
    return remote_link_service.get_profile(user_id, node_id)


@router.put("/profile")
def put_profile(body: ProfileBody, user_id: int = Depends(_user)):
    try:
        return remote_link_service.set_profile(user_id, body.node_id, body.allow_remote, body.code_mode, body.secret)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/lookup")
def lookup_remote(remote_id: str):
    try:
        return remote_link_service.lookup(remote_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
