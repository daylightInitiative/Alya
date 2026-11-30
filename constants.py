from config import app_config
from pathlib import Path

ROOT_FOLDER = Path(__file__).parent

DB_FOLDER = ROOT_FOLDER / "database"
COGS_FOLDER = ROOT_FOLDER / "cogs"

SCHEMA_FILE = DB_FOLDER / "schema.sql"

def convert_strhex(s: str):
    return hex(int(s, 16))

SUCCESS_EMBED_COLOR = convert_strhex(app_config.success_embed_color)
ERROR_EMBED_COLOR = convert_strhex(app_config.error_embed_color)