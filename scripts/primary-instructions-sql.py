"""Generate/verify 033 in disposable local schemas; never connect to hosting."""
import os
from pathlib import Path
import re
import sys
import uuid
import MySQLdb
import sqlparse

ROOT = Path(__file__).resolve().parent.parent
kind = sys.argv[1] if len(sys.argv) > 1 else 'native'
assert kind in ('native', 'char')
database = 'skaya_prompt033_' + kind + '_' + uuid.uuid4().hex[:8]
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings', DJANGO_DEBUG='1', SKAYA_ENV_FILE='',
    DB_NAME=database, DB_USER='root', DB_PASSWORD='', DB_HOST='127.0.0.1', DB_PORT='3317')
sys.path.insert(0, str(ROOT / 'backend'))
with MySQLdb.connect(host='127.0.0.1', port=3317, user='root') as db:
    with db.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
import django
django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
if kind == 'char':
    connection.features.has_native_uuid_field = False
    connection.data_types['UUIDField'] = 'char(32)'
MigrationExecutor(connection).migrate([('config', '0007_assistant_instructions')])
loader = MigrationLoader(connection)
state = loader.project_state([('config', '0007_assistant_instructions')])
with connection.schema_editor(collect_sql=True, atomic=False) as editor:
    loader.get_migration('config', '0008_primary_instructions').apply(state, editor)
result = ['-- Build 033: choose the existing database in phpMyAdmin before import.',
    '-- Requires config 0007_assistant_instructions (SQL 031). Equivalent to config 0008_primary_instructions.',
    '-- Schema only, no UUID/FK changes. Preserves existing instructions and selects reference mode.',
    '-- Safe after partial import and on repeat; no secrets or visitor data.', 'SET NAMES utf8mb4;']
for sql in editor.collected_sql:
    if sql.startswith('--'):
        continue
    match = re.match(r'ALTER TABLE `(\w+)` (?:ADD COLUMN|ALTER COLUMN) `(\w+)`', sql)
    assert match, sql
    table, column = match.groups()
    # ADD is conditional; DROP DEFAULT can safely repeat when the column exists.
    condition = ("(SELECT COUNT(*)=0 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
        f"AND TABLE_NAME='{table}' AND COLUMN_NAME='{column}')") if ' ADD COLUMN ' in sql else '1'
    value = sql.rstrip(';').replace("'", "''")
    result.extend([f"SET @skaya_primary_ddl = IF({condition}, '{value}', 'SELECT 1');",
        'PREPARE skaya_primary_stmt FROM @skaya_primary_ddl;', 'EXECUTE skaya_primary_stmt;',
        'DEALLOCATE PREPARE skaya_primary_stmt;'])
result.append("INSERT INTO django_migrations (app,name,applied) SELECT 'config','0008_primary_instructions',NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name='0008_primary_instructions');")
patch = '\n\n'.join(result) + '\n'
destination = ROOT / 'releases/033-primary-instructions.sql'
if destination.exists():
    assert destination.read_text(encoding='utf-8') == patch, 'DDL changed: review deliberately'
else:
    destination.write_text(patch, encoding='utf-8')

from config.models import Conversation, ModelKey, SkydminAccount, AssistantPromptSettings, AssistantInstructionVersion
from config import assistant_instructions as prompts
conversation = Conversation.objects.create(state={'keep':'old-state'})
key = ModelKey.objects.create(label='old-key', provider='cloudru', model='old-model', secret_ciphertext='keep-ciphertext')
SkydminAccount.objects.create(password_hash='keep-owner-hash')
with connection.cursor() as cursor:
    cursor.execute("SELECT COLUMN_TYPE,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    old_id = cursor.fetchone()
    cursor.execute("INSERT INTO config_assistantpromptsettings (id,draft_text,draft_enabled,draft_version,active_revision) VALUES (1,'keep-draft',1,7,1)")
    cursor.execute("INSERT INTO config_assistantinstructionversion (revision,text,enabled,created_at) VALUES (1,'keep-published',1,NOW(6))")
statements = sqlparse.split(patch)
# Simulate interrupted import after the first ADD, before its DROP DEFAULT.
with connection.cursor() as cursor:
    for statement in statements[:5]:
        cursor.execute(statement)
for repeat in range(2):
    with connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)
    row = AssistantPromptSettings.objects.get()
    if repeat == 0:
        assert row.draft_primary_mode == 'reference' and row.draft_primary_text == ''
        assert row.draft_text == 'keep-draft' and row.draft_version == 7
        active = AssistantInstructionVersion.objects.get(revision=1)
        assert active.primary_mode == 'reference' and active.primary_text == ''
        assert prompts.effective()[0].startswith(prompts.BASE_INSTRUCTIONS)
        assert 'keep-published' in prompts.effective()[0]
        row.draft_primary_mode = 'custom'; row.draft_primary_text = 'keep-new-custom'; row.save()
        AssistantInstructionVersion.objects.create(revision=2, primary_mode='custom', primary_text='new-published', text='new-addition')
    else:
        assert row.draft_primary_mode == 'custom' and row.draft_primary_text == 'keep-new-custom'
        assert AssistantInstructionVersion.objects.get(revision=2).primary_text == 'new-published'
conversation.refresh_from_db(); key.refresh_from_db()
assert conversation.state == {'keep':'old-state'} and key.secret_ciphertext == 'keep-ciphertext'
assert SkydminAccount.objects.get().password_hash == 'keep-owner-hash'
with connection.cursor() as cursor:
    cursor.execute("SELECT COLUMN_TYPE,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    assert old_id == cursor.fetchone()
assert ('config', '0008_primary_instructions') in MigrationLoader(connection).applied_migrations
assert not MigrationExecutor(connection).migration_plan([('config', '0008_primary_instructions')])
print('PASS 033:', kind, 'UUID; interrupted + repeated import; existing data, old additions/reference behavior and new custom texts preserved')
connection.close()
assert database.startswith('skaya_prompt033_') and len(database) < 64
with MySQLdb.connect(host='127.0.0.1', port=3317, user='root') as db:
    with db.cursor() as cursor:
        cursor.execute(f'DROP DATABASE `{database}`')
