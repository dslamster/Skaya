"""Generate schema-only MySQL 8 / MariaDB compatible patch; optional local SQL review.

Usage: python scripts/admin-sql.py [--check-local]
Always uses the isolated local database on 3317, never a deployment env.
"""
import os
from pathlib import Path
import re
import sys
import MySQLdb
import sqlparse
from admin_sql_compat import compatibility_sql

ROOT = Path(__file__).resolve().parent.parent
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings', DJANGO_DEBUG='1', SKAYA_ENV_FILE='',
    DB_NAME='skaya_admin_sql_review', DB_USER='root', DB_PASSWORD='', DB_HOST='127.0.0.1', DB_PORT='3317')
sys.path.insert(0, str(ROOT / 'backend'))
with MySQLdb.connect(host='127.0.0.1', port=3317, user='root') as db:
    with db.cursor() as cursor:
        cursor.execute('CREATE DATABASE IF NOT EXISTS skaya_admin_sql_review CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
import django
django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader

# Use a portable initial DDL; compatibility SQL then reads the existing ID definition.
connection.features.has_native_uuid_field = False
connection.data_types['UUIDField'] = 'char(32)'
loader = MigrationLoader(connection)
migration = loader.get_migration('config','0006_skydmin')
state = loader.project_state([('config','0005_mcpaccess_mcpconfirmation')])
with connection.schema_editor(collect_sql=True) as editor:
    migration.apply(state, editor)
ddl = editor.collected_sql

def conditional(sql, predicate, index):
    value = sql.rstrip(';').replace("'", "''")
    return [f"SET @skaya_ddl_{index} = IF(({predicate}), '{value}', 'SELECT 1');",
        f'PREPARE skaya_stmt FROM @skaya_ddl_{index};', 'EXECUTE skaya_stmt;', 'DEALLOCATE PREPARE skaya_stmt;']

result = ['-- Build 029: schema only, after 021 / config 0005.',
    '-- SELECT YOUR DATABASE IN phpMyAdmin BEFORE IMPORT. No account, key or visitor data.',
    '-- Equivalent to config migration 0006_skydmin; do not run both paths.',
    'SET NAMES utf8mb4;']
constraints = []
for statement in ddl:
    match = re.match(r'ALTER TABLE `([^`]+)` ADD CONSTRAINT `([^`]+)`', statement)
    if match:
        constraints.append(match.groups())
aligned = False
for index, sql in enumerate(ddl):
    if sql.startswith('--'):
        continue
    if sql.startswith('CREATE TABLE '):
        result.append(sql.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1).rstrip(';') + ' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;')
    elif sql.startswith('ALTER TABLE `config_conversation` ADD COLUMN'):
        result.extend(conditional(sql,"SELECT COUNT(*)=0 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='last_activity_at'",index))
    elif sql.startswith('CREATE INDEX '):
        if not aligned:
            result.extend(compatibility_sql(constraints))
            aligned = True
        match = re.match(r'CREATE INDEX `([^`]+)` ON `([^`]+)`',sql)
        assert match, sql
        name, table = match.groups()
        result.extend(conditional(sql,f"SELECT COUNT(*)=0 FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='{table}' AND INDEX_NAME='{name}'",index))
    elif sql.startswith('ALTER TABLE ') and ' ADD CONSTRAINT ' in sql:
        match = re.match(r'ALTER TABLE `([^`]+)` ADD CONSTRAINT `([^`]+)`',sql)
        assert match, sql
        table, name = match.groups()
        result.extend(conditional(sql,f"SELECT COUNT(*)=0 FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='{table}' AND CONSTRAINT_NAME='{name}'",index))
    else:
        raise AssertionError('Unexpected DDL: '+sql)
result.append("INSERT INTO django_migrations (app,name,applied) SELECT 'config','0006_skydmin',NOW(6) WHERE NOT EXISTS (SELECT 1 FROM django_migrations WHERE app='config' AND name='0006_skydmin');")
patch = '\n\n'.join(result)+'\n'
assert not re.search(r'\b(id|conversation_id|key_id|request_id)`?\s+uuid\b',patch,re.I)
assert 'char(32)' in patch and 'INSERT INTO config_' not in patch
destination = ROOT / 'releases/029-skydmin.sql'
destination.write_text(patch, encoding='utf-8')
(ROOT / 'releases/029-skydmin-fixed.sql').write_text(patch, encoding='utf-8')
print('Generated', destination.name, len(patch.encode('utf-8')), 'bytes; adaptive UUID types; schema only')

if '--check-local' in sys.argv:
    executor = MigrationExecutor(connection)
    installed = executor.loader.applied_migrations
    if ('config','0006_skydmin') not in installed:
        executor.migrate([('config','0005_mcpaccess_mcpconfirmation')])
    for repeat in range(2):
        with connection.cursor() as cursor:
            for statement in sqlparse.split(patch):
                cursor.execute(statement)
    from config.models import Conversation, ModelUsage, ModelKey, SkydminAccount
    assert not SkydminAccount.objects.exists() and not ModelKey.objects.exists() and not ModelUsage.objects.exists()
    row = Conversation.objects.create()
    row.delete()
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATA_TYPE,CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_modelusage' AND COLUMN_NAME='id'")
        assert cursor.fetchone()==('char',32)
    assert ('config','0006_skydmin') in MigrationLoader(connection).applied_migrations
    print('PASS: patch imported twice on isolated MySQL-compatible char(32) schema; ORM/FKs and migration record verified; no seed data')
