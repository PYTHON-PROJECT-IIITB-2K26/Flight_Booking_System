"""
main.py  -  Flight Booking API  (a COMPLETE small project)
================================================================
WHAT THIS PROGRAM IS
    A worked example of what a finished group project looks like. It has:
      * three kinds of data (MODELS):  books, members, loans
      * two ROLES:                      librarian and member
      * business RULES:                 borrow limit, loan period, fines
      * data that SURVIVES a restart:   three JSON files, no database
    Everything in it uses ideas from our classes: dictionaries, lists, loops,
    functions, API endpoints, Pydantic models, status codes and file handling.

HOW TO RUN IT
    1. Install once:      pip install "fastapi==0.115.6" "uvicorn==0.34.0"
    2. Start the server:  uvicorn main:app --reload
    3. Open:              http://127.0.0.1:8000/docs
    4. The first start creates books.json, members.json and loans.json next to
       this file. To start again from scratch: stop the server, delete the
       three files, start the server.

HOW THE ROLES WORK (a simple stand-in for a real login)
    Every request may carry a HEADER named X-Role. Its value is either
        librarian   (runs the library: books, members, reports)
        member      (borrows and returns books)
    In /docs, every endpoint that needs a role shows an "x-role" box. Type the
    role there. Real systems use passwords and tokens; here the header keeps the
    idea simple.
        no header, or an unknown role  ->  401 (we do not know who you are)
        a known role that is not allowed -> 403 (we know you, but you may not)

THE RULES OF THIS LIBRARY
    * A passenger cannot book a flight whose departure date is in the past.
    * A passenger cannot book more seats than the flight has available.
    * A passenger cannot book more than 6 seats in one booking.
    * A passenger cannot hold two active bookings for the same flight.
    * A booking cannot be cancelled on or after its departure date.
    * A flight with confirmed bookings cannot be deleted.
    * A passenger can only view or cancel their own bookings.

TESTING HELP
    Some endpoints accept an optional ?today=YYYY-MM-DD. It makes the server
    PRETEND that today is that date, so that you can test late returns and
    overdue loans without waiting 15 days.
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
# Rules that may change live in ONE place, as named constants.
# =====================================================================

# =====================================================================
# SECTION 2 - STORAGE
# =====================================================================

DATA_FOLDER = os.environ.get("FLIGHT_DATA", os.path.dirname(os.path.abspath(__file__)))
FLIGHTS_FILE = os.path.join(DATA_FOLDER, "flights.json")
USERS_FILE = os.path.join(DATA_FOLDER, "users.json")
CITIES_FILE = os.path.join(DATA_FOLDER, "cities.json")
BOOKINGS_FILE = os.path.join(DATA_FOLDER, "bookings.json")
PAYMENTS_FILE = os.path.join(DATA_FOLDER, "payments.json")

STARTER_FLIGHTS = []
STARTER_USERS = [
    {"id": 1, "name": "Sarthak Modi", "age": 18, "gender": "male", "email": "sarthakmodi333@gmail.com"}
]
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
# SECTION 3 - MODELS (Pydantic)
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
# SECTION 4 - HELPER FUNCTIONS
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
# SECTION 5 - ENDPOINTS
# =====================================================================

@app.get("/health", tags=["system"], summary="Is the server alive?")
def health():
    return {"status": "ok"}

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