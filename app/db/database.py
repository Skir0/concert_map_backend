import logging

from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from dotenv import load_dotenv
import os

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
)


@event.listens_for(engine.sync_engine, "connect")
def log_connection(dbapi_connection, connection_record):
    logger.info("Database connection established")


@event.listens_for(engine.sync_engine, "handle_error")
def log_database_error(context):
    logger.error("Database operation failed (%s)", type(context.original_exception).__name__)


async_session = async_sessionmaker(
    engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with async_session() as session:
        yield session
