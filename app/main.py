from fastapi import FastAPI

from app.api.concerts import router as concerts_router


app = FastAPI(
    title="ConcertMap API",
    version="1.0.0",
)


app.include_router(concerts_router)


@app.get("/")
async def root():
    return {
        "service": "ConcertMap API",
        "status": "running",
    }