"""Connects to the SQLite database, which is one file: disaster_app.db."""
import secrets

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from settings import DATA_DIR

engine = create_engine(
    f"sqlite:///{(DATA_DIR / 'disaster_app.db').as_posix()}",
    connect_args={'check_same_thread': False},      # FastAPI uses more than one thread
)
SessionLocal = sessionmaker(autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def prepare_database():
    """Make missing tables, and bring a database from an older version up to date."""
    import models_db  # noqa: F401  (tells Base which tables there are; it cannot be at the top, because it needs Base)
    with engine.begin() as connection:
        # Teams from before there were pass keys belong to nobody. They join again with the key.
        if inspect(connection).has_table('teams') and 'operation_id' not in _columns(connection, 'teams'):
            connection.execute(text('DROP TABLE teams'))
        # The app once had an automatic mode. Now a person always decides, so the switch is gone.
        if inspect(connection).has_table('operations') and 'auto_send' in _columns(connection, 'operations'):
            connection.execute(text('ALTER TABLE operations DROP COLUMN auto_send'))
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            existing = _columns(connection, table.name)
            for column in table.columns:
                if column.name not in existing:
                    kind = column.type.compile(engine.dialect)
                    connection.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {column.name} {kind}'))
        _put_old_data_in_an_operation(connection)


def _columns(connection, table_name):
    return {column['name'] for column in inspect(connection).get_columns(table_name)}


def _put_old_data_in_an_operation(connection):
    """Before there were operations, all accounts shared all zones. They keep doing that in one operation."""
    old_data = 'SELECT 1 FROM users WHERE operation_id IS NULL UNION SELECT 1 FROM zones WHERE operation_id IS NULL'
    if not connection.execute(text(old_data)).first():
        return
    operation = connection.execute(
        text('INSERT INTO operations (pass_key, created_at) VALUES (:key, CURRENT_TIMESTAMP)'),
        {'key': new_pass_key()}).lastrowid
    connection.execute(text('UPDATE users SET operation_id = :id WHERE operation_id IS NULL'), {'id': operation})
    connection.execute(text("""
        UPDATE zones SET operation_id = :id, number = id,
            saved_count = CASE WHEN status = 'rescued' THEN victim_count ELSE 0 END,
            saved_at_closing = CASE WHEN status = 'rescued' THEN victim_count ELSE 0 END
        WHERE operation_id IS NULL"""), {'id': operation})


def new_pass_key():
    """Easy to read out on a phone call, such as river-4821-boat."""
    words = ('river', 'boat', 'hill', 'bridge', 'rope', 'lamp', 'tent', 'road', 'rain', 'stone',
             'tree', 'drum', 'flag', 'field', 'lake', 'train', 'wheel', 'cloud', 'mango', 'tiger')
    return f'{secrets.choice(words)}-{secrets.randbelow(9000) + 1000}-{secrets.choice(words)}'
