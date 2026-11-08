
"""
main.py  -  SkyBook Flight Booking API
========================================

WHAT THIS PROGRAM IS
    A small flight booking and cancellation API inspired by
    online flight booking platforms.

    The project allows users to:
      * Register and manage their profiles.
      * Search for available flights.
      * Check flight availability and fares.
      * Book flight tickets.
      * Make simulated (mock) payments.
      * View and cancel their bookings.

    The project uses:
      * Python dictionaries and lists to store information.
      * Pydantic models for input validation.
      * FastAPI to create API endpoints.
      * JSON files for permanent data storage.
      * Helper functions to implement business rules.

    DATA MODELS
      * City       - stores city and airport information.
      * User       - stores passenger information.
      * Flight     - stores flight details and availability.
      * Booking    - connects a user with a flight.
      * Payment    - stores simulated payment transactions.

    USER INFORMATION
      Each user has:
        id, name, email, age, gender

      The user ID is generated automatically.
      Email addresses must be unique.

HOW TO RUN IT
    1. Create and activate a virtual environment:
           python3 -m venv .venv
           source .venv/bin/activate
           pip install fastapi
           pip install uvicorn
           pip instll pydantic[email]

    2. Start the server:
           uvicorn main:app --reload

    3. Open the API documentation:
           http://127.0.0.1:8000/docs

    54 The first start creates the required JSON files
       inside the data folder if they do not exist.

    5. To start with fresh data, stop the server, delete
       the JSON files and start the server again.

HOW THE ROLES WORK
    The API uses a simple HEADER named X-Role to simulate
    user authorization.

    The supported roles are:

        public      - can access public flight information.
        passenger   - can manage their own profile and bookings.
        admin       - can manage flights and access admin reports.

    Protected requests may also use X-User-ID to identify
    the passenger whose data is being accessed.

    This is a simple demonstration of authorization.
    It is NOT a real login or authentication system.

    STATUS CODES:
        401 - Missing or invalid role information.
        403 - The role does not have permission.
        404 - Requested user, flight or booking not found.
        409 - A business rule prevents the operation.
        422 - Invalid input data.

THE RULES
    * A passenger cannot book a flight in the past.
    * A passenger cannot book more seats than are available.
    * A passenger can book at most 6 seats in one booking.
    * A passenger cannot create duplicate active bookings
      for the same flight.
    * A cancelled booking cannot be cancelled again.
    * A booking cannot be cancelled on or after its departure date.
    * A flight with confirmed bookings cannot be deleted.
    * A user cannot register with an email already in use.
    * A passenger cannot access another passenger's private data.
    * A booking cannot receive a second successful payment.

FARE AND PAYMENT SYSTEM
    Flight fares are calculated using simulated pricing rules:
      * Weekend surcharge.
      * Festive date surcharge.
      * Last-minute booking surcharge.
      * Low seat availability surcharge.

    Cancellation fees depend on the number of days remaining
    before departure.

    Payments are simulated using mock transaction records.
    No real money is transferred and no payment gateway
    or banking service is connected.

JSON DATA STORAGE
    The project stores its data in JSON files:

        cities.json
        users.json
        flights.json
        bookings.json
        payments.json

    The JSON files preserve information when the server
    is stopped and restarted.

TESTING HELP
    All endpoints can be tested through the interactive
    Swagger documentation at /docs.

    Test cases cover:
      * Valid and invalid user registration.
      * User profile updates and access restrictions.
      * Flight search and availability.
      * Fare calculations.
      * Booking creation and cancellation.
      * Successful and failed mock payments.
      * JSON data persistence.
      * Invalid requests and business rule violations.

    This project is intended for learning and demonstration.
    It does not connect to real airlines or payment services.
"""

import json
import os
from datetime import date, timedelta, datetime
from typing import Literal, Optional
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, EmailStr

app = FastAPI(
    title="Flight Booking API",
    description="A simulated flight booking, mock payment and cancellation system",
    version="1.0"
)

# =====================================================================
# SECTION 1 - SETTINGS
# All constants, application settings and JSON file paths are defined
# here. Rules that may change should be stored as named constants.
# =====================================================================



# =====================================================================
# SECTION 2 - STORAGE
# Functions for reading and writing data from JSON files.
# load_data() loads information into Python lists.
# save_data() saves updated information back into JSON files.
# next_id() generates unique IDs for new records.
# =====================================================================

DATA_FOLDER = os.environ.get("FLIGHT_DATA", os.path.dirname(os.path.abspath(__file__)))
FLIGHTS_FILE = os.path.join(DATA_FOLDER, "flights.json")
USERS_FILE = os.path.join(DATA_FOLDER, "users.json")
CITIES_FILE = os.path.join(DATA_FOLDER, "cities.json")
BOOKINGS_FILE = os.path.join(DATA_FOLDER, "bookings.json")
PAYMENTS_FILE = os.path.join(DATA_FOLDER, "payments.json")

STARTER_FLIGHTS = []
STARTER_USERS = []
STARTER_CITIES = []
STARTER_BOOKINGS = []
STARTER_PAYMENTS = []

def save_data(path, data):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii = False)

def load_data(path, starter):
    """Read a list from a JSON file. If the file does not exist yet, create it
    from `starter` (a copy, so that the starter list itself never changes)."""
    if not os.path.exists(path):
        starting_list = []
        for item in starter:
            starting_list.append(dict(item))
        save_data(path, starting_list)
        return starting_list
    # EXCEPTION HANDLING (a later class): if the file is damaged, json.load
    # crashes here. A try/except around this block is where you will handle it.
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)
    
def next_id(items):
    if not items:
        return 1

    return max(item["id"] for item in items) + 1

users = load_data(USERS_FILE, STARTER_USERS)
cities = load_data(CITIES_FILE, STARTER_CITIES)
flights = load_data(FLIGHTS_FILE, STARTER_FLIGHTS)
bookings = load_data(BOOKINGS_FILE, STARTER_BOOKINGS)
payments = load_data(PAYMENTS_FILE, STARTER_PAYMENTS)

# =====================================================================
# SECTION 3 - MODELS
# Pydantic classes define the structure and validation rules for
# incoming requests and outgoing API responses.
# Models include City, User, Flight, Booking and Payment.
# =====================================================================

# PART A: USER MODEL
class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    age: int = Field(ge=1, le=130)
    gender: Literal[
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    ]

class UserUpdate(BaseModel):
    name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=60
    )
    email: Optional[EmailStr] = None
    age: Optional[int] = Field(
        default=None,
        ge=1,
        le=120
    )
    gender: Optional[Literal[
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    ]] = None
    
class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    age: int
    gender: str



# PART B: PAYMENT MODEL
class PaymentCreate(BaseModel):
    booking_id: int
    payment_method: Literal["UPI", "CARD", "NET_BANKING"]
    mock_result: Literal["success", "failed"] = "success"

class PaymentResponse(BaseModel):
    id: int
    booking_id: int
    user_id: int
    amount: int
    payment_method: str
    status: str
    transaction_reference: str
    created_at: str

# =====================================================================
# SECTION 4 - HELPERS
# Reusable functions for finding records, checking user roles,
# verifying ownership, calculating fares, checking availability
# and applying booking, cancellation and payment rules.
# =====================================================================

def find_user(user_id):
    for user in users:
        if user["id"] == user_id:
            return user

    return None

def find_booking(booking_id):
    for booking in bookings:
        if booking["id"] == booking_id:
            return booking

    return None

def check_user_access(user_id, x_role, x_user_id):
    if x_role is None or x_user_id is None:
        raise HTTPException(status_code=401, detail="Missing role or user ID")

    if x_role == "admin":
        return

    if x_role != "passenger":
        raise HTTPException(status_code=403, detail="Passenger or admin access required")

    try:
        requester_id = int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user ID header")

    if requester_id != user_id:
        raise HTTPException(status_code=403, detail="You cannot access another user's information")

def email_exists(email, exclude_user_id=None):
    for user in users:
        if (
            user["email"].lower() == email.lower()
            and user["id"] != exclude_user_id
        ):
            return True

    return False

def successful_payment_exists(booking_id):
    for payment in payments:
        if (
            payment["booking_id"] == booking_id
            and payment["status"] == "success"
        ):
            return True

    return False

# =====================================================================
# SECTION 5 - API ENDPOINTS
# All FastAPI routes are defined here.
# Each endpoint receives requests, validates input, applies
# business rules, updates data and returns an appropriate response.
# =====================================================================


@app.get("/health", tags=["system"], summary="Is the server alive?")
def health():
    return {"status": "ok"}

# ---------------------------------------------------------------------
# USER API
# ---------------------------------------------------------------------

# Registers a new passenger and stores their information in users.json.
@app.post("/users", response_model=UserResponse, status_code=201)
def register_user(user_data: UserCreate):
    if email_exists(user_data.email):
        raise HTTPException(status_code=409, detail="Email already registered")

    new_user = {
        "id": next_id(users),
        "name": user_data.name,
        "email": user_data.email,
        "age": user_data.age,
        "gender": user_data.gender
    }

    users.append(new_user)
    save_data(USERS_FILE, users)

    return new_user

# Retrieves the profile of a passenger after checking ownership.
@app.get("/users/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-ID")
):

    check_user_access(user_id, x_role, x_user_id)
    user = find_user(user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    return user

# Updates selected passenger details without replacing the
# entire user record.
@app.patch(
    "/users/{user_id}",
    response_model=UserResponse
)
def update_user(
    user_id: int,
    update_data: UserUpdate,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-ID")
):

    check_user_access(user_id, x_role, x_user_id)

    user = find_user(user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    changes = update_data.model_dump(exclude_unset=True)

    if "email" in changes and email_exists(
        changes["email"],
        exclude_user_id=user_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    user.update(changes)

    save_data(USERS_FILE, users)

    return user


# ---------------------------------------------------------------------
# MOCK PAYMENT API
# ---------------------------------------------------------------------

# Simulates a payment for an existing booking and saves the
# transaction details in payments.json.
@app.post(
    "/payments/mock",
    response_model=PaymentResponse,
    status_code=201
)
def make_mock_payment(
    payment_data: PaymentCreate,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-ID")
):

    booking = find_booking(payment_data.booking_id)

    if booking is None:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    check_user_access(
        booking["user_id"],
        x_role,
        x_user_id
    )

    if booking["status"] == "cancelled":
        raise HTTPException(
            status_code=409,
            detail="Cannot pay for a cancelled booking"
        )

    if successful_payment_exists(booking["id"]):
        raise HTTPException(
            status_code=409,
            detail="Booking already has a successful payment"
        )

    payment_id = next_id(payments)

    payment = {
        "id": payment_id,
        "booking_id": booking["id"],
        "user_id": booking["user_id"],
        "amount": booking["total_fare"],
        "payment_method": payment_data.payment_method,
        "status": payment_data.mock_result,
        "transaction_reference": f"MOCK-TXN-{payment_id:05d}",
        "created_at": datetime.now().isoformat(timespec="seconds")
    }

    payments.append(payment)

    save_data(PAYMENTS_FILE, payments)

    return payment

# Retrieves the details of a particular payment.
@app.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse
)
def get_payment(
    payment_id: int,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-ID")
):

    payment = None

    for item in payments:
        if item["id"] == payment_id:
            payment = item
            break

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found"
        )

    check_user_access(
        payment["user_id"],
        x_role,
        x_user_id
    )

    return payment

# Retrieves all payment attempts associated with a booking.
@app.get("/bookings/{booking_id}/payment")
def get_booking_payments(
    booking_id: int,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-ID")
):

    booking = find_booking(booking_id)

    if booking is None:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    check_user_access(
        booking["user_id"],
        x_role,
        x_user_id
    )

    return [
        payment for payment in payments
        if payment["booking_id"] == booking_id
    ]