"""Verify fail-closed production configuration with synthetic credentials."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
base_env = {key: value for key, value in os.environ.items()
            if not key.startswith(('DJANGO_', 'DB_', 'SKAYA_'))}
base_env['DJANGO_SETTINGS_MODULE'] = 'config.settings'
def run(env):
    return subprocess.run([sys.executable, '-c',
        'from config.wsgi import application; assert callable(application)'],
        cwd=ROOT / 'backend', env=env, capture_output=True, text=True)

assert run(base_env).returncode != 0, 'Production startup must reject missing env'
with TemporaryDirectory(dir=ROOT / 'local-data') as directory:
    env_file = Path(directory) / '.env'
    env_file.write_text('DJANGO_SECRET_KEY=' + 'synthetic-test-secret-' * 4 + '\n'
                        'DB_NAME=skaya_synthetic\nDB_USER=synthetic\nDB_PASSWORD=synthetic\n', encoding='utf-8')
    env = dict(base_env, SKAYA_ENV_FILE=str(env_file.resolve()))
    assert run(env).returncode == 0, 'Production WSGI must load explicit private env'
    env_file.write_text('DJANGO_SECRET_KEY=REPLACE_WITH_RANDOM_SECRET\n'
                        'DB_NAME=x\nDB_USER=x\nDB_PASSWORD=x\n', encoding='utf-8')
    assert run(env).returncode != 0, 'Example placeholders must be rejected'
assert run(dict(base_env, SKAYA_ENV_FILE='relative.env')).returncode != 0
print('PASS: production WSGI, private absolute env, missing env and placeholders rejected')
