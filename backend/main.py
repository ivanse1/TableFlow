from fastapi import FastAPI

from routers import tables, reservations

app = FastAPI(title="TableFlow API")

app.include_router(tables.router)
app.include_router(reservations.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}