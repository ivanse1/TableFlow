from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import auth, events, reservations, restaurant, staff, tables


app = FastAPI(title="TableFlow API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=auth.BROWSER_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth.router)
app.include_router(events.router)
app.include_router(restaurant.router)
app.include_router(staff.router)
app.include_router(tables.router)
app.include_router(reservations.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}