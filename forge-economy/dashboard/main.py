from fastapi import FastAPI
from sqlalchemy import text

from database.database import engine


app = FastAPI(
    title="Forge Economy API",
    description="Health endpoints for the Forge Economy service.",
    version="0.1.0",
)


@app.get("/health/live", tags=["health"])
async def liveness() -> dict[str, str]:
    """Indicate that the API process is responsive."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
async def readiness() -> dict[str, str]:
    """Verify the API can reach its configured database."""
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ready"}
