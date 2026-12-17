import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_env():
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

def connect():
    import psycopg
    load_env()
    url = os.getenv('DATABASE_URL', 'postgresql://nushop:nushop@localhost:5432/nushop')
    return psycopg.connect(url, connect_timeout=5)
