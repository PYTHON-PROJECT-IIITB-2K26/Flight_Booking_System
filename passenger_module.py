"""
===============================================================================
FLIGHT BOOKING SYSTEM - PASSENGER DETAILS, SEAT ALLOCATION & MOCK PAYMENT
===============================================================================

PURPOSE
-------
This module implements ONLY the passenger's checkout work assigned to this
team member. It is designed to integrate with the team's existing files:

    flight_database.json       flight records and base_price
    seat_availability.json     date -> flight_id -> Economy/Business counts
    userdata.json              registered usernames created by the security module
    user_data.json             passenger names, ages and genders (created here)
    payments.json              mock payment attempts (created here)
    bookings.json              confirmed bookings (created here)

EXISTING TEAM MODULES USED
--------------------------
    booking_models.py          passengercategory and seattype enums
    dynamicprice.py             calculate_flight_price(...)
    password_answer_hashing_integration.py  existing login/signup router

WORKFLOW
--------
1. User logs in through the team's existing login API and receives a session.
2. Passenger opens a checkout using the selected flight and passenger details.
   The number of passengers is derived from len(passengers); it is NOT asked
   as a separate input field. It must equal the count selected during search.
3. Passenger chooses numeric seat numbers (1, 2, 3, ...).
4. Passenger makes a mock payment.
5. On successful payment, seats are marked booked, available count is reduced,
   and ONLY THEN a permanent booking_id is generated and saved.
6. On failed payment, no seat count is changed and no booking_id is generated.

AUTHENTICATION NOTE
-------------------
The existing course login returns only a message and does not issue a session.
A small login integration patch is provided in the instructions accompanying
this file. After login, clients authorize once in Swagger with the returned Bearer token.
They do NOT send X-Role or username on every endpoint. They authorize once
with the returned Bearer token in Swagger. Passenger and admin routes are separated. This is a classroom simulation, not production auth.

IMPORTANT
---------
The supplied seat JSON has available counts and booked_seats lists, but no
physical seat layout/total capacity. Therefore this module accepts positive
integer seat numbers and prevents reuse of numbers already in the booked list.
It does not invent a maximum seat number. The existing availability count is
updated only after successful payment. Cancellation is owned by another member.
===============================================================================
"""

# =============================================================================
# SECTION 1 - SETTINGS
# =============================================================================

from pathlib import Path
from datetime import date, datetime, timezone, timedelta
from typing import List, Optional, Literal, Dict, Any
from uuid import uuid4
import json
import os
import tempfile

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator

from booking_models import passengercategory, seattype
from dynamicprice import calculate_flight_price

BASE_FOLDER = Path(__file__).resolve().parent
FLIGHT_DATABASE_PATH = BASE_FOLDER / "flight_database.json"
SEAT_AVAILABILITY_PATH = BASE_FOLDER / "seat_availability.json"
USER_DATABASE_PATH = BASE_FOLDER / "userdata.json"
USER_DATA_PATH = BASE_FOLDER / "user_data.json"
PAYMENT_DATABASE_PATH = BASE_FOLDER / "payments.json"
BOOKING_DATABASE_PATH = BASE_FOLDER / "bookings.json"

MAX_PASSENGERS = 9
SESSION_VALID_HOURS = 12

# These are deliberately separate routers: clients choose passenger/admin at
# login, then use the corresponding route group. No X-Role/X-Username per call.
passenger_router = APIRouter(prefix="/passenger", tags=["Passenger Checkout"])
admin_router = APIRouter(prefix="/admin/passenger-bookings", tags=["Admin Booking Records"])

# In-memory classroom sessions. They expire on server restart; users log in again.
SESSIONS: Dict[str, Dict[str, Any]] = {}
bearer_scheme = HTTPBearer(auto_error=False)


# =============================================================================
# SECTION 2 - STORAGE
# =============================================================================

class JSONStorage:
    """Common class for reading and safely writing JSON project databases."""

    def __init__(self, file_path: Path, default_data):
        self.file_path = file_path
        self.default_data = default_data

    def load(self):
        if not self.file_path.exists():
            self.save(self.default_data)
            return self.default_data
        try:
            with self.file_path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except json.JSONDecodeError as error:
            raise HTTPException(
                status_code=500,
                detail=f"{self.file_path.name} contains invalid JSON. Restore a valid backup."
            ) from error
        except OSError as error:
            raise HTTPException(status_code=500, detail=f"Could not read {self.file_path.name}.") from error

    def save(self, data):
        """Write to a temporary file first, then replace the original file."""
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.file_path.parent,
                delete=False, suffix=".tmp"
            ) as temp_file:
                json.dump(data, temp_file, indent=4, ensure_ascii=False)
                temp_file.write("\n")
                temp_path = temp_file.name
            os.replace(temp_path, self.file_path)
        except OSError as error:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            raise HTTPException(status_code=500, detail=f"Could not save {self.file_path.name}.") from error


flight_storage = JSONStorage(FLIGHT_DATABASE_PATH, {})
seat_storage = JSONStorage(SEAT_AVAILABILITY_PATH, {})
account_storage = JSONStorage(USER_DATABASE_PATH, [])
passenger_storage = JSONStorage(USER_DATA_PATH, [])
payment_storage = JSONStorage(PAYMENT_DATABASE_PATH, [])
booking_storage = JSONStorage(BOOKING_DATABASE_PATH, [])


def load_flight_database():
    return flight_storage.load()


def load_seat_availability():
    return seat_storage.load()


def load_user_data():
    return passenger_storage.load()


def save_user_data(data):
    passenger_storage.save(data)


def load_payments():
    return payment_storage.load()


def save_payments(data):
    payment_storage.save(data)


def load_bookings():
    return booking_storage.load()


def save_bookings(data):
    booking_storage.save(data)


# =============================================================================
# SECTION 3 - PYDANTIC MODELS
# =============================================================================

class PassengerDetails(BaseModel):
    """Information for one person travelling under the same account booking."""
    name: str = Field(..., min_length=1, max_length=100)
    age: int = Field(..., ge=0, le=120)
    gender: Literal["Male", "Female", "Other", "Prefer not to say"]

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Passenger name cannot be empty.")
        return " ".join(value.strip().split())

    @field_validator("gender", mode="before")
    @classmethod
    def clean_gender(cls, value):
        if not isinstance(value, str):
            raise ValueError("Gender must be text.")
        allowed = {
            "male": "Male", "female": "Female", "other": "Other",
            "prefer not to say": "Prefer not to say"
        }
        key = value.strip().casefold()
        if key not in allowed:
            raise ValueError("Gender must be Male, Female, Other or Prefer not to say.")
        return allowed[key]


class CheckoutCreate(BaseModel):
    """Selected flight information plus passenger details; no separate count."""
    flight_id: str = Field(..., min_length=1)
    departure_date: date
    seat_type: Literal["Economy", "Business"]
    passenger_category: Literal["Normal", "Student"] = "Normal"
    passengers: List[PassengerDetails] = Field(..., min_length=1, max_length=MAX_PASSENGERS)

    @field_validator("flight_id", mode="before")
    @classmethod
    def clean_flight_id(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("flight_id is required.")
        return value.strip().upper()

    @field_validator("seat_type", "passenger_category", mode="before")
    @classmethod
    def normalize_options(cls, value):
        if not isinstance(value, str):
            raise ValueError("Option must be text.")
        values = {
            "economy": "Economy", "business": "Business",
            "normal": "Normal", "student": "Student"
        }
        key = value.strip().casefold()
        if key not in values:
            raise ValueError("Invalid seat type or passenger category.")
        return values[key]


class SeatSelection(BaseModel):
    """The passenger chooses one unique positive integer seat per traveller."""
    seat_numbers: List[int] = Field(..., min_length=1, max_length=MAX_PASSENGERS)

    @field_validator("seat_numbers")
    @classmethod
    def validate_seats(cls, values):
        if any(number < 1 for number in values):
            raise ValueError("Seat numbers must be positive integers starting from 1.")
        if len(values) != len(set(values)):
            raise ValueError("The same seat cannot be selected more than once.")
        return values


class MockPaymentRequest(BaseModel):
    checkout_id: str = Field(..., min_length=1)
    payment_method: Literal["UPI", "Card", "Net Banking", "Wallet"] = "UPI"
    simulate_success: bool = True

    @field_validator("payment_method", mode="before")
    @classmethod
    def normalize_method(cls, value):
        if not isinstance(value, str):
            raise ValueError("Payment method must be text.")
        allowed = {
            "upi": "UPI", "card": "Card", "net banking": "Net Banking",
            "net_banking": "Net Banking", "wallet": "Wallet"
        }
        key = value.strip().casefold()
        if key not in allowed:
            raise ValueError("Choose UPI, Card, Net Banking or Wallet.")
        return allowed[key]


# =============================================================================
# SECTION 4 - HELPER FUNCTIONS
# =============================================================================

def normalized(value: str) -> str:
    return str(value).strip().casefold()


def find_flight(flight_id: str):
    flights = load_flight_database()
    for flight in flights.values():
        if normalized(flight.get("flight_id", "")) == normalized(flight_id):
            return flight
    raise HTTPException(status_code=404, detail="Flight ID not found.")


def find_seat_record(flight_id: str, travel_date: date):
    """Locate the exact date/flight entry in the teammate's seat JSON schema."""
    seats = load_seat_availability()
    date_key = travel_date.isoformat()
    if date_key not in seats:
        raise HTTPException(status_code=404, detail="Seat data for this travel date was not found.")
    flight_key = next(
        (key for key in seats[date_key] if normalized(key) == normalized(flight_id)), None
    )
    if flight_key is None:
        raise HTTPException(status_code=404, detail="Seat data for this flight was not found.")
    return seats, date_key, flight_key, seats[date_key][flight_key]


def get_seat_fields(seat_type: str):
    if normalized(seat_type) == "economy":
        return "available_seats_economy", "booked_seats_economy"
    return "available_seats_business", "booked_seats_business"


def calculate_total_fare(flight: dict, travel_date: date, category: str,
                          seat_type: str, passenger_count: int) -> int:
    """Use the SAME dynamic pricing function used by the search module."""
    is_student = normalized(category) == "student"
    is_business = normalized(seat_type) == "business"
    one_ticket = calculate_flight_price(
        flight_date_str=travel_date.isoformat(),
        booking_date_str=date.today().isoformat(),
        base_price=flight.get("base_price", 0),
        is_student=is_student,
        is_business=is_business
    )
    return int(one_ticket) * passenger_count


def get_session(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)
):
    """Resolve the account/role selected at login; authorize once in Swagger."""
    token = credentials.credentials if credentials else None
    if not token or token not in SESSIONS:
        raise HTTPException(status_code=401, detail="Please log in again; session is missing or expired.")
    session = SESSIONS[token]
    if datetime.now(timezone.utc) >= session["expires_at"]:
        del SESSIONS[token]
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    return session


def require_passenger(session=Depends(get_session)):
    if session["role"] != "passenger":
        raise HTTPException(status_code=403, detail="This endpoint is for passengers only.")
    return session


def require_admin(session=Depends(get_session)):
    if session["role"] != "admin":
        raise HTTPException(status_code=403, detail="This endpoint is for admins only.")
    return session


def find_checkout(checkout_id: str, session: dict):
    records = load_user_data()
    for record in records:
        if record.get("checkout_id") == checkout_id:
            if normalized(record.get("username")) != normalized(session["username"]):
                raise HTTPException(status_code=403, detail="This checkout belongs to another user.")
            return records, record
    raise HTTPException(status_code=404, detail="Checkout not found.")


def commit_seats(checkout: dict):
    """Mark selected seats booked and decrement the relevant availability."""
    seats, date_key, flight_key, record = find_seat_record(
        checkout["flight_id"], date.fromisoformat(checkout["departure_date"])
    )
    available_key, booked_key = get_seat_fields(checkout["seat_type"])
    record.setdefault(booked_key, [])
    selected = checkout["seat_numbers"]

    # Only prevent a numeric seat already recorded as booked. The flight team
    # owns the availability count; this module does not repeat its search check.
    already_booked = set(record[booked_key]).intersection(selected)
    if already_booked:
        raise HTTPException(
            status_code=409,
            detail=f"These seats have just been booked by another user: {sorted(already_booked)}"
        )
    if record.get(available_key, 0) < len(selected):
        raise HTTPException(status_code=409, detail="The available seat count has changed. Search again.")

    record[booked_key] = sorted(set(record[booked_key]).union(selected))
    record[available_key] -= len(selected)
    seats[date_key][flight_key] = record
    seat_storage.save(seats)


def create_booking_id() -> str:
    """Permanent booking ID is generated only after successful payment."""
    return "SKY" + datetime.now().strftime("%y%m%d") + uuid4().hex[:6].upper()


# =============================================================================
# SECTION 5 - API ENDPOINTS
# =============================================================================

@passenger_router.post("/checkout", status_code=status.HTTP_201_CREATED,
                       summary="Save passenger details and create a checkout")
def create_checkout(request: CheckoutCreate, session=Depends(require_passenger)):
    """Save all traveller details under one username and calculate final fare.

    The passenger count is len(request.passengers); no passenger_count input
    is requested separately. The UI should collect exactly the number already
    selected in the teammate's flight-search step.
    """
    if request.departure_date < date.today():
        raise HTTPException(status_code=400, detail="Past-date bookings are not allowed.")

    flight = find_flight(request.flight_id)

    # Prevent a second active confirmed booking by the same account for the
    # same flight and departure date. Cancellation is handled by the other
    # teammate, who can change the status and release the seats.
    for existing in load_bookings():
        if (
            normalized(existing.get("username", "")) == normalized(session["username"])
            and normalized(existing.get("flight_id", "")) == normalized(request.flight_id)
            and existing.get("departure_date") == request.departure_date.isoformat()
            and existing.get("status") == "CONFIRMED"
        ):
            raise HTTPException(
                status_code=409,
                detail="You already have an active confirmed booking for this flight."
            )

    # Confirm that the teammate's seat inventory contains this flight/date.
    # Do not redo the search/availability filtering here.
    find_seat_record(request.flight_id, request.departure_date)

    passenger_count = len(request.passengers)
    total_fare = calculate_total_fare(
        flight, request.departure_date, request.passenger_category,
        request.seat_type, passenger_count
    )

    checkout_id = "CHK-" + uuid4().hex[:10].upper()
    passenger_list = [person.model_dump() for person in request.passengers]
    checkout = {
        "checkout_id": checkout_id,
        "username": session["username"],
        "flight_id": request.flight_id,
        "departure_date": request.departure_date.isoformat(),
        "seat_type": request.seat_type,
        "passenger_category": request.passenger_category,
        "passenger_count": passenger_count,
        "passengers": passenger_list,
        "seat_numbers": [],
        "total_fare": total_fare,
        "currency": "INR",
        "status": "AWAITING_SEAT_SELECTION",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    user_data = load_user_data()
    user_data.append(checkout)
    save_user_data(user_data)

    return {
        "message": "Passenger details saved. Continue to seat selection.",
        "checkout_id": checkout_id,
        "passenger_count": passenger_count,
        "total_fare": total_fare,
        "currency": "INR",
        "status": checkout["status"]
    }


@passenger_router.post("/checkout/{checkout_id}/seats",
                       summary="Save numeric seat choices for every passenger")
def select_seats(checkout_id: str, request: SeatSelection,
                 session=Depends(require_passenger)):
    records, checkout = find_checkout(checkout_id, session)
    if checkout["status"] != "AWAITING_SEAT_SELECTION":
        raise HTTPException(status_code=409, detail="This checkout is not awaiting seat selection.")
    if len(request.seat_numbers) != checkout["passenger_count"]:
        raise HTTPException(status_code=422, detail="Select exactly one seat per passenger.")

    # Check the exact numeric seats the passenger selected against the booked
    # list supplied by the flight team. This does NOT repeat the flight-search
    # availability calculation; it only prevents selecting an occupied number.
    _, _, _, seat_record = find_seat_record(
        checkout["flight_id"], date.fromisoformat(checkout["departure_date"])
    )
    _, booked_key = get_seat_fields(checkout["seat_type"])
    already_booked = set(seat_record.get(booked_key, [])).intersection(request.seat_numbers)
    if already_booked:
        raise HTTPException(
            status_code=409,
            detail=f"These seat numbers are already booked: {sorted(already_booked)}"
        )

    # Save seat choices to checkout only. The shared seat count is decremented
    # after payment succeeds, when the permanent booking ID is generated.
    checkout["seat_numbers"] = sorted(request.seat_numbers)
    checkout["status"] = "AWAITING_PAYMENT"
    save_user_data(records)
    return {
        "message": "Seat choices saved. Complete mock payment to confirm booking.",
        "checkout_id": checkout_id,
        "seat_numbers": checkout["seat_numbers"],
        "total_fare": checkout["total_fare"],
        "currency": "INR",
        "status": checkout["status"]
    }


@passenger_router.get("/checkout/{checkout_id}", summary="View your checkout details")
def view_checkout(checkout_id: str, session=Depends(require_passenger)):
    _, checkout = find_checkout(checkout_id, session)
    return checkout


@passenger_router.post("/payments/mock", status_code=status.HTTP_201_CREATED,
                       summary="Simulate payment and generate booking ID on success")
def make_mock_payment(request: MockPaymentRequest, session=Depends(require_passenger)):
    records, checkout = find_checkout(request.checkout_id, session)
    if checkout["status"] != "AWAITING_PAYMENT":
        raise HTTPException(status_code=409, detail="Checkout is not ready for payment.")

    payment_success = request.simulate_success
    payment_id = "PAY-" + uuid4().hex[:10].upper()
    payment = {
        "payment_id": payment_id,
        "checkout_id": checkout["checkout_id"],
        "booking_id": None,
        "username": checkout["username"],
        "amount": checkout["total_fare"],
        "currency": "INR",
        "payment_method": request.payment_method,
        "status": "SUCCESS" if payment_success else "FAILED",
        "transaction_reference": "MOCK-TXN-" + uuid4().hex[:8].upper(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    if not payment_success:
        checkout["status"] = "PAYMENT_FAILED"
        checkout["last_payment_id"] = payment_id
        save_user_data(records)
        payments = load_payments()
        payments.append(payment)
        save_payments(payments)
        return {
            "message": "Mock payment failed. No booking ID was generated and seats were not changed.",
            "payment": payment,
            "booking_id": None,
            "checkout_status": checkout["status"]
        }

    # Commit seat availability only after payment succeeds.
    commit_seats(checkout)

    # Generate permanent booking ID AFTER successful payment, as requested.
    booking_id = create_booking_id()
    booking = {
        "booking_id": booking_id,
        "checkout_id": checkout["checkout_id"],
        "username": checkout["username"],
        "flight_id": checkout["flight_id"],
        "departure_date": checkout["departure_date"],
        "seat_type": checkout["seat_type"],
        "passenger_category": checkout["passenger_category"],
        "passenger_count": checkout["passenger_count"],
        "passengers": checkout["passengers"],
        "seat_numbers": checkout["seat_numbers"],
        "total_fare": checkout["total_fare"],
        "payment_id": payment_id,
        "status": "CONFIRMED",
        "booked_at": datetime.now(timezone.utc).isoformat()
    }
    payment["booking_id"] = booking_id
    checkout["booking_id"] = booking_id
    checkout["status"] = "CONFIRMED"

    bookings = load_bookings()
    bookings.append(booking)
    payments = load_payments()
    payments.append(payment)

    # Persist records after the seat update. JSON files cannot provide a true
    # multi-file transaction; if interrupted, reconcile by checkout_id.
    save_bookings(bookings)
    save_payments(payments)
    save_user_data(records)

    return {
        "message": "Payment successful. Your flight booking is confirmed.",
        "booking_id": booking_id,
        "payment": payment,
        "booking": booking
    }


@passenger_router.get("/bookings", summary="View all your confirmed bookings")
def passenger_bookings(session=Depends(require_passenger)):
    username = normalized(session["username"])
    return [b for b in load_bookings() if normalized(b.get("username", "")) == username]


@passenger_router.get("/bookings/{booking_id}", summary="View one of your bookings")
def passenger_booking(booking_id: str, session=Depends(require_passenger)):
    for booking in load_bookings():
        if booking.get("booking_id") == booking_id:
            if normalized(booking.get("username", "")) != normalized(session["username"]):
                raise HTTPException(status_code=403, detail="You cannot view another user's booking.")
            return booking
    raise HTTPException(status_code=404, detail="Booking not found.")


@admin_router.get("/all", summary="Admin: view all confirmed bookings")
def admin_all_bookings(session=Depends(require_admin)):
    return load_bookings()


@admin_router.get("/payments", summary="Admin: view all mock payment records")
def admin_all_payments(session=Depends(require_admin)):
    return load_payments()


@admin_router.get("/{booking_id}", summary="Admin: view a booking by ID")
def admin_booking_by_id(booking_id: str, session=Depends(require_admin)):
    for booking in load_bookings():
        if booking.get("booking_id") == booking_id:
            return booking
    raise HTTPException(status_code=404, detail="Booking not found.")


# =============================================================================
# LOGIN INTEGRATION HELPER
# Call this from the existing login() endpoint AFTER password verification.
# =============================================================================

def create_login_session(username: str, role: str) -> dict:
    """Create a short-lived token after the existing login verifies password."""
    role_clean = normalized(role)
    if role_clean not in {"passenger", "admin"}:
        raise HTTPException(status_code=422, detail="Role must be passenger or admin.")

    # Verify the username exists in the team's existing userdata.json.
    accounts = account_storage.load()
    account = next((u for u in accounts if normalized(u.get("username", "")) == normalized(username)), None)
    if account is None:
        raise HTTPException(status_code=404, detail="Registered username not found.")

    token = uuid4().hex
    SESSIONS[token] = {
        "username": account["username"],
        "role": role_clean,
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=SESSION_VALID_HOURS)
    }
    return {
        "message": "Login successful.",
        "username": account["username"],
        "role": role_clean,
        "session_token": token,
        "expires_in_hours": SESSION_VALID_HOURS
    }
