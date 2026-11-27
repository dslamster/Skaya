"""Place backend next to public; configure Passenger to load this file."""
import os
import sys
from pathlib import Path

backend_path = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_path))
os.environ.setdefault('SKAYA_ENV_FILE', str(backend_path.parent / '.env'))
from config.wsgi import application
