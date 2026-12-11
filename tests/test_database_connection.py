import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL)

print("test_database_connection.py", DATABASE_URL)

with engine.connect() as connection:
    result = connection.execute(text("SELECT version()"))
    print("数据库连接成功！")
    print(result.scalar())
