"""
Flight Booking API - Passenger, Seat Reservation and Mock Payment API
==========================================================

Purpose
-------
This router handles group passenger details, numeric seat selection,
seat availability updates and simulated payments.

Technology: Python, FastAPI, Pydantic and JSON files.
No SQL database, real authentication, real payment gateway or live airline
service is used.

Files expected in the same project directory:
    flight_database.json       supplied by the flight team
    seat_availability.json    supplied by the seat/flight team
    user_data.json            created by this module
    bookings.json             created by this module
    payments.json             created by this module

Run the complete application through main.py after including:
    from passenger_module import router as passenger_router
    app.include_router(passenger_router)

Authorization is a course-project simulation using X-Role and X-Username.
It is not production authentication. The frontend must send the username
of the logged-in account; never accept another username in the request body.
"""

# =====================================================================
# SECTION 1 - SETTINGS
# File paths, limits and application constants.
# =====================================================================

from pathlib import Path
from datetime import date, datetime, timezone
from typing import List, Optional, Literal
import json
import os
import tempfile
import uuid

from fastapi import APIRouter, Header, HTTPException, Depends
from pydantic import BaseModel, Field, field_validator, model_validator

router = APIRouter(tags=["Passenger Details, Seats and Mock Payments"])

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR  # Teammates supplied these JSON files beside the Python files.

FLIGHT_FILE = DATA_DIR / "flight_database.json"
SEAT_FILE = DATA_DIR / "seat_availability.json"
USER_DATA_FILE = DATA_DIR / "user_data.json"
BOOKING_FILE = DATA_DIR / "bookings.json"
PAYMENT_FILE = DATA_DIR / "payments.json"
USER_ACCOUNT_FILE = DATA_DIR / "userdata.json"

MAX_PASSENGERS = 9
ALLOWED_GENDERS = {"male", "female", "other", "prefer not to say"}
ALLOWED_PAYMENT_METHODS = {"upi", "card", "net_banking", "wallet"}

# =====================================================================
# SECTION 2 - STORAGE
# Safe JSON loading and saving functions.
# =====================================================================

def load_json(path: Path, default):
    """Load a JSON file. Create it with default data if it does not exist."""
    if not path.exists():
        save_json(path, default)
        return default
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Damaged JSON file: {path.name}") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Cannot read {path.name}") from exc


def save_json(path: Path, data):
    """Write JSON through a temporary file to reduce risk of partial writes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as temp_file:
            json.dump(data, temp_file, indent=4, ensure_ascii=False)
            temp_file.write("\n")
            temp_name = temp_file.name
        os.replace(temp_name, path)
    except OSError as exc:
        if temp_name and os.path.exists(temp_name):
            os.remove(temp_name)
        raise HTTPException(status_code=500, detail=f"Cannot save {path.name}") from exc


def load_flights():
    data = load_json(FLIGHT_FILE, {})
    if not isinstance(data, dict):
        raise HTTPException(status_code=500, detail="flight_database.json must contain an object")
    return data


def load_seats():
    data = load_json(SEAT_FILE, {})
    if not isinstance(data, dict):
        raise HTTPException(status_code=500, detail="seat_availability.json must contain an object")
    return data


def load_user_data():
    return load_json(USER_DATA_FILE, [])


def load_bookings():
    return load_json(BOOKING_FILE, [])


def load_payments():
    return load_json(PAYMENT_FILE, [])


def ensure_seat_fields(seat_record: dict):
    """Add missing fields without overwriting existing availability or bookings."""
    seat_record.setdefault("booked_seats_economy", [])
    seat_record.setdefault("booked_seats_business", [])
    # Initial supplied counts are treated as total capacity only when these
    # total fields are absent. Existing total fields are never reset.
    seat_record.setdefault("total_seats_economy", seat_record.get("available_seats_economy", 0)
                           + len(seat_record["booked_seats_economy"]))
    seat_record.setdefault("total_seats_business", seat_record.get("available_seats_business", 0)
                           + len(seat_record["booked_seats_business"]))
    return seat_record

# =====================================================================
# SECTION 3 - PYDANTIC MODELS
# Request validation and response structure.
# =====================================================================

class PassengerInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    age: int = Field(..., ge=0, le=120)
    gender: str = Field(..., min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Passenger name cannot be empty")
        return value.strip()

    @field_validator("gender", mode="before")
    @classmethod
    def clean_gender(cls, value):
        if not isinstance(value, str):
            raise ValueError("Gender must be text")
        cleaned = value.strip().casefold()
        if cleaned not in ALLOWED_GENDERS:
            raise ValueError("Gender must be Male, Female, Other or Prefer not to say")
        return cleaned


class PassengerListInput(BaseModel):
    flight_id: str = Field(..., min_length=1)
    departure_date: date
    seat_type: Literal["Economy", "Business"]
    passengers: List[PassengerInput] = Field(..., min_length=1, max_length=MAX_PASSENGERS)

    @field_validator("flight_id", mode="before")
    @classmethod
    def clean_flight_id(cls, value):
        if not isinstance(value, str):
            raise ValueError("flight_id must be text")
        return value.strip().upper()

    @field_validator("seat_type", mode="before")
    @classmethod
    def clean_seat_type(cls, value):
        if not isinstance(value, str):
            raise ValueError("seat_type must be text")
        value = value.strip().casefold()
        if value not in {"economy", "business"}:
            raise ValueError("seat_type must be Economy or Business")
        return value.title()


class SeatSelectionInput(BaseModel):
    seat_numbers: List[int] = Field(..., min_length=1, max_length=MAX_PASSENGERS)

    @field_validator("seat_numbers")
    @classmethod
    def validate_unique_seats(cls, values):
        if any(seat < 1 for seat in values):
            raise ValueError("Seat numbers must be positive integers")
        if len(values) != len(set(values)):
            raise ValueError("Duplicate seat numbers are not allowed")
        return values


class MockPaymentInput(BaseModel):
    booking_id: str = Field(..., min_length=1)
    payment_method: str = "upi"
    simulate_success: bool = True

    @field_validator("payment_method", mode="before")
    @classmethod
    def validate_method(cls, value):
        if not isinstance(value, str):
            raise ValueError("Payment method must be text")
        value = value.strip().casefold()
        if value not in ALLOWED_PAYMENT_METHODS:
            raise ValueError("Choose UPI, Card, Net_Banking or Wallet")
        return value


# =====================================================================
# SECTION 4 - HELPER FUNCTIONS
# Authorization, record lookup, validation, booking and payment logic.
# =====================================================================

def normalize(value: str) -> str:
    return value.strip().casefold()


def require_passenger(
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_username: Optional[str] = Header(default=None, alias="X-Username")
):
    """Return the normalized account username for passenger-only endpoints."""
    if not x_role:
        raise HTTPException(status_code=401, detail="Missing X-Role header")
    if normalize(x_role) != "passenger":
        raise HTTPException(status_code=403, detail="Passenger role required")
    if not x_username or not x_username.strip():
        raise HTTPException(status_code=401, detail="Missing X-Username header")
    username = x_username.strip()
    # userdata.json is the teammate-provided account list. Password hashes
    # are never returned or modified by this module.
    accounts = load_json(USER_ACCOUNT_FILE, [])
    if not any(normalize(account.get("username", "")) == normalize(username)
               for account in accounts):
        raise HTTPException(status_code=404, detail="Username is not registered")
    return username


def require_admin(
    x_role: Optional[str] = Header(default=None, alias="X-Role")
):
    if not x_role:
        raise HTTPException(status_code=401, detail="Missing X-Role header")
    if normalize(x_role) != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return True


def find_flight(flight_id: str):
    flights = load_flights()
    wanted = normalize(flight_id)
    for flight in flights.values():
        if normalize(str(flight.get("flight_id", ""))) == wanted:
            return flight
    raise HTTPException(status_code=404, detail="Flight not found")


def find_seat_record(departure_date: date, flight_id: str):
    seats_db = load_seats()
    date_key = departure_date.isoformat()
    if date_key not in seats_db:
        raise HTTPException(status_code=404, detail="No seat data for this departure date")
    flight_key = next((key for key in seats_db[date_key]
                       if normalize(key) == normalize(flight_id)), None)
    if flight_key is None:
        raise HTTPException(status_code=404, detail="Flight seat record not found for this date")
    record = ensure_seat_fields(seats_db[date_key][flight_key])
    return seats_db, date_key, flight_key, record


def seat_field_names(seat_type: str):
    suffix = "economy" if normalize(seat_type) == "economy" else "business"
    return (f"available_seats_{suffix}", f"total_seats_{suffix}", f"booked_seats_{suffix}")


def find_booking(booking_id: str):
    bookings = load_bookings()
    for booking in bookings:
        if booking.get("booking_id") == booking_id:
            return bookings, booking
    raise HTTPException(status_code=404, detail="Booking not found")


def check_booking_owner(booking: dict, username: str):
    if normalize(booking.get("username", "")) != normalize(username):
        raise HTTPException(status_code=403, detail="You cannot access another user's booking")


def calculate_total_price(flight: dict, passenger_count: int, seat_type: str,
                          quoted_total: Optional[float] = None) -> int:
    """Use a saved quote when supplied by the trusted booking integration;
    otherwise calculate base_price x passenger count as a safe fallback."""
    if quoted_total is not None:
        if quoted_total <= 0:
            raise HTTPException(status_code=400, detail="Invalid quoted fare")
        return round(quoted_total)
    base_price = flight.get("base_price")
    if not isinstance(base_price, (int, float)) or base_price <= 0:
        raise HTTPException(status_code=500, detail="Flight base_price is missing or invalid")
    # Current flight_database.json has one base_price and does not distinguish
    # cabin fares. A separate cabin price should be supplied by the pricing team.
    return round(base_price * passenger_count)


def release_booking_seats(booking: dict):
    """Release this booking's seats after failed mock payment or cancellation."""
    seats_db, date_key, flight_key, record = find_seat_record(
        date.fromisoformat(booking["departure_date"]), booking["flight_id"]
    )
    available_field, _, booked_field = seat_field_names(booking["seat_type"])
    booked = record[booked_field]
    released = [seat for seat in booking.get("seat_numbers", []) if seat in booked]
    if released:
        record[booked_field] = [seat for seat in booked if seat not in released]
        record[available_field] += len(released)
        seats_db[date_key][flight_key] = record
        save_json(SEAT_FILE, seats_db)

# =====================================================================
# SECTION 5 - API ENDPOINTS
# Passenger information, seat selection, booking and mock payment.
# =====================================================================

@router.get("/passenger/seats/{flight_id}", summary="View seat availability")
def get_seat_availability(
    flight_id: str,
    departure_date: date,
    seat_type: Literal["Economy", "Business"] = "Economy"
):
    """Return remaining seats and booked numeric seat numbers for a flight/date."""
    find_flight(flight_id)
    _, _, _, record = find_seat_record(departure_date, flight_id)
    available_field, total_field, booked_field = seat_field_names(seat_type)
    return {
        "flight_id": flight_id.upper(),
        "departure_date": departure_date.isoformat(),
        "seat_type": seat_type,
        "total_seats": record[total_field],
        "available_seats": record[available_field],
        "booked_seat_numbers": sorted(record[booked_field])
    }


@router.post("/passenger/bookings", status_code=201, summary="Create group booking and save passenger details")
def create_group_booking(
    request: PassengerListInput,
    username: str = Depends(require_passenger)
):
    """Validate passenger details and create a pending-payment booking.

    Seat numbers are selected in the next endpoint. No seat count is reduced
    until the user submits the complete seat selection.
    """
    if request.departure_date < date.today():
        raise HTTPException(status_code=400, detail="Cannot book a flight in the past")
    flight = find_flight(request.flight_id)
    _, _, _, seat_record = find_seat_record(request.departure_date, request.flight_id)
    available_field, _, _ = seat_field_names(request.seat_type)
    if len(request.passengers) > seat_record[available_field]:
        raise HTTPException(status_code=409, detail="Not enough seats available")

    user_data = load_user_data()
    bookings = load_bookings()
    # Prevent duplicate active booking by the same account for the same flight/date.
    for existing in bookings:
        if (normalize(existing.get("username", "")) == normalize(username)
            and normalize(existing.get("flight_id", "")) == normalize(request.flight_id)
            and existing.get("departure_date") == request.departure_date.isoformat()
            and existing.get("status") in {"PENDING_SEATS", "PENDING_PAYMENT", "CONFIRMED"}):
            raise HTTPException(status_code=409, detail="You already have an active booking for this flight")

    booking_id = "SB-" + uuid.uuid4().hex[:10].upper()
    total_price = calculate_total_price(flight, len(request.passengers), request.seat_type)
    passenger_records = []
    for index, passenger in enumerate(request.passengers, start=1):
        passenger_records.append({
            "passenger_number": index,
            "name": passenger.name,
            "age": passenger.age,
            "gender": passenger.gender
        })

    booking = {
        "booking_id": booking_id,
        "username": username,
        "flight_id": request.flight_id,
        "departure_date": request.departure_date.isoformat(),
        "passenger_count": len(passenger_records),
        "seat_type": request.seat_type,
        "passengers": passenger_records,
        "seat_numbers": [],
        "total_price": total_price,
        "status": "PENDING_SEATS",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    bookings.append(booking)
    user_data.append({
        "booking_id": booking_id,
        "username": username,
        "flight_id": request.flight_id,
        "departure_date": request.departure_date.isoformat(),
        "passengers": passenger_records
    })
    # Save both files. If the second save fails, the booking remains visible;
    # team can recover by matching booking_id. For stronger multi-file atomicity,
    # combine these records in one JSON file in a future improvement.
    save_json(BOOKING_FILE, bookings)
    save_json(USER_DATA_FILE, user_data)
    return {
        "message": "Passenger details saved. Select seats to continue.",
        "booking_id": booking_id,
        "passenger_count": len(passenger_records),
        "total_price": total_price,
        "currency": "INR",
        "status": booking["status"]
    }


@router.post("/passenger/bookings/{booking_id}/seats", summary="Select and temporarily reserve seats")
def select_seats(
    booking_id: str,
    request: SeatSelectionInput,
    username: str = Depends(require_passenger)
):
    bookings, booking = find_booking(booking_id)
    check_booking_owner(booking, username)
    if booking["status"] != "PENDING_SEATS":
        raise HTTPException(status_code=409, detail="This booking is not awaiting seat selection")
    if len(request.seat_numbers) != booking["passenger_count"]:
        raise HTTPException(status_code=422, detail="Select exactly one seat for every passenger")

    seats_db, date_key, flight_key, record = find_seat_record(
        date.fromisoformat(booking["departure_date"]), booking["flight_id"]
    )
    available_field, total_field, booked_field = seat_field_names(booking["seat_type"])
    total = record[total_field]
    booked = set(record[booked_field])
    requested = set(request.seat_numbers)
    if any(number > total for number in requested):
        raise HTTPException(status_code=422, detail=f"Seat numbers must be between 1 and {total}")
    already_taken = requested.intersection(booked)
    if already_taken:
        raise HTTPException(status_code=409, detail=f"Seats already booked: {sorted(already_taken)}")
    if record[available_field] < len(requested):
        raise HTTPException(status_code=409, detail="Not enough seats available")

    # Validate everything before changing the JSON record.
    record[booked_field] = sorted(booked.union(requested))
    record[available_field] -= len(requested)
    seats_db[date_key][flight_key] = record
    booking["seat_numbers"] = sorted(requested)
    booking["status"] = "PENDING_PAYMENT"
    save_json(SEAT_FILE, seats_db)
    save_json(BOOKING_FILE, bookings)
    return {
        "message": "Seats temporarily reserved. Complete mock payment.",
        "booking_id": booking_id,
        "seat_numbers": sorted(requested),
        "available_seats": record[available_field],
        "total_price": booking["total_price"],
        "status": booking["status"]
    }


@router.get("/passenger/bookings/{booking_id}", summary="View own booking")
def get_booking(booking_id: str, username: str = Depends(require_passenger)):
    _, booking = find_booking(booking_id)
    check_booking_owner(booking, username)
    return booking


@router.post("/passenger/payments/mock", status_code=201, summary="Simulate booking payment")
def mock_payment(
    request: MockPaymentInput,
    username: str = Depends(require_passenger)
):
    bookings, booking = find_booking(request.booking_id)
    check_booking_owner(booking, username)
    if booking["status"] != "PENDING_PAYMENT":
        raise HTTPException(status_code=409, detail="Booking is not awaiting payment")

    payments = load_payments()
    if any(p.get("booking_id") == request.booking_id and p.get("status") == "SUCCESS"
           for p in payments):
        raise HTTPException(status_code=409, detail="A successful payment already exists")

    payment_id = "PAY-" + uuid.uuid4().hex[:10].upper()
    success = request.simulate_success
    payment = {
        "payment_id": payment_id,
        "booking_id": booking["booking_id"],
        "username": username,
        "amount": booking["total_price"],
        "currency": "INR",
        "payment_method": request.payment_method,
        "status": "SUCCESS" if success else "FAILED",
        "transaction_reference": "MOCK-TXN-" + uuid.uuid4().hex[:8].upper(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    payments.append(payment)
    if success:
        booking["status"] = "CONFIRMED"
    else:
        release_booking_seats(booking)
        booking["status"] = "PAYMENT_FAILED"
    save_json(PAYMENT_FILE, payments)
    save_json(BOOKING_FILE, bookings)
    return {
        "message": "Mock payment successful" if success else "Mock payment failed; seats released",
        "payment": payment,
        "booking_status": booking["status"]
    }


@router.get("/passenger/payments/{payment_id}", summary="View own payment")
def get_payment(payment_id: str, username: str = Depends(require_passenger)):
    payments = load_payments()
    for payment in payments:
        if payment.get("payment_id") == payment_id:
            if normalize(payment.get("username", "")) != normalize(username):
                raise HTTPException(status_code=403, detail="You cannot view another user's payment")
            return payment
    raise HTTPException(status_code=404, detail="Payment not found")


@router.get("/passenger/bookings/{booking_id}/payment", summary="View payment attempts for own booking")
def get_booking_payments(booking_id: str, username: str = Depends(require_passenger)):
    _, booking = find_booking(booking_id)
    check_booking_owner(booking, username)
    payments = [p for p in load_payments() if p.get("booking_id") == booking_id]
    return {"booking_id": booking_id, "payments": payments}


@router.post("/passenger/bookings/{booking_id}/release-seats", summary="Release seats for an unpaid booking")
def release_unpaid_booking(booking_id: str, username: str = Depends(require_passenger)):
    """Allow owner to abandon a pending payment and release held seats."""
    bookings, booking = find_booking(booking_id)
    check_booking_owner(booking, username)
    if booking["status"] != "PENDING_PAYMENT":
        raise HTTPException(status_code=409, detail="Only unpaid pending bookings can release seats")
    release_booking_seats(booking)
    booking["status"] = "CANCELLED"
    save_json(BOOKING_FILE, bookings)
    return {"message": "Seats released", "booking_id": booking_id, "status": booking["status"]}
