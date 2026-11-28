"""Add a Fernet master key to an existing private env without printing secrets."""
import os
from pathlib import Path
import sys
from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key

if len(sys.argv) != 2:
    raise SystemExit('Usage: python scripts/configure-admin-key.py /absolute/private/.env')
path = Path(sys.argv[1])
if not path.is_absolute() or not path.is_file():
    raise SystemExit('An existing absolute private env path is required')
root = Path(__file__).resolve().parent.parent
if path.resolve().is_relative_to((root / 'public').resolve()) or path.resolve().is_relative_to((root / 'frontend').resolve()):
    raise SystemExit('The env must be outside public and frontend')
existing = dotenv_values(path).get('SKAYA_KEYS_ENCRYPTION_KEY')
if existing:
    Fernet(existing.encode('ascii'))
    print('Existing encryption key is valid; nothing changed')
else:
    set_key(str(path), 'SKAYA_KEYS_ENCRYPTION_KEY', Fernet.generate_key().decode('ascii'))
    if os.name != 'nt':
        path.chmod(0o600)
    print('Encryption key saved in the private env. Keep a secure backup of that file.')
