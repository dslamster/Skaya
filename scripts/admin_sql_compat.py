"""Schema-only SQL to match new UUID fields to the existing conversation ID.

Never changes pre-0006 tables. Handles a failed partial 029 import with live rows.
"""
UUID_COLUMNS = {
    'config_modelkey': {'id': False},
    'config_skydminchallenge': {'id': False},
    'config_conversationevent': {'conversation_id': False},
    'config_modelusage': {'id': False, 'request_id': False, 'conversation_id': True, 'key_id': True},
    'config_conversationanalysis': {'conversation_id': False},
}


def execute_expression(expression, label):
    return [f'SET @skaya_fix_{label} = {expression};',
        f'PREPARE skaya_stmt FROM @skaya_fix_{label};', 'EXECUTE skaya_stmt;', 'DEALLOCATE PREPARE skaya_stmt;']


def compatibility_sql(foreign_keys):
    """foreign_keys: exact (table, constraint-name) pairs from migration 0006."""
    result = [
        '-- Match the actual pre-existing UUID representation; do not alter old tables.',
        "SET @skaya_parent_type = (SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id');",
        "SET @skaya_parent_charset = (SELECT CHARACTER_SET_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id');",
        "SET @skaya_parent_collation = (SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='config_conversation' AND COLUMN_NAME='id');",
        "SET @skaya_parent_definition = CONCAT(@skaya_parent_type, IF(@skaya_parent_charset IS NULL, '', CONCAT(' CHARACTER SET ', @skaya_parent_charset, ' COLLATE ', @skaya_parent_collation)));",
    ]
    valid = "EXISTS (SELECT 1 FROM information_schema.COLUMNS c JOIN information_schema.TABLES t ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME WHERE c.TABLE_SCHEMA=DATABASE() AND c.TABLE_NAME='config_conversation' AND c.COLUMN_NAME='id' AND t.ENGINE='InnoDB' AND (c.DATA_TYPE='uuid' OR (c.DATA_TYPE IN ('char','varchar') AND c.CHARACTER_MAXIMUM_LENGTH IN (32,36))))"
    result.extend(execute_expression(f"IF(({valid}), 'SELECT 1', 'SELECT * FROM SKAYA_ERROR_expected_InnoDB_conversation_with_UUID_or_char_id')",'validate'))
    pairs = ','.join("('%s','%s')" % (table,column) for table,columns in UUID_COLUMNS.items() for column in columns)
    mismatch = "NOT (COLUMN_TYPE <=> @skaya_parent_type AND CHARACTER_SET_NAME <=> @skaya_parent_charset AND COLLATION_NAME <=> @skaya_parent_collation)"
    result.append(f'SET @skaya_align_ids = EXISTS (SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND (TABLE_NAME,COLUMN_NAME) IN ({pairs}) AND {mismatch});')
    # A partial import may already have added the modelusage -> modelkey FK.
    # Drop only the four constraints introduced by 0006, only if alignment is needed.
    for index,(table,name) in enumerate(foreign_keys):
        exists = f"EXISTS (SELECT 1 FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='{table}' AND CONSTRAINT_NAME='{name}' AND CONSTRAINT_TYPE='FOREIGN KEY')"
        sql = f'ALTER TABLE `{table}` DROP FOREIGN KEY `{name}`'
        result.extend(execute_expression(f"IF(@skaya_align_ids AND {exists}, '{sql}', 'SELECT 1')",f'drop_{index}'))
    for index,(table,columns) in enumerate(UUID_COLUMNS.items()):
        parts = [f"'ALTER TABLE `{table}` '"]
        for offset,(column,nullable) in enumerate(columns.items()):
            parts.extend([f"'{', ' if offset else ''}MODIFY COLUMN `{column}` '", '@skaya_parent_definition', f"' {'NULL' if nullable else 'NOT NULL'}'"])
        expression = 'CONCAT('+', '.join(parts)+')'
        result.extend(execute_expression(f"IF(@skaya_align_ids, {expression}, 'SELECT 1')",f'align_{index}'))
    return result
