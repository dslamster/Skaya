"""Generate and verify schema-only 031 on disposable local native/char UUID schemas."""
import os
from pathlib import Path
import sys
import uuid
import MySQLdb
import sqlparse

ROOT = Path(__file__).resolve().parent.parent
kind = sys.argv[1] if len(sys.argv)>1 else 'native'
assert kind in ('native', 'char')
database = 'skaya_prompt031_' + kind + '_' + uuid.uuid4().hex[:8]
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings',DJANGO_DEBUG='1',SKAYA_ENV_FILE='',
    DB_NAME=database,DB_USER='root',DB_PASSWORD='',DB_HOST='127.0.0.1',DB_PORT='3317')
sys.path.insert(0,str(ROOT/'backend'))
with MySQLdb.connect(host='127.0.0.1',port=3317,user='root') as db:
    with db.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
import django
django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
if kind=='char':
    connection.features.has_native_uuid_field=False
    connection.data_types['UUIDField']='char(32)'
MigrationExecutor(connection).migrate([('config','0006_skydmin')])
loader=MigrationLoader(connection)
state=loader.project_state([('config','0006_skydmin')])
with connection.schema_editor(collect_sql=True,atomic=False) as editor:
    loader.get_migration('config','0007_assistant_instructions').apply(state,editor)
ddl=editor.collected_sql
result=['-- Build 031: schema only. Select the existing database in phpMyAdmin first.',
    '-- Requires fixed 029 / config 0006_skydmin. Equivalent to config 0007_assistant_instructions.',
    '-- No UUID changes, no keys, owner instructions or visitor data. Safe to repeat.', 'SET NAMES utf8mb4;']
for sql in ddl:
    if sql.startswith('CREATE TABLE '):
        result.append(sql.replace('CREATE TABLE ','CREATE TABLE IF NOT EXISTS ',1).rstrip(';')+
            ' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;')
    elif sql.startswith('ALTER TABLE `config_modelusage` ADD COLUMN `instructions_revision`'):
        value=sql.rstrip(';').replace("'","''")
        result.extend(["SET @skaya_prompt_ddl = IF((SELECT COUNT(*)=0 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_modelusage' AND COLUMN_NAME='instructions_revision'), '"+value+"', 'SELECT 1');",
            'PREPARE skaya_prompt_stmt FROM @skaya_prompt_ddl;', 'EXECUTE skaya_prompt_stmt;', 'DEALLOCATE PREPARE skaya_prompt_stmt;'])
    elif not sql.startswith('--'):
        raise AssertionError(sql)
result.append("INSERT INTO django_migrations (app,name,applied) SELECT 'config','0007_assistant_instructions',NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name='0007_assistant_instructions');")
patch='\n\n'.join(result)+'\n'
destination=ROOT/'releases/031-instructions.sql'
if destination.exists():
    assert destination.read_text(encoding='utf-8')==patch, 'DDL changed: review and regenerate deliberately'
else:
    destination.write_text(patch,encoding='utf-8')
from config.models import Conversation, ModelKey, ModelUsage, SkydminAccount
# Verify 031 against its historical schema even after newer fields are added.
apps031=MigrationLoader(connection).project_state([('config','0007_assistant_instructions')]).apps
AssistantPromptSettings=apps031.get_model('config','AssistantPromptSettings')
AssistantInstructionVersion=apps031.get_model('config','AssistantInstructionVersion')
conversation=Conversation.objects.create(state={'keep':'old-state'})
key=ModelKey.objects.create(label='old-key',provider='cloudru',model='old-model',secret_ciphertext='keep-ciphertext')
# The current ORM includes the new field: insert old-schema usage before adding it.
with connection.cursor() as cursor:
    cursor.execute("SELECT COLUMN_TYPE,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    old_id=cursor.fetchone()
    cursor.execute("INSERT INTO config_modelusage (id,request_id,key_label,provider,model,purpose,status,currency,error_code,created_at,key_id,cost) VALUES (%s,%s,'old-key','cloudru','old-model','dialogue','success','RUB','',NOW(6),%s,.1234)",
        [str(uuid.uuid4()) if kind=='native' else uuid.uuid4().hex,str(uuid.uuid4()) if kind=='native' else uuid.uuid4().hex,str(key.id) if kind=='native' else key.id.hex])
SkydminAccount.objects.create(password_hash='keep-owner-hash')
for repeat in range(2):
    with connection.cursor() as cursor:
        for statement in sqlparse.split(patch):
            cursor.execute(statement)
    if repeat==0:
        AssistantPromptSettings.objects.create(draft_text='keep-owner-draft',draft_version=1,active_revision=1)
        AssistantInstructionVersion.objects.create(revision=1,text='keep-published-instruction')
conversation.refresh_from_db(); key.refresh_from_db()
assert conversation.state=={'keep':'old-state'} and key.secret_ciphertext=='keep-ciphertext'
assert str(ModelUsage.objects.get().cost)=='0.123400000000' and ModelUsage.objects.get().instructions_revision is None
assert SkydminAccount.objects.get().password_hash=='keep-owner-hash'
assert AssistantPromptSettings.objects.get().draft_text=='keep-owner-draft'
assert AssistantInstructionVersion.objects.get().text=='keep-published-instruction'
with connection.cursor() as cursor:
    cursor.execute("SELECT COLUMN_TYPE,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    assert old_id==cursor.fetchone()
assert ('config','0007_assistant_instructions') in MigrationLoader(connection).applied_migrations
print('PASS 031:',kind,'UUID; imported twice; old conversations, key, password, cost and published/draft instructions preserved; Django schema-only migration recorded')
# Only the freshly generated, verified local database may be removed.
connection.close()
assert database.startswith('skaya_prompt031_') and len(database)<64
with MySQLdb.connect(host='127.0.0.1',port=3317,user='root') as db:
    with db.cursor() as cursor:
        cursor.execute(f'DROP DATABASE `{database}`')
