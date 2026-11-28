"""Regression: partial 029 imports against native UUID and different char collations.

Creates disposable isolated databases only on local MariaDB port 3317.
Never reads a deployment env or deletes an existing database.
"""
import os
from pathlib import Path
import sys
import uuid
from zipfile import ZipFile
import MySQLdb
import sqlparse

ROOT = Path(__file__).resolve().parent.parent
case = sys.argv[1]
assert case in ('native-partial','bin-partial','char-partial','native-fresh','char-fresh')
native = case.startswith('native')
database = 'skaya_fix029_' + case.replace('-','_') + '_' + uuid.uuid4().hex[:6]
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings', DJANGO_DEBUG='1', SKAYA_ENV_FILE='',
    DB_NAME=database, DB_USER='root', DB_PASSWORD='', DB_HOST='127.0.0.1', DB_PORT='3317')
sys.path.insert(0,str(ROOT/'backend'))
collation = 'utf8mb4_bin' if case=='bin-partial' else 'utf8mb4_unicode_ci'
with MySQLdb.connect(host='127.0.0.1',port=3317,user='root') as db:
    with db.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE {collation}')
import django
django.setup()
from django.db import connection, IntegrityError
from django.db.migrations.executor import MigrationExecutor
from config.models import Conversation, ModelKey, ModelUsage, SkydminAccount, SkydminChallenge, ConversationEvent
if not native:
    connection.features.has_native_uuid_field=False
    connection.data_types['UUIDField']='char(32)'
MigrationExecutor(connection).migrate([('config','0005_mcpaccess_mcpconfirmation')])
conversation_id = uuid.uuid4()
with connection.cursor() as cursor:
    cursor.execute('INSERT INTO config_conversation (id,state,messages,revision,created_at) VALUES (%s,%s,%s,1,NOW(6))',
        [str(conversation_id) if native else conversation_id.hex,'{"keep":"old-dialogue"}','[]'])
    cursor.execute("SELECT COLUMN_TYPE,CHARACTER_SET_NAME,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    parent_before=cursor.fetchone()
if case.endswith('partial'):
    with ZipFile(ROOT/'releases/skaya-build-029.zip') as archive:
        original=archive.read('sql/029-skydmin.sql').decode('utf-8')
    assert '@skaya_align_ids' not in original, 'Need the original 029 fixture'
    failure=None
    with connection.cursor() as cursor:
        for sql in sqlparse.split(original):
            try:
                cursor.execute(sql)
            except Exception as error:
                failure=error
                break
    if case!='char-partial':
        assert failure and failure.args[0] in (1005,1215,3780), repr(failure)
        print('Reproduced original 029 foreign-key failure:',case,flush=True)
    else:
        assert failure is None
    # An import may have continued after the first failure and created this FK.
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='config_modelusage' AND CONSTRAINT_NAME='config_modelusage_key_id_446de50d_fk_config_modelkey_id'")
        if not cursor.fetchone()[0]:
            cursor.execute('ALTER TABLE config_modelusage ADD CONSTRAINT config_modelusage_key_id_446de50d_fk_config_modelkey_id FOREIGN KEY (key_id) REFERENCES config_modelkey(id)')
        key_id,usage_id = uuid.uuid4(),uuid.uuid4()
        cursor.execute("INSERT INTO config_modelkey (id,label,provider,model,secret_env,secret_ciphertext,enabled,position,currency,created_at) VALUES (%s,'keep-key','cloudru','keep-model','','keep-encrypted-value',1,0,'RUB',NOW(6))",[key_id.hex])
        cursor.execute("INSERT INTO config_modelusage (id,request_id,key_label,provider,model,purpose,status,currency,error_code,created_at,conversation_id,key_id,cost) VALUES (%s,%s,'keep-key','cloudru','keep-model','dialogue','success','RUB','',NOW(6),%s,%s,.123456)",
            [usage_id.hex,uuid.uuid4().hex,conversation_id.hex,key_id.hex])
        cursor.execute("INSERT INTO config_skydminaccount (id,password_hash,updated_at) VALUES (1,'keep-owner-hash',NOW(6))")
        cursor.execute("INSERT INTO django_migrations (app,name,applied) SELECT 'config','0006_skydmin',NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name='0006_skydmin')")

fixed = (ROOT/'releases/029-skydmin.sql').read_text(encoding='utf-8')
for repeat in range(2):
    with connection.cursor() as cursor:
        for sql in sqlparse.split(fixed):
            cursor.execute(sql)
from admin_sql_compat import UUID_COLUMNS
with connection.cursor() as cursor:
    for table,columns in UUID_COLUMNS.items():
        for column in columns:
            cursor.execute("SELECT COLUMN_TYPE,CHARACTER_SET_NAME,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s",[table,column])
            assert cursor.fetchone()==parent_before,(case,table,column)
    cursor.execute("SELECT COLUMN_TYPE,CHARACTER_SET_NAME,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id'")
    assert cursor.fetchone()==parent_before
    cursor.execute("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME IN ('config_conversationevent','config_conversationanalysis','config_modelusage') AND CONSTRAINT_TYPE='FOREIGN KEY'")
    assert cursor.fetchone()[0]==4
row=Conversation.objects.get(pk=conversation_id)
assert row.state=={'keep':'old-dialogue'}
if case.endswith('partial'):
    assert SkydminAccount.objects.get(pk=1).password_hash=='keep-owner-hash'
    assert ModelKey.objects.get(pk=key_id).secret_ciphertext=='keep-encrypted-value'
    assert str(ModelUsage.objects.get(pk=usage_id).conversation_id).replace('-','')==conversation_id.hex
    assert str(ModelUsage.objects.get(pk=usage_id).cost)=='0.123456000000'
key=ModelKey.objects.create(label='after repair',provider='cloudru',model='test',secret_ciphertext='test')
usage=ModelUsage.objects.create(key=key,key_label=key.label,provider=key.provider,model=key.model,conversation=row,currency='RUB')
assert ModelUsage.objects.get(pk=usage.pk).key_id==key.id
challenge=SkydminChallenge.objects.create(binding_hash='x'*64,code_hash='y'*64,credential_stamp='z'*64,purpose='setup',expires_at=django.utils.timezone.now())
assert SkydminChallenge.objects.get(pk=challenge.pk).id==challenge.id
try:
    ConversationEvent.objects.create(conversation_id=uuid.uuid4(),action='text')
except IntegrityError:
    pass
else:
    raise AssertionError('Foreign key integrity disabled')
print('PASS:',case,'twice; parent, dialogue, credentials and costs preserved; UUID ORM writes and all 4 FKs verified')
