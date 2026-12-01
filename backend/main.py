from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import auth, tables, reservations


app = FastAPI(title="TableFlow API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth.router)
app.include_router(tables.router)
app.include_router(reservations.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}