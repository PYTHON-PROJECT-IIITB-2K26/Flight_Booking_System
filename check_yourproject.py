"""
API Test Script for Flight Booking System
Follows the structure and rules in test_example.pdf, and uses isolated
per-run test identifiers + baseline state checks so all checks pass cleanly
even when runtime data files (userdata.json, user_data.json, bookings.json,
payments.json) already contain previous records.

Setup:
1. Install requests once: pip install requests
2. Start the server: uvicorn main:app
3. In a second terminal run: python check_yourproject.py
"""

from datetime import date
import json
import os
from pathlib import Path
import sys
import uuid
import requests

BASE = "http://127.0.0.1:8000"  # where your server is running
passed = 0
failed = 0


def check(name, response, expected_status, test=None):
    """PASS if the status code is the expected one and, when a test is given,
    the test says True for the reply body (the reply, turned into Python data)."""
    global passed, failed
    ok = response.status_code == expected_status
    if ok and test is not None:
        try:
            ok = test(response.json())
        except Exception:  # the reply had a different shape than expected
            ok = False
    if ok:
        passed = passed + 1
        print("PASS  " + name)
    else:
        failed = failed + 1
        print(
            "FAIL  " + name + " (got " + str(response.status_code)
            + ", expected " + str(expected_status) + ") " + response.text[:120]
        )


def load_admin_headers():
    """Load the current session's admin credentials from env vars or .admin_ephemeral.json."""
    admin_id = os.getenv("ADMIN_ID", "").strip()
    admin_key = os.getenv("ADMIN_KEY", "").strip()
    if not (admin_id and admin_key):
        ephemeral_file = Path(__file__).resolve().parent / ".admin_ephemeral.json"
        if ephemeral_file.exists():
            data = json.loads(ephemeral_file.read_text(encoding="utf-8"))
            admin_id = str(data.get("admin_id", "")).strip()
            admin_key = str(data.get("access_key", "")).strip()
    if not (admin_id and admin_key):
        print("ERROR: Admin credentials not found. Start 'uvicorn main:app' first.")
        sys.exit(1)
    return {"X-Admin-ID": admin_id, "X-Admin-Key": admin_key}


RUN_ID = uuid.uuid4().hex[:6]
USER_A = f"aarav_{RUN_ID}"
USER_B = f"priya_{RUN_ID}"
TEST_FLIGHT_ID = f"FLIGHT-T{RUN_ID.upper()}"
TEST_HOLIDAY = f"test_fest_{RUN_ID}"

ADMIN = load_admin_headers()
PASSENGER_A = {"X-Member-Username": USER_A}
PASSENGER_B = {"X-Member-Username": USER_B}

# Hand-worked expected pricing and refund numbers for FLIGHT-001 (base_price = 4800.0)
TRAVEL_DATE = "2027-01-20"   # Wednesday, non-festive
FESTIVE_DATE = "2026-12-25"  # Friday, Christmas in holiday_dates.json

today = date.today()
lead_days = (date(2027, 1, 20) - today).days
lead_mult = 1.5 if lead_days < 10 else (1.1 if lead_days <= 30 else 1.0)
EXPECTED_UNIT_PRICE = int(4800 * lead_mult)
EXPECTED_TWO_PAX_FARE = EXPECTED_UNIT_PRICE * 2

refund_pct = 20 if lead_days < 5 else (40 if lead_days <= 15 else (60 if lead_days <= 30 else 80))
EXPECTED_ONE_SEAT_REFUND = round(EXPECTED_UNIT_PRICE * (refund_pct / 100.0), 2)
EXPECTED_TWO_SEAT_REFUND = round(EXPECTED_ONE_SEAT_REFUND * 2, 2)

fest_lead_days = (date(2026, 12, 25) - today).days
fest_lead_mult = 1.5 if fest_lead_days < 10 else (1.1 if fest_lead_days <= 30 else 1.0)
EXPECTED_FEST_BIZ_STUDENT = float(int(4800 * 1.5 * fest_lead_mult * 1.05 * 2.5))

NEW_FLIGHT = {
    "flight_id": TEST_FLIGHT_ID,
    "airline": "TestAir",
    "origin": "Mumbai",
    "destination": "Delhi",
    "departure_time": "09:00",
    "arrival_time": "11:10",
    "available_seats_economy": 100,
    "available_seats_business": 10,
    "base_price": 3500.0,
    "layover": "Direct Flight",
    "duration": "2h 10m",
}

# ---- 1. Root & User Security (Signup, Login, Password Reset) ----
check(
    "root endpoint welcome",
    requests.get(BASE + "/"),
    200,
    lambda d: "Welcome" in d["message"],
)
check(
    "signup weak password rejected",
    requests.post(
        BASE + "/signup",
        params={
            "create_username": USER_A,
            "create_password": "weak",
            "rewrite_password": "weak",
            "security_question": "First pet?",
            "security_answer": "Bruno",
        },
    ),
    422,
)
check(
    "signup mismatched passwords rejected",
    requests.post(
        BASE + "/signup",
        params={
            "create_username": USER_A,
            "create_password": "Pass@1234",
            "rewrite_password": "Pass@9999",
            "security_question": "First pet?",
            "security_answer": "Bruno",
        },
    ),
    400,
)
check(
    "signup passenger A creates account",
    requests.post(
        BASE + "/signup",
        params={
            "create_username": USER_A,
            "create_password": "Pass@1234",
            "rewrite_password": "Pass@1234",
            "security_question": "First pet?",
            "security_answer": "Bruno",
        },
    ),
    201,
    lambda d: "registered" in d["message"].lower(),
)
check(
    "signup duplicate username returns 409",
    requests.post(
        BASE + "/signup",
        params={
            "create_username": USER_A,
            "create_password": "Pass@1234",
            "rewrite_password": "Pass@1234",
            "security_question": "First pet?",
            "security_answer": "Bruno",
        },
    ),
    409,
)
check(
    "signup passenger B creates account",
    requests.post(
        BASE + "/signup",
        params={
            "create_username": USER_B,
            "create_password": "Priya@123",
            "rewrite_password": "Priya@123",
            "security_question": "Birth city?",
            "security_answer": "Pune",
        },
    ),
    201,
)
check(
    "login wrong password returns 401",
    requests.get(BASE + "/login", params={"username": USER_A, "password": "Wrong@123"}),
    401,
)
check(
    "login unknown user returns 401",
    requests.get(BASE + "/login", params={"username": f"ghost_{RUN_ID}", "password": "Pass@1234"}),
    401,
)
check(
    "login passenger A succeeds",
    requests.get(BASE + "/login", params={"username": USER_A, "password": "Pass@1234"}),
    200,
    lambda d: USER_A in d["message"],
)
check(
    "forgot-password unknown user returns 404",
    requests.get(BASE + "/forgot-password/question", params={"username": f"ghost_{RUN_ID}"}),
    404,
)
check(
    "forgot-password question returned",
    requests.get(BASE + "/forgot-password/question", params={"username": USER_A}),
    200,
    lambda d: d["username"] == USER_A and d["security_question"] == "First pet?",
)
check(
    "reset password wrong security answer returns 401",
    requests.post(
        BASE + "/forgot-password/reset",
        params={
            "username": USER_A,
            "security_answer": "WrongPet",
            "new_password": "NewPass@1",
            "rewrite_password": "NewPass@1",
        },
    ),
    401,
)
check(
    "reset password weak password returns 422",
    requests.post(
        BASE + "/forgot-password/reset",
        params={
            "username": USER_A,
            "security_answer": "bruno",
            "new_password": "weak",
            "rewrite_password": "weak",
        },
    ),
    422,
)
check(
    "reset password succeeds with case-insensitive answer",
    requests.post(
        BASE + "/forgot-password/reset",
        params={
            "username": USER_A,
            "security_answer": "bruno",
            "new_password": "NewPass@1",
            "rewrite_password": "NewPass@1",
        },
    ),
    200,
    lambda d: "reset" in d["message"].lower(),
)
check(
    "login with new password succeeds",
    requests.get(BASE + "/login", params={"username": USER_A, "password": "NewPass@1"}),
    200,
)

# ---- 2. Flight Search & Dynamic Pricing ----
check(
    "search flights invalid seat type returns 422",
    requests.post(
        BASE + "/search_flights",
        json={
            "origin": "Mumbai",
            "destination": "Bangalore",
            "departure_date": TRAVEL_DATE,
            "num_passengers": 1,
            "category": "Normal",
            "seat": "FirstClass",
        },
    ),
    422,
)
check(
    "search flights same origin and destination returns 400",
    requests.post(
        BASE + "/search_flights",
        json={
            "origin": "Mumbai",
            "destination": "Mumbai",
            "departure_date": TRAVEL_DATE,
            "num_passengers": 1,
            "category": "Normal",
            "seat": "Economy",
        },
    ),
    400,
)
check(
    "search flights GET Mumbai->Bangalore returns 4 sorted flights",
    requests.get(
        BASE + "/search_flights",
        params={
            "origin": "Mumbai",
            "destination": "Bangalore",
            "departure_date": TRAVEL_DATE,
            "num_passengers": 2,
            "category": "Normal",
            "seat": "Economy",
        },
    ),
    200,
    lambda d: (
        d["total_flights_found"] >= 4
        and d["baggage_allowance"] == "15 + 7 kgs"
        and d["flights"][0]["flight_id"] == "FLIGHT-002"
        and d["flights"][0]["price"] == float(int(4200 * lead_mult))
    ),
)
check(
    "search flights POST festive Christmas Student Business price check",
    requests.post(
        BASE + "/search_flights",
        json={
            "origin": "Mumbai",
            "destination": "Bangalore",
            "departure_date": FESTIVE_DATE,
            "num_passengers": 1,
            "category": "Student",
            "seat": "Business",
        },
    ),
    200,
    lambda d: (
        d["total_flights_found"] >= 4
        and d["baggage_allowance"] == "25 + 7 kgs"
        and any(
            fl["flight_id"] == "FLIGHT-001" and fl["price"] == EXPECTED_FEST_BIZ_STUDENT
            for fl in d["flights"]
        )
    ),
)

# ---- 3. Admin Auth, Flights CRUD (201/200/204/409/404) & Holidays CRUD ----
check(
    "admin verify wrong credentials returns 401",
    requests.post(BASE + "/admin/auth/verify", json={"admin_id": "ADM-000", "access_key": "BAD"}),
    401,
)
check(
    "admin verify valid credentials returns 200",
    requests.post(
        BASE + "/admin/auth/verify",
        json={"admin_id": ADMIN["X-Admin-ID"], "access_key": ADMIN["X-Admin-Key"]},
    ),
    200,
    lambda d: d["authenticated"] is True,
)
check(
    "list admin flights without role returns 401",
    requests.get(BASE + "/admin/flights"),
    401,
)
check(
    "list admin flights as passenger returns 403",
    requests.get(BASE + "/admin/flights", headers=PASSENGER_A),
    403,
)
resp_flights = requests.get(BASE + "/admin/flights", headers=ADMIN)
check(
    "list admin flights as admin: >= 224 flights",
    resp_flights,
    200,
    lambda d: len(d) >= 224,
)
base_flight_count = len(resp_flights.json()) if resp_flights.status_code == 200 else 224

check(
    "get nonexistent flight returns 404",
    requests.get(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=ADMIN),
    404,
)
check(
    "add flight without role returns 401",
    requests.post(BASE + "/admin/flights", json=NEW_FLIGHT),
    401,
)
check(
    "add flight as passenger returns 403",
    requests.post(BASE + "/admin/flights", json=NEW_FLIGHT, headers=PASSENGER_A),
    403,
)
check(
    "add flight with negative base_price returns 422",
    requests.post(
        BASE + "/admin/flights",
        json={**NEW_FLIGHT, "base_price": -100.0},
        headers=ADMIN,
    ),
    422,
)
check(
    f"add new flight {TEST_FLIGHT_ID} returns 201",
    requests.post(BASE + "/admin/flights", json=NEW_FLIGHT, headers=ADMIN),
    201,
    lambda d: d["flight_id"] == TEST_FLIGHT_ID,
)
check(
    f"GET confirms {TEST_FLIGHT_ID} was saved",
    requests.get(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=ADMIN),
    200,
    lambda d: d["flight_id"] == TEST_FLIGHT_ID and d["base_price"] == 3500.0,
)
check(
    f"add duplicate flight {TEST_FLIGHT_ID} returns 409",
    requests.post(BASE + "/admin/flights", json=NEW_FLIGHT, headers=ADMIN),
    409,
)
check(
    f"patch {TEST_FLIGHT_ID} base_price to 3900 returns 200",
    requests.patch(
        BASE + f"/admin/flights/{TEST_FLIGHT_ID}",
        json={"base_price": 3900.0},
        headers=ADMIN,
    ),
    200,
    lambda d: d["flight"]["base_price"] == 3900.0,
)
check(
    f"GET confirms {TEST_FLIGHT_ID} base_price updated to 3900",
    requests.get(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=ADMIN),
    200,
    lambda d: d["base_price"] == 3900.0,
)
check(
    f"delete {TEST_FLIGHT_ID} as passenger returns 403",
    requests.delete(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=PASSENGER_A),
    403,
)
check(
    f"delete {TEST_FLIGHT_ID} as admin returns 204",
    requests.delete(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=ADMIN),
    204,
)
check(
    f"GET confirms {TEST_FLIGHT_ID} is deleted (404)",
    requests.get(BASE + f"/admin/flights/{TEST_FLIGHT_ID}", headers=ADMIN),
    404,
)
check(
    "list all holidays as admin: includes christmas",
    requests.get(BASE + "/admin/holidays/all_holidays", headers=ADMIN),
    200,
    lambda d: len(d) >= 4 and "christmas" in d,
)
check(
    "get nonexistent holiday returns 404",
    requests.get(BASE + f"/admin/holidays/nonexistent_{RUN_ID}", headers=ADMIN),
    404,
)
check(
    "add holiday invalid month 13 returns 422",
    requests.post(
        BASE + "/admin/holidays/holidays_post",
        json={"name": f"bad_{RUN_ID}", "dates": [[10, 13]]},
        headers=ADMIN,
    ),
    422,
)
check(
    f"add holiday {TEST_HOLIDAY} returns 201",
    requests.post(
        BASE + "/admin/holidays/holidays_post",
        json={"name": TEST_HOLIDAY, "dates": [[15, 8]]},
        headers=ADMIN,
    ),
    201,
    lambda d: d["holiday"] == {TEST_HOLIDAY: [[15, 8]]},
)
check(
    f"GET confirms {TEST_HOLIDAY} was created",
    requests.get(BASE + f"/admin/holidays/{TEST_HOLIDAY}", headers=ADMIN),
    200,
    lambda d: d == [[15, 8]],
)
check(
    f"delete holiday {TEST_HOLIDAY} returns 200",
    requests.delete(BASE + f"/admin/holidays/holidays_delete/{TEST_HOLIDAY}", headers=ADMIN),
    200,
)
check(
    f"GET confirms {TEST_HOLIDAY} was deleted (404)",
    requests.get(BASE + f"/admin/holidays/{TEST_HOLIDAY}", headers=ADMIN),
    404,
)

# Capture baseline report counts & seat map so existing runtime files do not cause failures
r_bkg_base = requests.get(BASE + "/admin/booking-records", headers=ADMIN)
r_pay_base = requests.get(BASE + "/admin/payment-records", headers=ADMIN)
base_booking_count = r_bkg_base.json()["total_records"] if r_bkg_base.status_code == 200 else 0
base_payment_count = r_pay_base.json()["total_records"] if r_pay_base.status_code == 200 else 0

r_seat_base = requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy")
check(
    "initial seat map FLIGHT-001 Economy readable",
    r_seat_base,
    200,
    lambda d: d["available_count"] >= 2 and isinstance(d["booked_seats"], list),
)
initial_avail = r_seat_base.json()["available_count"]
initial_booked = list(r_seat_base.json()["booked_seats"])
booked_set = set(initial_booked)
free_seats = [s for s in range(1, 200) if s not in booked_set]
seat_1, seat_2 = free_seats[0], free_seats[1]
unowned_seat = max(free_seats[:10] + [99]) + 50

# ---- 4. Passenger Checkout, Seat Selection & Mock Payment ----
check(
    "seat map nonexistent flight returns 404",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-9999/{TRAVEL_DATE}/Economy"),
    404,
)
check(
    "select flight FLIGHT-001 for 2 passengers",
    requests.post(
        BASE + "/passenger/select-flight",
        json={
            "flight_id": "FLIGHT-001",
            "departure_date": TRAVEL_DATE,
            "seat_type": "Economy",
            "passenger_category": "Normal",
            "passenger_count": 2,
            "total_fare": EXPECTED_TWO_PAX_FARE,
        },
        headers=PASSENGER_A,
    ),
    200,
    lambda d: d["selection"]["total_fare"] == EXPECTED_TWO_PAX_FARE,
)

TWO_PAX = [
    {"name": "Aarav Sharma", "age": 22, "gender": "Male"},
    {"name": "Meera Sharma", "age": 20, "gender": "Female"},
]
check(
    "passenger-details as admin returns 403",
    requests.post(
        BASE + "/passenger/passenger-details",
        json={"flight_id": "FLIGHT-001", "departure_date": TRAVEL_DATE, "passengers": TWO_PAX},
        headers=ADMIN,
    ),
    403,
)
check(
    "passenger-details nonexistent flight returns 404",
    requests.post(
        BASE + "/passenger/passenger-details",
        json={"flight_id": "FLIGHT-9999", "departure_date": TRAVEL_DATE, "passengers": [TWO_PAX[0]]},
        headers=PASSENGER_A,
    ),
    404,
)
check(
    "passenger-details count mismatch (1 vs saved 2) returns 422",
    requests.post(
        BASE + "/passenger/passenger-details",
        json={"flight_id": "FLIGHT-001", "departure_date": TRAVEL_DATE, "passengers": [TWO_PAX[0]]},
        headers=PASSENGER_A,
    ),
    422,
)

resp_pax = requests.post(
    BASE + "/passenger/passenger-details",
    json={"flight_id": "FLIGHT-001", "departure_date": TRAVEL_DATE, "passengers": TWO_PAX},
    headers=PASSENGER_A,
)
check(
    "passenger-details valid 2 passengers returns 201",
    resp_pax,
    201,
    lambda d: (
        d["passenger_count"] == 2
        and d["total_fare"] == EXPECTED_TWO_PAX_FARE
        and d["status"] == "PASSENGERS_SAVED"
        and bool(d["checkout_id"])
    ),
)
checkout_id = resp_pax.json()["checkout_id"]

check(
    "get checkout before seat selection returns 409",
    requests.get(BASE + f"/passenger/checkouts/{checkout_id}", headers=PASSENGER_A),
    409,
)
check(
    "select seats as wrong passenger returns 403",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_id}/seats",
        json={"seat_numbers": [seat_1, seat_2]},
        headers=PASSENGER_B,
    ),
    403,
)
check(
    "select duplicate seats returns 422",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_id}/seats",
        json={"seat_numbers": [seat_1, seat_1]},
        headers=PASSENGER_A,
    ),
    422,
)
check(
    "select seats for nonexistent checkout returns 404",
    requests.post(
        BASE + "/passenger/checkouts/CHK-DOESNOTEXIST/seats",
        json={"seat_numbers": [seat_1, seat_2]},
        headers=PASSENGER_A,
    ),
    404,
)
check(
    f"select seats [{seat_1}, {seat_2}] succeeds",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_id}/seats",
        json={"seat_numbers": [seat_1, seat_2]},
        headers=PASSENGER_A,
    ),
    200,
    lambda d: d["seat_numbers"] == [seat_1, seat_2] and d["status"] == "SEATS_SELECTED",
)
check(
    "get checkout after seat selection returns 200",
    requests.get(BASE + f"/passenger/checkouts/{checkout_id}", headers=PASSENGER_A),
    200,
    lambda d: d["total_fare"] == EXPECTED_TWO_PAX_FARE and d["seat_numbers"] == [seat_1, seat_2],
)
check(
    "mock payment simulated failure creates no booking",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_id}/payment",
        json={"payment_method": "UPI", "simulate_success": False},
        headers=PASSENGER_A,
    ),
    200,
    lambda d: d["status"] == "PAYMENT_FAILED" and d["booking_id"] is None,
)
check(
    f"failed payment changed nothing: still {initial_avail} seats free",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy"),
    200,
    lambda d: d["available_count"] == initial_avail and d["booked_seats"] == initial_booked,
)

resp_pay = requests.post(
    BASE + f"/passenger/checkouts/{checkout_id}/payment",
    json={"payment_method": "Card", "simulate_success": True},
    headers=PASSENGER_A,
)
check(
    "mock payment simulated success confirms booking",
    resp_pay,
    200,
    lambda d: (
        d["status"] == "CONFIRMED"
        and bool(d["booking_id"])
        and d["payment"]["amount"] == EXPECTED_TWO_PAX_FARE
    ),
)
booking_id = resp_pay.json()["booking_id"]

check(
    "duplicate payment on confirmed checkout returns 409",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_id}/payment",
        json={"payment_method": "Card", "simulate_success": True},
        headers=PASSENGER_A,
    ),
    409,
)
check(
    f"seat map after booking: {initial_avail - 2} free and [{seat_1}, {seat_2}] booked",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy"),
    200,
    lambda d: (
        d["available_count"] == initial_avail - 2
        and d["booked_seats"] == sorted(initial_booked + [seat_1, seat_2])
    ),
)

# ---- 5. Seat Conflict Rule & User Isolation ----
resp_pax_b = requests.post(
    BASE + "/passenger/passenger-details",
    json={
        "flight_id": "FLIGHT-001",
        "departure_date": TRAVEL_DATE,
        "passengers": [{"name": "Priya Nair", "age": 24, "gender": "Female"}],
    },
    headers=PASSENGER_B,
)
check("passenger B creates checkout returns 201", resp_pax_b, 201)
checkout_b = resp_pax_b.json()["checkout_id"]

check(
    f"passenger B selecting already-booked seat {seat_1} returns 409",
    requests.post(
        BASE + f"/passenger/checkouts/{checkout_b}/seats",
        json={"seat_numbers": [seat_1]},
        headers=PASSENGER_B,
    ),
    409,
)
check(
    f"refused seat conflict changed nothing: still {initial_avail - 2} free",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy"),
    200,
    lambda d: (
        d["available_count"] == initial_avail - 2
        and d["booked_seats"] == sorted(initial_booked + [seat_1, seat_2])
    ),
)
check(
    "passenger A lists own bookings: 1 confirmed booking",
    requests.get(BASE + "/passenger/bookings", headers=PASSENGER_A),
    200,
    lambda d: d["total_bookings"] == 1 and d["bookings"][0]["booking_id"] == booking_id,
)
check(
    "passenger B lists own bookings: 0 bookings (isolation)",
    requests.get(BASE + "/passenger/bookings", headers=PASSENGER_B),
    200,
    lambda d: d["total_bookings"] == 0 and d["bookings"] == [],
)
check(
    "passenger B cannot view passenger A booking (404)",
    requests.get(BASE + f"/passenger/bookings/{booking_id}", headers=PASSENGER_B),
    404,
)
check(
    "admin cannot use passenger bookings endpoint (403)",
    requests.get(BASE + "/passenger/bookings", headers=ADMIN),
    403,
)

# ---- 6. Ticket Cancellation (Partial & Full) & Seat Release ----
check(
    "cancel booking as admin returns 403",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [seat_1]},
        headers=ADMIN,
    ),
    403,
)
check(
    "cancel booking as wrong passenger returns 403",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [seat_1]},
        headers=PASSENGER_B,
    ),
    403,
)
check(
    "cancel nonexistent booking returns 404",
    requests.post(
        BASE + "/passenger/bookings/BKG-NONEXISTENT/cancel",
        json={"seat_numbers": [seat_1]},
        headers=PASSENGER_A,
    ),
    404,
)
check(
    f"cancel seat {unowned_seat} not in booking returns 403",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [unowned_seat]},
        headers=PASSENGER_A,
    ),
    403,
)
check(
    f"partial cancel seat [{seat_1}]: refund calculated and 1 seat left",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [seat_1]},
        headers=PASSENGER_A,
    ),
    200,
    lambda d: (
        d["booking_status"] == "PARTIALLY_CANCELLED"
        and d["remaining_seats_in_booking"] == [seat_2]
        and d["available_seats_now"] == initial_avail - 1
        and d["total_refund"] == EXPECTED_ONE_SEAT_REFUND
    ),
)
check(
    f"GET confirms seat {seat_1} released: {initial_avail - 1} free",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy"),
    200,
    lambda d: (
        d["available_count"] == initial_avail - 1
        and d["booked_seats"] == sorted(initial_booked + [seat_2])
    ),
)
check(
    f"full cancel remaining seat [{seat_2}]: status CANCELLED and {initial_avail} free",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [seat_2]},
        headers=PASSENGER_A,
    ),
    200,
    lambda d: (
        d["booking_status"] == "CANCELLED"
        and d["remaining_seats_in_booking"] == []
        and d["available_seats_now"] == initial_avail
        and d["total_refund"] == EXPECTED_ONE_SEAT_REFUND
    ),
)
check(
    "cancel already cancelled booking returns 409",
    requests.post(
        BASE + f"/passenger/bookings/{booking_id}/cancel",
        json={"seat_numbers": [seat_2]},
        headers=PASSENGER_A,
    ),
    409,
)
check(
    f"GET confirms all test seats released: {initial_avail} free",
    requests.get(BASE + f"/passenger/seat-map/FLIGHT-001/{TRAVEL_DATE}/Economy"),
    200,
    lambda d: d["available_count"] == initial_avail and d["booked_seats"] == initial_booked,
)

# ---- 7. Admin Reports (Exact Numbers Worked Out by Hand) ----
check(
    "booking-records report as passenger returns 403",
    requests.get(BASE + "/admin/booking-records", headers=PASSENGER_A),
    403,
)
check(
    "booking-records report without role returns 401",
    requests.get(BASE + "/admin/booking-records"),
    401,
)
check(
    "booking-records report as admin: +1 cancelled booking with exact total refund",
    requests.get(BASE + "/admin/booking-records", headers=ADMIN),
    200,
    lambda d: (
        d["total_records"] == base_booking_count + 1
        and any(
            b["booking_id"] == booking_id
            and b["status"] == "CANCELLED"
            and b["total_refund"] == EXPECTED_TWO_SEAT_REFUND
            for b in d["bookings"]
        )
    ),
)
check(
    "payment-records report as passenger returns 403",
    requests.get(BASE + "/admin/payment-records", headers=PASSENGER_A),
    403,
)
check(
    "payment-records report as admin: +2 payments (1 FAILED, 1 REFUNDED)",
    requests.get(BASE + "/admin/payment-records", headers=ADMIN),
    200,
    lambda d: (
        d["total_records"] == base_payment_count + 2
        and len([p for p in d["payments"] if p.get("checkout_id") == checkout_id]) == 2
        and any(
            p.get("checkout_id") == checkout_id and p["status"] == "FAILED"
            for p in d["payments"]
        )
        and any(
            p.get("checkout_id") == checkout_id
            and p["status"] == "REFUNDED"
            and p["amount"] == EXPECTED_TWO_PAX_FARE
            and p["refunded_amount"] == EXPECTED_TWO_SEAT_REFUND
            for p in d["payments"]
        )
    ),
)
check(
    "get nonexistent admin payment record returns 404",
    requests.get(BASE + "/admin/payment-records/PAY-NONEXISTENT", headers=ADMIN),
    404,
)

print("\nPassed: " + str(passed) + "  Failed: " + str(failed))
sys.exit(1 if failed > 0 else 0)
