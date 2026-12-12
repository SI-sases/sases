"""User-facing capability catalog for the main AGI."""
from fastapi import APIRouter, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY

router = APIRouter(prefix="/agent", tags=["agent-capabilities"])
security = HTTPBearer()


def _user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        return 0


CAPABILITIES = [
    {"id": "credits.balance", "name": "查积分", "risk": "read", "confirm": False},
    {"id": "credits.history", "name": "查积分流水", "risk": "read", "confirm": False},
    {"id": "credits.transfer", "name": "转积分", "risk": "write", "confirm": True, "quote": True},
    {"id": "credits.transfer.quote", "name": "转账报价", "risk": "read", "confirm": False},
    {"id": "credits.transfer.confirm", "name": "确认转账", "risk": "write", "confirm": True},
    {"id": "credits.transfer.status", "name": "查转账状态", "risk": "read", "confirm": False},
    {"id": "credits.exchange", "name": "兑换算力", "risk": "write", "confirm": True},
    {"id": "credits.stake", "name": "质押积分", "risk": "high", "confirm": True, "enabled": True},
    {"id": "nodes.list", "name": "节点目录", "risk": "read", "confirm": False},
    {"id": "nodes.create", "name": "创建用户节点", "risk": "write", "confirm": True},
    {"id": "nodes.fork", "name": "复制官方节点", "risk": "write", "confirm": True},
    {"id": "graphs.patch", "name": "修改节点图", "risk": "write", "confirm": True, "versioned": True},
    {"id": "graphs.intent", "name": "自然语言生成图修改", "risk": "write", "confirm": True},
    {"id": "graphs.quote", "name": "节点图积分报价", "risk": "read", "confirm": False},
    {"id": "graphs.run", "name": "运行节点图", "risk": "write", "confirm": True},
    {"id": "agents.chat", "name": "与智能体对话", "risk": "write", "confirm": False},
    {"id": "messages.send", "name": "发消息", "risk": "write", "confirm": False},
    {"id": "rescue.accept", "name": "接取解救任务", "risk": "write", "confirm": True},
    {"id": "remote.request", "name": "请求远程协助", "risk": "high", "confirm": True},
    {"id": "market.orders", "name": "市场订单", "risk": "write", "confirm": True},
]


@router.get("/capabilities")
async def capabilities(user_id: int = Depends(_user)):
    return {"capabilities": CAPABILITIES}
