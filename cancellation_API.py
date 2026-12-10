from pathlib import Path
from datetime import date, datetime, timezone
from typing import List, Optional, Union, Dict, Any, Tuple
import json
import os
import tempfile
import uuid

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel, Field, field_validator


# =====================================================================
# SECTION 1 - FILE PATHS AND CONFIGURATION
# =====================================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR

FLIGHT_FILE = DATA_DIR / "flight_database.json"

# Resolve seat availability file: prefer seat_availability.json if present,
# otherwise fallback to seat_availability_updated.json if present.
if (DATA_DIR / "seat_availability.json").exists():
    SEAT_FILE = DATA_DIR / "seat_availability.json"
elif (DATA_DIR / "seat_availability_updated.json").exists():
    SEAT_FILE = DATA_DIR / "seat_availability_updated.json"
else:
    SEAT_FILE = DATA_DIR / "seat_availability.json"

USER_DATA_FILE = DATA_DIR / "user_data.json"
BOOKING_FILE = DATA_DIR / "bookings.json"
PAYMENT_FILE = DATA_DIR / "payments.json"
USER_ACCOUNT_FILE = DATA_DIR / "userdata.json"

# Synchronize with passenger_module if available in the same environment
try:
    import passenger_module
    if hasattr(passenger_module, "SEAT_FILE") and not passenger_module.SEAT_FILE.exists() and SEAT_FILE.exists():
        passenger_module.SEAT_FILE = SEAT_FILE
except Exception:
    passenger_module = None

# =====================================================================
# SECTION 2 - JSON STORAGE HELPERS
# =====================================================================

def normalize(value: str) -> str:
    return value.strip().casefold()


def save_json(path: Path, data: Any) -> None:
    """Safely write JSON through a temporary file to prevent partial writes."""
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


def load_json(path: Path, default: Any) -> Any:
    """Load a JSON file. Return default if it does not exist."""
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


def load_bookings() -> list:
    return load_json(BOOKING_FILE, [])


def load_seats() -> dict:
    data = load_json(SEAT_FILE, {})
    if not isinstance(data, dict):
        raise HTTPException(status_code=500, detail=f"{SEAT_FILE.name} must contain an object")
    return data


def load_payments() -> list:
    return load_json(PAYMENT_FILE, [])


def ensure_seat_fields(seat_record: dict) -> dict:
    seat_record.setdefault("booked_seats_economy", [])
    seat_record.setdefault("booked_seats_business", [])
    seat_record.setdefault("total_seats_economy", seat_record.get("available_seats_economy", 0)
                           + len(seat_record["booked_seats_economy"]))
    seat_record.setdefault("total_seats_business", seat_record.get("available_seats_business", 0)
                           + len(seat_record["booked_seats_business"]))
    return seat_record


# =====================================================================
# SECTION 3 - AUTHENTICATION & RECORD LOOKUP
# =====================================================================


def find_booking(booking_id: str) -> Tuple[list, dict]:
    bookings = load_bookings()

    for booking in bookings:
        if booking.get("booking_id") == booking_id:
            return bookings, booking

    raise HTTPException(
        status_code=404,
        detail="Booking not found"
    )


def seat_field_names(seat_type: str) -> Tuple[str, str, str]:
    suffix = "economy" if normalize(seat_type) == "economy" else "business"

    return (
        f"available_seats_{suffix}",
        f"total_seats_{suffix}",
        f"booked_seats_{suffix}"
    )


def find_seat_record(
    departure_date: date,
    flight_id: str
) -> Tuple[dict, str, str, dict]:

    seats_db = load_seats()
    date_key = departure_date.isoformat()

    if date_key not in seats_db:
        raise HTTPException(
            status_code=404,
            detail="No seat data for this departure date"
        )

    flight_key = next(
        (
            key for key in seats_db[date_key]
            if normalize(key) == normalize(flight_id)
        ),
        None
    )

    if flight_key is None:
        raise HTTPException(
            status_code=404,
            detail="Flight seat record not found for this date"
        )

    record = ensure_seat_fields(seats_db[date_key][flight_key])

    return seats_db, date_key, flight_key, record


# =====================================================================
# SECTION 4 - REFUND CALCULATION LOGIC
# =====================================================================

def calculate_refund(ticket_price: float, days_before_flight: int) -> Dict[str, Any]:
    """
    Calculate refund percentage and refund amount based on days before flight:
      0 - 4 days before flight:  20% refund
      5 - 15 days before flight: 40% refund
      16 - 30 days before flight: 60% refund
      > 30 days before flight:   80% refund
    """
    if days_before_flight < 5:
        refund_percentage = 20
    elif days_before_flight <= 15:
        refund_percentage = 40
    elif days_before_flight <= 30:
        refund_percentage = 60
    else:
        refund_percentage = 80

    refund_amount = round(ticket_price * (refund_percentage / 100.0), 2)
    return {
        "refund_percentage": refund_percentage,
        "refund_amount": refund_amount
    }


# =====================================================================
# SECTION 5 - PYDANTIC SCHEMAS & ROUTING SETUP
# =====================================================================


class TicketCancellationInput(BaseModel):
    seat_numbers: List[int] = Field(..., min_length=1)

    @field_validator("seat_numbers")
    @classmethod
    def validate_unique_seats(cls, values):
        if not values:
            raise ValueError("seat_numbers cannot be empty")
        if len(values) != len(set(values)):
            raise ValueError("Duplicate seat numbers are not allowed")
        return values


router = APIRouter(tags=["Cancellation"])



from passenger_module import require_passenger


@router.post(
    "/passenger/bookings/{booking_id}/cancel",
    summary="Cancel one or multiple tickets"
)
def cancel_tickets(
    booking_id: str,
    request: TicketCancellationInput,
    account: Dict[str, Any] = Depends(require_passenger),
):
    # 1. Find booking and verify ownership
    bookings, booking = find_booking(booking_id)
    username = booking.get("username", "")
    if normalize(username) != normalize(account.get("username", "")):
        raise HTTPException(
            status_code=403,
            detail="You can only cancel bookings belonging to your account.",
        )

    # 2. Allow cancellation only for confirmed bookings
    if booking.get("status") not in {
        "CONFIRMED",
        "PARTIALLY_CANCELLED"
    }:
        raise HTTPException(
            status_code=409,
            detail="This booking cannot be cancelled"
        )

    # 3. Get seats booked by this passenger
    booked_seats = booking.get("seat_numbers", [])
    if not booked_seats:
        raise HTTPException(
            status_code=400,
            detail="No active seats available for cancellation"
        )

    # 4. Resolve and match cancel_seats against booked_seats
    str_to_booked = {str(s): s for s in booked_seats}
    cancel_seats = []
    for s in request.seat_numbers:
        if s in booked_seats:
            cancel_seats.append(s)
        elif str(s) in str_to_booked:
            cancel_seats.append(str_to_booked[str(s)])
        else:
            cancel_seats.append(s)

    # Ensure passenger cancels only their own seats
    if not set(cancel_seats).issubset(set(booked_seats)):
        raise HTTPException(
            status_code=403,
            detail="You can cancel only seats from your own booking"
        )

    # 5. Calculate days remaining before flight
    departure_date = date.fromisoformat(str(booking["departure_date"])[:10])
    days_before_flight = (
        departure_date - date.today()
    ).days

    if days_before_flight < 0:
        raise HTTPException(
            status_code=400,
            detail="Flight has already departed"
        )

    # 6. Find seat availability record
    seats_db, date_key, flight_key, record = find_seat_record(
        departure_date,
        booking["flight_id"]
    )

    available_field, total_field, booked_field = seat_field_names(
        booking["seat_type"]
    )

    # Verify that all requested seats are actually marked booked
    booked_in_system = set(record.get(booked_field, []))
    str_booked_in_system = {str(s) for s in booked_in_system}

    if not (set(cancel_seats).issubset(booked_in_system) or {str(s) for s in cancel_seats}.issubset(str_booked_in_system)):
        raise HTTPException(
            status_code=409,
            detail="Some selected seats are not currently booked"
        )

    # 7. Calculate original price per ticket
    # Save the original values before the first cancellation.
    original_count = booking.setdefault(
        "original_passenger_count",
        booking.get("passenger_count", len(booked_seats))
    )

    original_price = booking.setdefault(
        "original_total_price",
        booking.get("total_price", 0)
    )

    if not original_count or int(original_count) <= 0:
        raise HTTPException(
            status_code=500,
            detail="Invalid original passenger count"
        )

    if original_price is None or float(original_price) <= 0:
        raise HTTPException(
            status_code=500,
            detail="Invalid original total price"
        )

    ticket_price = float(original_price) / int(original_count)

    # 8. Calculate refund for each cancelled seat
    total_refund = 0.0
    refund_details = []

    for seat in cancel_seats:
        refund_info = calculate_refund(
            ticket_price,
            days_before_flight
        )

        refund_amount = refund_info["refund_amount"]
        total_refund += refund_amount

        refund_details.append({
            "seat_number": seat,
            "ticket_price": round(ticket_price, 2),
            "refund_percentage": refund_info["refund_percentage"],
            "refund_amount": refund_amount
        })

    total_refund = round(total_refund, 2)

    # 9. Release cancelled seats
    cancel_seats_set = set(cancel_seats)
    cancel_seats_str_set = {str(s) for s in cancel_seats}

    remaining_booked_seats = [
        seat for seat in record.get(booked_field, [])
        if seat not in cancel_seats_set and str(seat) not in cancel_seats_str_set
    ]

    record[booked_field] = remaining_booked_seats

    # Increase available seats
    record[available_field] = record.get(available_field, 0) + len(cancel_seats)
    if total_field in record and record[available_field] > record[total_field]:
        record[available_field] = record[total_field]

    seats_db[date_key][flight_key] = record

    # 10. Update passenger booking
    booking["seat_numbers"] = [
        seat for seat in booked_seats
        if seat not in cancel_seats_set and str(seat) not in cancel_seats_str_set
    ]

    booking["cancelled_seats"] = (
        booking.get("cancelled_seats", []) + cancel_seats
    )

    # Update passenger records list if stored per passenger
    if "passengers" in booking and isinstance(booking["passengers"], list):
        remove_indexes = {
            index for index, seat in enumerate(booked_seats)
            if seat in cancel_seats_set or str(seat) in cancel_seats_str_set
        }
        booking["passengers"] = [
            passenger for index, passenger in enumerate(booking["passengers"])
            if index not in remove_indexes
        ]

    booking["passenger_count"] = len(
        booking["seat_numbers"]
    )

    # Update remaining total price
    booking["total_price"] = round(ticket_price * booking["passenger_count"], 2)

    # 11. Update booking status
    if booking["passenger_count"] == 0:
        booking["status"] = "CANCELLED"
    else:
        booking["status"] = "PARTIALLY_CANCELLED"

    # 12. Store refund and cancellation history
    booking["total_refund"] = round(
        float(booking.get("total_refund", 0)) + total_refund,
        2
    )

    cancellation_record = {
        "cancelled_seats": cancel_seats,
        "days_before_flight": days_before_flight,
        "refund_details": refund_details,
        "total_refund": total_refund,
        "cancelled_at": datetime.now(timezone.utc).isoformat()
    }

    booking.setdefault(
        "cancellation_history", []
    ).append(cancellation_record)

    # 13. Update payment records if payment file exists
    try:
        payments = load_payments()
        payment = next(
            (
                p for p in payments
                if p.get("booking_id") == booking_id
                and normalize(p.get("username", "")) == normalize(username)
                and p.get("status") in {"SUCCESS", "PARTIALLY_REFUNDED"}
            ),
            None
        )
        if payment is not None:
            payment["refunded_amount"] = round(
                float(payment.get("refunded_amount", 0)) + total_refund, 2
            )
            payment.setdefault("refund_transactions", []).append({
                "refund_id": "REF-" + uuid.uuid4().hex[:10].upper(),
                "booking_id": booking_id,
                "seat_numbers": cancel_seats,
                "amount": total_refund,
                "currency": "INR",
                "refund_percentage": refund_details[0]["refund_percentage"] if refund_details else 0,
                "days_before_flight": days_before_flight,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            payment["status"] = "PARTIALLY_REFUNDED" if booking["seat_numbers"] else "REFUNDED"
            save_json(PAYMENT_FILE, payments)
    except Exception:
        pass

    # 14. Save updated JSON files
    save_json(SEAT_FILE, seats_db)
    save_json(BOOKING_FILE, bookings)

    # 15. Return cancellation details
    return {
        "message": "Ticket cancellation successful",
        "booking_id": booking_id,
        "cancelled_seats": cancel_seats,
        "remaining_seats_in_booking": booking["seat_numbers"],
        "passenger_count_remaining": booking["passenger_count"],
        "available_seats_now": record[available_field],
        "days_before_flight": days_before_flight,
        "refund_details": refund_details,
        "total_refund": total_refund,
        "currency": "INR",
        "booking_status": booking["status"]
    }


# Include router in app so that both cancellation.router and cancellation.app work
