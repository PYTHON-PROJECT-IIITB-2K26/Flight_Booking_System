from contextlib import asynccontextmanager
import json
from pathlib import Path
import secrets
from typing import Dict, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from flight_search_engine import router as search_router
from password_answer_hashing_integration import router as security_router
from fest_admin import router as fest_update_router
from flight_update import router as flight_update_router
from passenger_module import (
    FILE_LOCK,
    admin_router,
    load_seat_availability,
    load_user_data,
    normalize,
    passenger_router,
    save_user_data,
    seat_fields,
    timestamp,
)
from cancellation_API import router as cancellation_router

# Runtime-generated credentials (regenerated on every server startup)
ADMIN_CREDENTIALS: Dict[str, str] = {"admin_id": "", "access_key": ""}


EPHEMERAL_ADMIN_FILE = Path(__file__).resolve().parent / ".admin_ephemeral.json"


def _generate_admin_credentials() -> Dict[str, str]:
    admin_id = f"ADM-{secrets.token_hex(3).upper()}"
    access_key = secrets.token_hex(8).upper()
    ADMIN_CREDENTIALS["admin_id"] = admin_id
    ADMIN_CREDENTIALS["access_key"] = access_key
    try:
        EPHEMERAL_ADMIN_FILE.write_text(
            json.dumps(
                {
                    "admin_id": admin_id,
                    "access_key": access_key,
                },
                indent=4,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass
    return ADMIN_CREDENTIALS


@asynccontextmanager
async def lifespan(app: FastAPI):
    creds = _generate_admin_credentials()
    border = "=" * 58
    print(f"\n{border}")
    print("  FLIGHT BOOKING SYSTEM - ADMIN SESSION CREDENTIALS")
    print(border)
    print(f"  Admin ID   : {creds['admin_id']}")
    print(f"  Access Key : {creds['access_key']}")
    print(f"{border}\n", flush=True)
    yield


app = FastAPI(title="FLIGHT BOOKING SYSTEM", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_valid_admin(admin_id: Optional[str], access_key: Optional[str]) -> bool:
    expected_id = ADMIN_CREDENTIALS.get("admin_id", "")
    expected_key = ADMIN_CREDENTIALS.get("access_key", "")
    if not expected_id or not expected_key or not admin_id or not access_key:
        return False
    return secrets.compare_digest(admin_id.strip(), expected_id) and secrets.compare_digest(
        access_key.strip(), expected_key
    )


def verify_admin_credentials(
    x_admin_id: Optional[str] = Header(default=None, alias="X-Admin-ID"),
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
    x_member_username: Optional[str] = Header(default=None, alias="X-Member-Username"),
) -> Dict[str, str]:
    if _is_valid_admin(x_admin_id, x_admin_key):
        return {"admin_id": x_admin_id, "role": "admin"}
    if not x_admin_id and not x_admin_key and x_member_username and x_member_username.strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required. Passenger accounts cannot access admin endpoints.",
        )
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing Admin ID / Access Key.",
    )


@app.middleware("http")
async def attach_identity_middleware(request: Request, call_next):
    """Bridge Streamlit member/admin headers into request.state for passenger_module."""
    admin_id = request.headers.get("X-Admin-ID")
    admin_key = request.headers.get("X-Admin-Key")
    member_username = request.headers.get("X-Member-Username")

    if _is_valid_admin(admin_id, admin_key):
        request.state.current_user = {
            "username": "admin",
            "role": "admin",
            "is_admin": True,
        }
    elif member_username and member_username.strip():
        request.state.current_user = {
            "username": member_username.strip(),
            "role": "passenger",
            "is_admin": False,
        }

    return await call_next(request)


# --- Admin Auth Verification Endpoint ---

class AdminLoginPayload(BaseModel):
    admin_id: str = Field(..., min_length=1)
    access_key: str = Field(..., min_length=1)


@app.post("/admin/auth/verify", tags=["Admin Auth"])
def verify_admin_login(payload: AdminLoginPayload):
    if not _is_valid_admin(payload.admin_id, payload.access_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Admin ID or Access Key.",
        )
    return {"authenticated": True, "admin_id": payload.admin_id.strip()}


# --- Member Helper Endpoints (Sync Search -> Passenger Module) ---

class FlightSelectionPayload(BaseModel):
    flight_id: str
    departure_date: str
    seat_type: str = "Economy"
    passenger_category: str = "Normal"
    passenger_count: int = Field(..., ge=1, le=9)
    total_fare: float = Field(..., ge=0)


@app.post("/passenger/select-flight", tags=["Passenger Checkout"])
def save_flight_selection(
    payload: FlightSelectionPayload,
    x_member_username: Optional[str] = Header(default=None, alias="X-Member-Username"),
):
    """Persist selected flight into user_data.json so passenger_module picks up exact fare, cabin, and count."""
    username = (x_member_username or "guest").strip()
    record = {
        "username": username,
        "flight_id": payload.flight_id.strip().upper(),
        "departure_date": payload.departure_date.strip()[:10],
        "seat_type": payload.seat_type.strip().title(),
        "passenger_category": payload.passenger_category.strip().title(),
        "passenger_count": payload.passenger_count,
        "total_fare": int(round(payload.total_fare)),
        "total_price": int(round(payload.total_fare)),
        "currency": "INR",
        "status": "AWAITING_PASSENGER_DETAILS",
        "selected_at": timestamp(),
    }
    with FILE_LOCK:
        records = load_user_data()
        records.append(record)
        save_user_data(records)
    return {"message": "Flight selection saved.", "selection": record}


@app.get("/passenger/seat-map/{flight_id}/{departure_date}/{seat_type}", tags=["Passenger Checkout"])
def get_seat_map(flight_id: str, departure_date: str, seat_type: str):
    """Return available count and currently booked seat numbers from seat_availability.json."""
    seat_data = load_seat_availability()
    day_data = seat_data.get(departure_date[:10], {})
    flight_key = next((k for k in day_data if normalize(k) == normalize(flight_id)), None)
    if flight_key is None:
        raise HTTPException(
            status_code=404,
            detail=f"No seat data found for {flight_id} on {departure_date[:10]}.",
        )

    entry = day_data[flight_key]
    available_key, booked_key = seat_fields(seat_type)
    available_count = int(entry.get(available_key, 0))
    booked_seats = sorted(int(s) for s in entry.get(booked_key, []) if str(s).isdigit())
    total_seats = max(
        available_count + len(booked_seats),
        max(booked_seats) if booked_seats else 0,
    )
    return {
        "flight_id": flight_key,
        "departure_date": departure_date[:10],
        "seat_type": seat_type.title(),
        "available_count": available_count,
        "booked_seats": booked_seats,
        "total_seats": total_seats,
    }


# --- Member Routers ---
app.include_router(security_router)
app.include_router(search_router)
app.include_router(passenger_router)
app.include_router(cancellation_router)

# --- Admin Routers (Strictly Protected by Terminal-Generated Admin ID & Access Key) ---
admin_auth_dep = [Depends(verify_admin_credentials)]
app.include_router(flight_update_router, dependencies=admin_auth_dep)
app.include_router(fest_update_router, dependencies=admin_auth_dep)
app.include_router(admin_router, dependencies=admin_auth_dep)


@app.get("/")
def root():
    return {"message": "Welcome to the Flight Booking System!"}