from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from flight_search_engine import router as search_router
from password_answer_hashing_integration import router as security_router
from fest_admin import router as fest_update_router
from flight_update import router as flight_update_router

app = FastAPI(title = "FLIGHT BOOKING SYSTEM")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(security_router)
app.include_router(search_router)
app.include_router(fest_update_router)
app.include_router(flight_update_router)

@app.get("/")
def root():
    return {"message": "Welcome to the Flight Booking System!"}