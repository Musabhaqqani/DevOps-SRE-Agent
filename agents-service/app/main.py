import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI
from sqlalchemy import text

from app.integrations.db import get_engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("agents_service")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = get_engine()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    logger.info("Connected to the database")

    redis_client = redis.from_url(os.environ["REDIS_URL"])
    await redis_client.ping()
    logger.info("Connected to Redis")
    app.state.redis = redis_client

    try:
        yield
    finally:
        await redis_client.aclose()
        engine.dispose()


app = FastAPI(title="agents-service", lifespan=lifespan)
