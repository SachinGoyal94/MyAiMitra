import os
import ssl
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL_ONLINE")
# TiDB Cloud requires TLS; this also verifies the server certificate (PyMySQL driver only)
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"ssl": ssl.create_default_context()})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()