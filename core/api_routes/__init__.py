# core/api_routes/__init__.py
from . import auth_routes
from . import seed_routes
try:
    from . import credit_routes
except ImportError:
    credit_routes = None
from . import harness_routes
from . import agi_routes
from . import space_routes
from . import group_routes
from . import scheduled_routes
from . import user_api_routes
from . import model_routes
from . import agent_routes
from . import chat_routes
from . import message_routes
from . import knowledge_routes
from . import stats_routes
from . import agent_question_routes
from . import search_routes
from . import ai_circle_routes
from . import export_routes
from . import market_routes
from . import wisdom_space_routes
from . import transfer_routes
from . import user_routes
from . import memory_routes
from . import work_routes
from . import pollination_routes
from . import commander_routes
from . import quality_routes
from . import rescue_routes
from . import pet_routes
from . import base_routes
from . import backup_routes
from . import onboarding_routes
from . import compute_routes
from . import yunchong_routes

from . import hive_task_routes
from . import license_routes

from . import voice_routes
