import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool


from rag.database.base import Base

from rag.models import knowledge_base
from rag.models import knowledge_category
from rag.models import document
from rag.models import document_versions
from rag.models import document_chunk

# 加载 .env
load_dotenv()

# 获取 Alembic 配置
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 获取数据库连接地址
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("没有配置 DATABASE_URL")

# 设置数据库连接地址
config.set_main_option(
    "sqlalchemy.url",
    DATABASE_URL.replace("%", "%%"),
)

# 告诉 Alembic 去哪里寻找模型
target_metadata = Base.metadata


def run_migrations_offline():
    """离线模式"""

    url = config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """在线模式"""

    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
