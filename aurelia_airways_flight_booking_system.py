"""
===============================================================================
AURELIA AIRWAYS — CLASSIC LUXURY FLIGHT BOOKING & OPERATIONS FRONTEND
===============================================================================

Drop this single file (`app.py`) directly into your `Flight_Booking_System`
project directory alongside `main.py`, `passenger_module.py`,
`password_answer_hashing_integration.py`, `dynamicprice.py`, `holiday_dates.py`,
and your JSON databases.

Run with:
    streamlit run app.py

ARCHITECTURE & SECURITY HIGHLIGHTS
----------------------------------
1. Ephemeral Admin Security:
   On every server start, a cryptographically secure Admin ID and Password are
   generated in memory (never written to disk, never exposed in the UI) and
   printed exclusively to the backend server terminal. Verification uses
   constant-time comparison (`hmac.compare_digest`) over SHA-256 digests.

2. Strict Passenger Data Isolation:
   Authenticated passengers can only inspect, book, pay for, or cancel records
   bound to their own verified session username. All user-supplied text is
   HTML-escaped before rendering.

3. Seamless Backend Compatibility:
   - Uses the exact salted SHA-256 credential hashing from
     `password_answer_hashing_integration.py` (and optionally calls the live
     FastAPI endpoints if `uvicorn main:app` is running on port 8000).
   - Preserves the exact JSON schemas of `userdata.json`, `user_data.json`,
     `seat_availability.json`, `bookings.json`, `payments.json`,
     `flight_database.json`, and `holiday_dates.py` with thread-safe atomic
     file writes.
   - Integrates directly with `dynamicprice.calculate_flight_price` when
     available, with a transparent fallback pricing engine.
===============================================================================
"""

from __future__ import annotations

import ast
import csv
import hashlib
import hmac
import html
import importlib
import io
import json
import os
import re
import secrets
import string
import tempfile
import threading
import uuid
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    import requests
except ImportError:
    requests = None

# =============================================================================
# 1. PAGE CONFIGURATION & PATHS
# =============================================================================

st.set_page_config(
    page_title="Aurelia Airways — Reservations",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BASE_DIR = Path(__file__).resolve().parent
FLIGHT_DB_PATH = BASE_DIR / "flight_database.json"
SEAT_AVAILABILITY_PATH = BASE_DIR / "seat_availability.json"
BOOKINGS_PATH = BASE_DIR / "bookings.json"
PAYMENTS_PATH = BASE_DIR / "payments.json"
USER_DATA_PATH = BASE_DIR / "user_data.json"
USERDATA_PATH = BASE_DIR / "userdata.json"
HOLIDAY_PY_PATH = BASE_DIR / "holiday_dates.py"
HOLIDAY_JSON_PATH = BASE_DIR / "holidays.json"

FASTAPI_BASE_URL = os.getenv("FLIGHT_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
CURRENCY_SYMBOL = "₹"
CURRENCY_CODE = "INR"
MAX_PASSENGERS = 9
FILE_LOCK = threading.RLock()

# Standard airport codes for polished route presentation
CITY_IATA_MAP: Dict[str, str] = {
    "delhi": "DEL",
    "new delhi": "DEL",
    "mumbai": "BOM",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "chennai": "MAA",
    "kolkata": "CCU",
    "hyderabad": "HYD",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "goa": "GOI",
    "jaipur": "JAI",
    "kochi": "COK",
    "cochin": "COK",
    "lucknow": "LKO",
    "chandigarh": "IXC",
    "guwahati": "GAU",
    "patna": "PAT",
    "srinagar": "SXR",
    "thiruvananthapuram": "TRV",
    "bhubaneswar": "BBI",
    "indore": "IDR",
    "nagpur": "NAG",
    "coimbatore": "CJB",
    "visakhapatnam": "VTZ",
    "varanasi": "VNS",
    "amritsar": "ATQ",
    "udaipur": "UDR",
    "dubai": "DXB",
    "singapore": "SIN",
    "london": "LHR",
    "paris": "CDG",
    "tokyo": "HND",
    "new york": "JFK",
    "zurich": "ZRH",
    "doha": "DOH",
    "bangkok": "BKK",
}


# =============================================================================
# 2. EPHEMERAL ADMIN CREDENTIAL GENERATION (ONCE PER SERVER STARTUP)
# =============================================================================

@st.cache_resource(show_spinner=False)
def get_ephemeral_admin_vault() -> Dict[str, str]:
    """
    Generate a fresh, cryptographically secure Admin ID and Password once when
    the server process boots. Stored ONLY as SHA-256 digests in memory; plain
    credentials are printed solely to the backend server console.
    """
    admin_id = f"ADM-{secrets.token_hex(4).upper()}"
    alphabet = string.ascii_letters + string.digits + "!@#$%&*"
    while True:
        raw_password = "".join(secrets.choice(alphabet) for _ in range(14))
        if (
            any(c.isupper() for c in raw_password)
            and any(c.islower() for c in raw_password)
            and any(c.isdigit() for c in raw_password)
            and any(c in "!@#$%&*" for c in raw_password)
        ):
            break

    salt = secrets.token_hex(16)
    id_digest = hashlib.sha256(f"{salt}:{admin_id}".encode("utf-8")).hexdigest()
    pw_digest = hashlib.sha256(f"{salt}:{raw_password}".encode("utf-8")).hexdigest()

    # Print exclusively to the backend server terminal — never sent to browser
    banner = (
        "\n"
        "======================================================================\n"
        "  AURELIA AIRWAYS · EPHEMERAL ADMIN CREDENTIALS (CURRENT SERVER BOOT) \n"
        "======================================================================\n"
        f"  Admin ID       : {admin_id}\n"
        f"  Admin Password : {raw_password}\n"
        "  Security Note  : Generated in memory only. Rotates on every restart.\n"
        "======================================================================\n"
    )
    print(banner, flush=True)

    return {
        "salt": salt,
        "id_digest": id_digest,
        "pw_digest": pw_digest,
        "boot_time": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
    }


def verify_admin_credentials(entered_id: str, entered_password: str) -> bool:
    """Constant-time verification against the server's ephemeral admin vault."""
    vault = get_ephemeral_admin_vault()
    salt = vault["salt"]
    cand_id = hashlib.sha256(f"{salt}:{entered_id.strip()}".encode("utf-8")).hexdigest()
    cand_pw = hashlib.sha256(f"{salt}:{entered_password}".encode("utf-8")).hexdigest()
    id_ok = hmac.compare_digest(cand_id, vault["id_digest"])
    pw_ok = hmac.compare_digest(cand_pw, vault["pw_digest"])
    return id_ok and pw_ok


# Trigger credential generation immediately when server starts
_ADMIN_VAULT = get_ephemeral_admin_vault()


# =============================================================================
# 3. ATOMIC JSON STORAGE & BACKEND BRIDGE HELPERS
# =============================================================================

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def generate_code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def normalize_str(value: Any) -> str:
    return str(value or "").strip().casefold()


def esc(value: Any) -> str:
    """Escape any dynamic text before injecting into HTML templates."""
    return html.escape(str(value if value is not None else ""))


def format_inr(amount: float | int) -> str:
    """Format INR currency with Indian comma grouping (e.g., 1,24,500)."""
    try:
        n = int(round(float(amount)))
    except (TypeError, ValueError):
        return f"{CURRENCY_SYMBOL}0"
    neg = n < 0
    s = str(abs(n))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        formatted = ",".join(reversed(parts)) + "," + last3
    else:
        formatted = s
    return f"-{CURRENCY_SYMBOL}{formatted}" if neg else f"{CURRENCY_SYMBOL}{formatted}"


def city_to_iata(city: str) -> str:
    clean = str(city or "").strip()
    if len(clean) == 3 and clean.isalpha():
        return clean.upper()
    code = CITY_IATA_MAP.get(clean.casefold())
    if code:
        return code
    letters = "".join(ch for ch in clean if ch.isalpha()).upper()
    return (letters[:3] or "IND").ljust(3, "X")


def read_json_file(path: Path, default: Any) -> Any:
    with FILE_LOCK:
        if not path.exists():
            return deepcopy(default)
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return deepcopy(default)


def write_json_file(path: Path, data: Any) -> None:
    """Crash-safe atomic write using temp file + os.replace."""
    with FILE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                suffix=".tmp",
                delete=False,
            ) as tmp:
                json.dump(data, tmp, indent=4, ensure_ascii=False)
                tmp.write("\n")
                tmp_path = tmp.name
            os.replace(tmp_path, path)
        except OSError as exc:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise RuntimeError(f"Unable to persist {path.name}: {exc}") from exc


def hash_credential_text(text: str) -> str:
    """Exact hashing algorithm from password_answer_hashing_integration.py."""
    salted = f"secure_salt_prefix_{text.strip()}_secure_salt_suffix"
    return hashlib.sha256(salted.encode("utf-8")).hexdigest()


def is_valid_password(password: str) -> bool:
    special = set(string.punctuation)
    upper = set(string.ascii_uppercase)
    return (
        len(password) >= 8
        and bool(set(password) & special)
        and bool(set(password) & upper)
    )


def try_api_call(
    method: str,
    endpoint: str,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: float = 1.5,
) -> Optional[Tuple[int, Any]]:
    """
    Attempt a call against the local FastAPI server if it is online.
    Returns (status_code, json_payload) or None if backend server is unreachable.
    """
    if requests is None:
        return None
    url = f"{FASTAPI_BASE_URL}{endpoint}"
    try:
        resp = requests.request(
            method=method.upper(),
            url=url,
            params=params,
            json=json_body,
            timeout=timeout,
        )
        try:
            payload = resp.json()
        except ValueError:
            payload = {"detail": resp.text}
        return resp.status_code, payload
    except Exception:
        return None


# =============================================================================
# 4. AUTHENTICATION OPERATIONS (USERDATA.JSON + FASTAPI SYNC)
# =============================================================================

def auth_signup(
    username: str,
    password: str,
    confirm_password: str,
    security_question: str,
    security_answer: str,
) -> Tuple[bool, str]:
    uname = username.strip()
    if len(uname) < 3:
        return False, "Username must be at least 3 characters long."
    if uname.casefold() in {"admin", "administrator", "root", "guest"} or uname.upper().startswith("ADM-"):
        return False, "That username is reserved. Please choose another."
    if password != confirm_password:
        return False, "Passwords do not match."
    if not is_valid_password(password):
        return (
            False,
            "Password must be at least 8 characters with at least one uppercase letter and one special character.",
        )
    if not security_question.strip() or not security_answer.strip():
        return False, "Please provide both a security question and answer."

    # Try live FastAPI /signup first so in-memory backend stays synchronized
    api_res = try_api_call(
        "POST",
        "/signup",
        params={
            "create_username": uname,
            "create_password": password,
            "rewrite_password": confirm_password,
            "security_question": security_question.strip(),
            "security_answer": security_answer.strip(),
        },
    )
    if api_res is not None:
        code, payload = api_res
        if code in (200, 201):
            return True, payload.get("message", "Account created successfully.")
        return False, payload.get("detail", "Registration failed.")

    # Direct local atomic persistence (exact match with userdata.json)
    with FILE_LOCK:
        users = read_json_file(USERDATA_PATH, [])
        if any(normalize_str(u.get("username")) == normalize_str(uname) for u in users):
            return False, "Username already exists."
        users.append(
            {
                "username": uname,
                "password": hash_credential_text(password),
                "security_question": security_question.strip(),
                "security_answer": hash_credential_text(security_answer.strip().lower()),
            }
        )
        write_json_file(USERDATA_PATH, users)
    return True, "Account registered successfully. You may now sign in."


def auth_login(username: str, password: str) -> Tuple[bool, str]:
    uname = username.strip()
    if not uname or not password:
        return False, "Please enter both your username and password."

    api_res = try_api_call("GET", "/login", params={"username": uname, "password": password})
    if api_res is not None:
        code, payload = api_res
        if code == 200:
            return True, payload.get("message", f"Welcome back, {uname}.")
        return False, payload.get("detail", "Invalid credentials.")

    users = read_json_file(USERDATA_PATH, [])
    for item in users:
        if item.get("username") == uname:
            if hmac.compare_digest(str(item.get("password", "")), hash_credential_text(password)):
                return True, f"Welcome back, {uname}."
            return False, "Incorrect password."
    return False, "Account not found."


def auth_get_security_question(username: str) -> Tuple[bool, str]:
    uname = username.strip()
    if not uname:
        return False, "Please enter your username."

    api_res = try_api_call("GET", "/forgot-password/question", params={"username": uname})
    if api_res is not None:
        code, payload = api_res
        if code == 200:
            return True, payload.get("security_question", "")
        return False, payload.get("detail", "Username not found.")

    users = read_json_file(USERDATA_PATH, [])
    for item in users:
        if item.get("username") == uname:
            return True, item.get("security_question", "No security question configured.")
    return False, "Username not found."


def auth_reset_password(
    username: str, security_answer: str, new_password: str, confirm_password: str
) -> Tuple[bool, str]:
    uname = username.strip()
    if new_password != confirm_password:
        return False, "New passwords do not match."
    if not is_valid_password(new_password):
        return (
            False,
            "Password must be at least 8 characters with at least one uppercase letter and one special character.",
        )

    api_res = try_api_call(
        "POST",
        "/forgot-password/reset",
        params={
            "username": uname,
            "security_answer": security_answer.strip(),
            "new_password": new_password,
            "rewrite_password": confirm_password,
        },
    )
    if api_res is not None:
        code, payload = api_res
        if code == 200:
            return True, payload.get("message", "Password updated.")
        return False, payload.get("detail", "Password reset failed.")

    with FILE_LOCK:
        users = read_json_file(USERDATA_PATH, [])
        for item in users:
            if item.get("username") == uname:
                expected_ans = str(item.get("security_answer", ""))
                provided_hash = hash_credential_text(security_answer.strip().lower())
                if not hmac.compare_digest(expected_ans, provided_hash):
                    return False, "Incorrect security answer."
                item["password"] = hash_credential_text(new_password)
                write_json_file(USERDATA_PATH, users)
                return True, "Password successfully reset. You may now sign in."
    return False, "Username not found."


# =============================================================================
# 5. FLIGHT DATABASE, FESTIVALS & DYNAMIC PRICING ENGINE
# =============================================================================

DEFAULT_FESTIVALS: Dict[str, str] = {
    "2026-11-08": "Diwali",
    "2026-11-24": "Guru Nanak Jayanti",
    "2026-12-25": "Christmas Day",
    "2026-12-31": "New Year's Eve",
    "2027-01-01": "New Year's Day",
    "2027-01-14": "Makar Sankranti / Pongal",
    "2027-01-26": "Republic Day",
    "2027-03-22": "Holi",
    "2027-08-15": "Independence Day",
    "2027-10-02": "Gandhi Jayanti",
}


def load_festivals() -> Dict[str, str]:
    """
    Read festival/holiday dates as { 'YYYY-MM-DD': 'Festival Name' }.
    Checks holiday_dates.py first, then holidays.json, then falls back cleanly.
    """
    festivals: Dict[str, str] = {}

    if HOLIDAY_PY_PATH.exists():
        try:
            source = HOLIDAY_PY_PATH.read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    try:
                        val = ast.literal_eval(node.value)
                    except Exception:
                        continue
                    if isinstance(val, dict):
                        for k, v in val.items():
                            ks, vs = str(k).strip(), str(v).strip()
                            if re.match(r"^\d{4}-\d{2}-\d{2}$", ks):
                                festivals[ks] = vs
                            elif re.match(r"^\d{4}-\d{2}-\d{2}$", vs):
                                festivals[vs] = ks
                    elif isinstance(val, (list, set, tuple)):
                        for item in val:
                            if isinstance(item, dict):
                                d = str(item.get("date") or item.get("holiday_date") or "").strip()[:10]
                                n = str(item.get("name") or item.get("festival") or "Festival").strip()
                                if re.match(r"^\d{4}-\d{2}-\d{2}$", d):
                                    festivals[d] = n
                            elif isinstance(item, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", item.strip()):
                                festivals[item.strip()] = "Public Holiday / Festival"
        except Exception:
            pass

    if HOLIDAY_JSON_PATH.exists():
        raw = read_json_file(HOLIDAY_JSON_PATH, {})
        if isinstance(raw, dict):
            for k, v in raw.items():
                if re.match(r"^\d{4}-\d{2}-\d{2}$", str(k).strip()):
                    festivals[str(k).strip()] = str(v).strip()

    if not festivals:
        festivals = dict(DEFAULT_FESTIVALS)

    return dict(sorted(festivals.items()))


def save_festivals(festivals: Dict[str, str]) -> None:
    """
    Persist updated festival dates to both holidays.json and holiday_dates.py
    so backend dynamic pricing modules immediately pick up admin changes.
    """
    cleaned = {
        str(k).strip()[:10]: str(v).strip()
        for k, v in sorted(festivals.items())
        if re.match(r"^\d{4}-\d{2}-\d{2}$", str(k).strip()[:10]) and str(v).strip()
    }
    write_json_file(HOLIDAY_JSON_PATH, cleaned)

    # Also update holiday_dates.py safely preserving standard Python symbols
    py_lines = [
        '"""Auto-synchronized holiday & festival calendar managed by Admin."""',
        "",
        f"HOLIDAY_DATES = {json.dumps(cleaned, indent=4, ensure_ascii=False)}",
        "",
        "FESTIVAL_DATES = HOLIDAY_DATES",
        "HOLIDAYS = list(HOLIDAY_DATES.keys())",
        "",
    ]
    with FILE_LOCK:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=BASE_DIR,
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp.write("\n".join(py_lines))
                tmp_path = tmp.name
            os.replace(tmp_path, HOLIDAY_PY_PATH)
        except OSError:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)


def _normalize_flight_dict(raw: Dict[str, Any], fallback_id: str = "") -> Dict[str, Any]:
    """Normalize diverse teammate schemas in flight_database.json to one clean model."""
    fid = str(
        raw.get("flight_id")
        or raw.get("flight_number")
        or raw.get("id")
        or fallback_id
    ).strip().upper()
    airline = str(
        raw.get("airline")
        or raw.get("airline_name")
        or raw.get("carrier")
        or "Aurelia Airways"
    ).strip()
    origin = str(
        raw.get("origin")
        or raw.get("source")
        or raw.get("from")
        or raw.get("from_city")
        or raw.get("departure_city")
        or "Delhi"
    ).strip()
    destination = str(
        raw.get("destination")
        or raw.get("to")
        or raw.get("to_city")
        or raw.get("arrival_city")
        or "Mumbai"
    ).strip()
    dep_time = str(
        raw.get("departure_time")
        or raw.get("dep_time")
        or raw.get("departure")
        or "08:30"
    ).strip()
    arr_time = str(
        raw.get("arrival_time")
        or raw.get("arr_time")
        or raw.get("arrival")
        or "10:45"
    ).strip()
    duration = str(raw.get("duration") or raw.get("flight_duration") or "").strip()
    if not duration:
        duration = _compute_duration(dep_time, arr_time)

    base_price = 5500
    for key in ("base_price", "base_fare", "price", "economy_price", "fare", "ticket_price"):
        if raw.get(key) not in (None, ""):
            try:
                base_price = int(round(float(raw[key])))
                break
            except (TypeError, ValueError):
                pass

    econ_cap = 150
    for key in ("economy_seats", "total_seats_economy", "seats_economy", "available_seats_economy"):
        if raw.get(key) not in (None, ""):
            try:
                econ_cap = int(raw[key])
                break
            except (TypeError, ValueError):
                pass

    biz_cap = 24
    for key in ("business_seats", "total_seats_business", "seats_business", "available_seats_business"):
        if raw.get(key) not in (None, ""):
            try:
                biz_cap = int(raw[key])
                break
            except (TypeError, ValueError):
                pass

    aircraft = str(raw.get("aircraft") or raw.get("aircraft_type") or "Airbus A321neo").strip()

    return {
        "flight_id": fid,
        "airline": airline,
        "origin": origin,
        "destination": destination,
        "departure_time": dep_time,
        "arrival_time": arr_time,
        "duration": duration,
        "base_price": base_price,
        "economy_seats": econ_cap,
        "business_seats": biz_cap,
        "aircraft": aircraft,
        "_raw": raw,
    }


def _compute_duration(dep: str, arr: str) -> str:
    try:
        t1 = datetime.strptime(dep[:5], "%H:%M")
        t2 = datetime.strptime(arr[:5], "%H:%M")
        diff = int((t2 - t1).total_seconds() // 60)
        if diff <= 0:
            diff += 24 * 60
        return f"{diff // 60}h {diff % 60:02d}m"
    except Exception:
        return "2h 15m"


def _synthesize_fallback_flights() -> List[Dict[str, Any]]:
    """
    Only used if `flight_database.json` is absent. Builds realistic daily Indian
    routes aligned with IDs inside `seat_availability.json`.
    """
    seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
    sample_day = next(iter(seat_data.values()), {}) if isinstance(seat_data, dict) else {}
    flight_ids = sorted(sample_day.keys()) if sample_day else [f"FLIGHT-{i:03d}" for i in range(1, 25)]

    cities = ["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Goa", "Jaipur"]
    airlines = ["Aurelia Airways", "Vistara Heritage", "Air India Express", "IndiGo Premier", "Akasa Air"]
    aircrafts = ["Airbus A350-900", "Boeing 787-9 Dreamliner", "Airbus A321neo", "Boeing 737 MAX"]

    flights: List[Dict[str, Any]] = []
    for idx, fid in enumerate(flight_ids):
        o_idx = idx % len(cities)
        d_idx = (idx + 1 + (idx // len(cities))) % len(cities)
        if o_idx == d_idx:
            d_idx = (d_idx + 1) % len(cities)
        dep_h = (5 + (idx * 2) % 18) % 24
        dep_m = (idx * 15) % 60
        dur_min = 95 + (idx % 6) * 25
        arr_total = dep_h * 60 + dep_m + dur_min
        arr_h = (arr_total // 60) % 24
        arr_m = arr_total % 60
        seat_info = sample_day.get(fid, {})
        flights.append(
            {
                "flight_id": fid,
                "airline": airlines[idx % len(airlines)],
                "origin": cities[o_idx],
                "destination": cities[d_idx],
                "departure_time": f"{dep_h:02d}:{dep_m:02d}",
                "arrival_time": f"{arr_h:02d}:{arr_m:02d}",
                "duration": f"{dur_min // 60}h {dur_min % 60:02d}m",
                "base_price": 4200 + (idx % 9) * 650,
                "economy_seats": int(seat_info.get("available_seats_economy", 150)),
                "business_seats": int(seat_info.get("available_seats_business", 24)),
                "aircraft": aircrafts[idx % len(aircrafts)],
            }
        )
    return flights


def load_flights() -> List[Dict[str, Any]]:
    """Load daily flight timetable from flight_database.json (supporting list or dict)."""
    if not FLIGHT_DB_PATH.exists():
        return _synthesize_fallback_flights()

    raw_db = read_json_file(FLIGHT_DB_PATH, [])
    flights: List[Dict[str, Any]] = []

    if isinstance(raw_db, list):
        for idx, item in enumerate(raw_db):
            if isinstance(item, dict):
                flights.append(_normalize_flight_dict(item, f"FLIGHT-{idx + 1:03d}"))
    elif isinstance(raw_db, dict):
        if "flights" in raw_db and isinstance(raw_db["flights"], list):
            for idx, item in enumerate(raw_db["flights"]):
                if isinstance(item, dict):
                    flights.append(_normalize_flight_dict(item, f"FLIGHT-{idx + 1:03d}"))
        else:
            for fid, item in raw_db.items():
                if isinstance(item, dict):
                    flights.append(_normalize_flight_dict(item, str(fid)))

    return flights if flights else _synthesize_fallback_flights()


def upsert_flight_in_db(flight_payload: Dict[str, Any], is_new: bool = False) -> Tuple[bool, str]:
    """
    Admin operation: add or update a flight in flight_database.json while
    preserving the existing file layout (list vs dict) and syncing
    seat_availability.json for all tracked dates.
    """
    fid = flight_payload["flight_id"].strip().upper()
    with FILE_LOCK:
        raw_db = read_json_file(FLIGHT_DB_PATH, []) if FLIGHT_DB_PATH.exists() else []

        clean_record = {
            "flight_id": fid,
            "airline": flight_payload["airline"].strip(),
            "origin": flight_payload["origin"].strip(),
            "destination": flight_payload["destination"].strip(),
            "departure_time": flight_payload["departure_time"].strip(),
            "arrival_time": flight_payload["arrival_time"].strip(),
            "duration": _compute_duration(
                flight_payload["departure_time"].strip(),
                flight_payload["arrival_time"].strip(),
            ),
            "base_price": int(flight_payload["base_price"]),
            "economy_seats": int(flight_payload["economy_seats"]),
            "business_seats": int(flight_payload["business_seats"]),
            "aircraft": flight_payload.get("aircraft", "Airbus A321neo").strip(),
        }

        if isinstance(raw_db, dict) and "flights" not in raw_db:
            exists = any(normalize_str(k) == normalize_str(fid) for k in raw_db)
            if is_new and exists:
                return False, f"Flight {fid} already exists."
            target_key = next((k for k in raw_db if normalize_str(k) == normalize_str(fid)), fid)
            existing = dict(raw_db.get(target_key, {}))
            existing.update(clean_record)
            raw_db[target_key] = existing
            write_json_file(FLIGHT_DB_PATH, raw_db)
        else:
            container = raw_db["flights"] if (isinstance(raw_db, dict) and isinstance(raw_db.get("flights"), list)) else (raw_db if isinstance(raw_db, list) else [])
            match_idx = None
            for i, row in enumerate(container):
                if isinstance(row, dict) and normalize_str(row.get("flight_id") or row.get("id")) == normalize_str(fid):
                    match_idx = i
                    break
            if is_new and match_idx is not None:
                return False, f"Flight {fid} already exists."
            if match_idx is not None:
                updated = dict(container[match_idx])
                updated.update(clean_record)
                # Also update common alternate keys if they existed in the original file
                if "source" in updated:
                    updated["source"] = clean_record["origin"]
                if "price" in updated:
                    updated["price"] = clean_record["base_price"]
                if "base_fare" in updated:
                    updated["base_fare"] = clean_record["base_price"]
                container[match_idx] = updated
            else:
                container.append(clean_record)

            if isinstance(raw_db, dict) and "flights" in raw_db:
                raw_db["flights"] = container
                write_json_file(FLIGHT_DB_PATH, raw_db)
            else:
                write_json_file(FLIGHT_DB_PATH, container)

        # Sync seat_availability.json so the flight is immediately bookable
        seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
        if not seat_data:
            today = date.today()
            for offset in range(30):
                dkey = (today + timedelta(days=offset)).isoformat()
                seat_data[dkey] = {}

        for dkey, day_map in seat_data.items():
            if not isinstance(day_map, dict):
                continue
            existing_seat = day_map.get(fid)
            if existing_seat is None:
                day_map[fid] = {
                    "available_seats_economy": clean_record["economy_seats"],
                    "available_seats_business": clean_record["business_seats"],
                    "booked_seats_economy": [],
                    "booked_seats_business": [],
                }
            else:
                booked_econ = len(existing_seat.get("booked_seats_economy", []))
                booked_biz = len(existing_seat.get("booked_seats_business", []))
                existing_seat["available_seats_economy"] = max(0, clean_record["economy_seats"] - booked_econ)
                existing_seat["available_seats_business"] = max(0, clean_record["business_seats"] - booked_biz)
        write_json_file(SEAT_AVAILABILITY_PATH, seat_data)

    return True, f"Flight {fid} {'added to' if is_new else 'updated in'} the daily schedule."


def ensure_seat_entry(flight: Dict[str, Any], dep_date_str: str) -> Dict[str, Any]:
    """Ensure seat_availability.json has an entry for (dep_date_str, flight_id)."""
    fid = flight["flight_id"]
    with FILE_LOCK:
        seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
        day_map = seat_data.setdefault(dep_date_str, {})
        if fid not in day_map:
            day_map[fid] = {
                "available_seats_economy": int(flight.get("economy_seats", 150)),
                "available_seats_business": int(flight.get("business_seats", 24)),
                "booked_seats_economy": [],
                "booked_seats_business": [],
            }
            write_json_file(SEAT_AVAILABILITY_PATH, seat_data)
        return deepcopy(day_map[fid])


def compute_dynamic_pricing(
    flight: Dict[str, Any],
    dep_date: date,
    seat_type: str,
    passenger_category: str,
    passenger_count: int,
    festivals: Dict[str, str],
) -> Dict[str, Any]:
    """
    Calculate dynamic per-passenger and total fares.
    Delegates to `dynamicprice.calculate_flight_price` if available in the
    project directory, while always returning an itemized breakdown for the UI.
    """
    base_price = int(flight.get("base_price", 5000))
    today = date.today()
    days_until = max(0, (dep_date - today).days)
    dep_str = dep_date.isoformat()
    festival_name = festivals.get(dep_str)

    # Check if within +/- 1 day of a festival for festive-window clarity
    if not festival_name:
        for offset in (-1, 1):
            adj = (dep_date + timedelta(days=offset)).isoformat()
            if adj in festivals:
                festival_name = f"{festivals[adj]} Eve/Window"
                break

    is_business = normalize_str(seat_type) == "business"
    is_student = normalize_str(passenger_category) == "student"
    is_senior = normalize_str(passenger_category) in {"senior citizen", "senior"}

    # Cabin base
    cabin_mult = 1.85 if is_business else 1.0
    cabin_fare = base_price * cabin_mult

    # Proximity multiplier
    if days_until <= 2:
        prox_mult, prox_label = 1.45, "Last-Minute Demand (+45%)"
    elif days_until <= 7:
        prox_mult, prox_label = 1.25, "Short Notice (+25%)"
    elif days_until <= 15:
        prox_mult, prox_label = 1.12, "Standard Window (+12%)"
    elif days_until <= 30:
        prox_mult, prox_label = 1.00, "Advance Fare (Base)"
    else:
        prox_mult, prox_label = 0.92, "Early Reservation (-8%)"

    # Festival multiplier
    fest_mult = 1.30 if festival_name else 1.0

    # Category discount
    if is_student:
        cat_mult, cat_label = 0.90, "Student Concession (-10%)"
    elif is_senior:
        cat_mult, cat_label = 0.88, "Senior Citizen Privilege (-12%)"
    else:
        cat_mult, cat_label = 1.00, "Standard Adult"

    fallback_per_person = int(round(cabin_fare * prox_mult * fest_mult * cat_mult))

    # Attempt to use the project's native dynamicprice.py module
    per_person = fallback_per_person
    used_native_engine = False
    try:
        dp_mod = importlib.import_module("dynamicprice")
        importlib.reload(dp_mod)
        if hasattr(dp_mod, "calculate_flight_price"):
            native_val = dp_mod.calculate_flight_price(
                flight_date_str=dep_str,
                booking_date_str=today.isoformat(),
                base_price=base_price,
                is_student=is_student,
                is_business=is_business,
            )
            if isinstance(native_val, (int, float)) and native_val > 0:
                per_person = int(round(float(native_val)))
                if is_senior:
                    per_person = int(round(per_person * 0.92))
                used_native_engine = True
    except Exception:
        pass

    total_fare = int(per_person * passenger_count)
    return {
        "base_price": base_price,
        "cabin_fare": int(round(cabin_fare)),
        "per_person": per_person,
        "total_fare": total_fare,
        "days_until": days_until,
        "proximity_label": prox_label,
        "festival_name": festival_name,
        "category_label": cat_label,
        "used_native_engine": used_native_engine,
    }


# =============================================================================
# 6. CHECKOUT, SEAT RESERVATION, PAYMENT & PARTIAL CANCELLATION ENGINE
# =============================================================================

def create_checkout_record(
    username: str,
    flight: Dict[str, Any],
    dep_date_str: str,
    seat_type: str,
    passenger_category: str,
    passengers: List[Dict[str, Any]],
    total_fare: int,
) -> Dict[str, Any]:
    """Save passenger manifest to user_data.json and generate a server Checkout ID."""
    checkout_id = generate_code("CHK")
    now = utc_now_iso()
    record = {
        "username": username,
        "flight_id": flight["flight_id"],
        "airline": flight.get("airline", "Aurelia Airways"),
        "origin": flight.get("origin", ""),
        "destination": flight.get("destination", ""),
        "departure_time": flight.get("departure_time", ""),
        "arrival_time": flight.get("arrival_time", ""),
        "departure_date": dep_date_str,
        "seat_type": seat_type,
        "passenger_category": passenger_category,
        "passenger_count": len(passengers),
        "total_fare": int(total_fare),
        "total_price": int(total_fare),
        "currency": CURRENCY_CODE,
        "created_at": now,
        "status": "PASSENGERS_SAVED",
        "passengers": passengers,
        "seat_numbers": [],
        "checkout_id": checkout_id,
        "passenger_details_saved_at": now,
    }
    with FILE_LOCK:
        records = read_json_file(USER_DATA_PATH, [])
        records.append(record)
        write_json_file(USER_DATA_PATH, records)
    return record


def save_checkout_seats(
    username: str, checkout_id: str, seat_numbers: List[int]
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate seat availability and bind seat numbers to the user's checkout."""
    with FILE_LOCK:
        records = read_json_file(USER_DATA_PATH, [])
        checkout = next((r for r in records if r.get("checkout_id") == checkout_id), None)
        if not checkout:
            return False, "Checkout session not found.", None
        if normalize_str(checkout.get("username")) != normalize_str(username):
            return False, "Access denied: checkout does not belong to your account.", None

        expected_count = int(checkout.get("passenger_count", 0))
        if len(seat_numbers) != expected_count or len(set(seat_numbers)) != expected_count:
            return False, f"Please select exactly {expected_count} unique seat(s).", None

        seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
        day_map = seat_data.get(checkout["departure_date"], {})
        seat_rec = day_map.get(checkout["flight_id"])
        if not seat_rec:
            return False, "Seat inventory for this flight date was not found.", None

        is_biz = normalize_str(checkout.get("seat_type")) == "business"
        avail_key = "available_seats_business" if is_biz else "available_seats_economy"
        booked_key = "booked_seats_business" if is_biz else "booked_seats_economy"

        already_booked = {int(s) for s in seat_rec.get(booked_key, [])}
        conflicts = [s for s in seat_numbers if int(s) in already_booked]
        if conflicts:
            return False, f"Seat(s) {conflicts} were just reserved by another traveller. Please choose others.", None
        if int(seat_rec.get(avail_key, 0)) < expected_count:
            return False, "Insufficient seats remaining in this cabin.", None

        checkout["seat_numbers"] = sorted(int(s) for s in seat_numbers)
        checkout["status"] = "SEATS_SELECTED"
        checkout["seats_selected_at"] = utc_now_iso()
        write_json_file(USER_DATA_PATH, records)
        return True, "Seats held for checkout.", deepcopy(checkout)


def execute_mock_payment(
    username: str,
    checkout_id: str,
    payment_method: str,
    simulate_success: bool,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Execute mock payment. Only on success are seats locked in
    seat_availability.json and a confirmed booking written to bookings.json.
    """
    with FILE_LOCK:
        records = read_json_file(USER_DATA_PATH, [])
        checkout = next((r for r in records if r.get("checkout_id") == checkout_id), None)
        if not checkout:
            return False, "Checkout record not found.", None
        if normalize_str(checkout.get("username")) != normalize_str(username):
            return False, "Unauthorized payment attempt blocked.", None
        if checkout.get("status") == "CONFIRMED":
            return False, "This reservation has already been settled and confirmed.", None

        p_count = int(checkout.get("passenger_count", 0))
        seat_numbers = [int(s) for s in checkout.get("seat_numbers", [])]
        if len(seat_numbers) != p_count:
            return False, "Seat selection is incomplete.", None

        seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
        day_map = seat_data.get(checkout["departure_date"], {})
        seat_rec = day_map.get(checkout["flight_id"])
        if not seat_rec:
            return False, "Flight seat inventory unavailable.", None

        is_biz = normalize_str(checkout.get("seat_type")) == "business"
        avail_key = "available_seats_business" if is_biz else "available_seats_economy"
        booked_key = "booked_seats_business" if is_biz else "booked_seats_economy"

        booked_now = {int(s) for s in seat_rec.get(booked_key, [])}
        conflicts = [s for s in seat_numbers if s in booked_now]
        if conflicts:
            return False, f"Seats {conflicts} are no longer available. Please re-select seats.", None
        if int(seat_rec.get(avail_key, 0)) < p_count:
            return False, "Not enough remaining seats to confirm booking.", None

        amount = int(checkout.get("total_fare", checkout.get("total_price", 0)))
        payment_id = generate_code("PAY")
        booking_id = generate_code("BKG") if simulate_success else None
        now = utc_now_iso()

        payment_rec = {
            "payment_id": payment_id,
            "checkout_id": checkout_id,
            "booking_id": booking_id,
            "username": username,
            "amount": amount,
            "currency": checkout.get("currency", CURRENCY_CODE),
            "payment_method": payment_method,
            "status": "SUCCESS" if simulate_success else "FAILED",
            "transaction_reference": generate_code("MOCKTXN") if simulate_success else None,
            "created_at": now,
        }

        payments = read_json_file(PAYMENTS_PATH, [])
        payments.append(payment_rec)

        if simulate_success:
            seat_rec.setdefault(booked_key, [])
            seat_rec[booked_key].extend(seat_numbers)
            seat_rec[booked_key] = sorted(int(s) for s in seat_rec[booked_key])
            seat_rec[avail_key] = max(0, int(seat_rec[avail_key]) - p_count)

            booking_rec = {
                "booking_id": booking_id,
                "checkout_id": checkout_id,
                "username": username,
                "flight_id": checkout["flight_id"],
                "airline": checkout.get("airline", "Aurelia Airways"),
                "origin": checkout.get("origin", ""),
                "destination": checkout.get("destination", ""),
                "departure_time": checkout.get("departure_time", ""),
                "arrival_time": checkout.get("arrival_time", ""),
                "departure_date": checkout["departure_date"],
                "seat_type": checkout["seat_type"],
                "passenger_category": checkout.get("passenger_category", "Normal"),
                "passenger_count": p_count,
                "passengers": deepcopy(checkout["passengers"]),
                "seat_numbers": list(seat_numbers),
                "total_fare": amount,
                "total_price": amount,
                "original_passenger_count": p_count,
                "original_total_price": amount,
                "currency": checkout.get("currency", CURRENCY_CODE),
                "payment_id": payment_id,
                "status": "CONFIRMED",
                "created_at": checkout.get("created_at", now),
                "confirmed_at": now,
                "cancelled_seats": [],
                "total_refund": 0,
                "cancellation_history": [],
            }

            bookings = read_json_file(BOOKINGS_PATH, [])
            bookings.append(booking_rec)

            checkout["booking_id"] = booking_id
            checkout["payment_id"] = payment_id
            checkout["status"] = "CONFIRMED"
            checkout["confirmed_at"] = now

            write_json_file(SEAT_AVAILABILITY_PATH, seat_data)
            write_json_file(BOOKINGS_PATH, bookings)
            write_json_file(USER_DATA_PATH, records)
            write_json_file(PAYMENTS_PATH, payments)
            return True, "Payment authorized and reservation confirmed.", booking_rec
        else:
            checkout["payment_id"] = payment_id
            checkout["status"] = "PAYMENT_FAILED"
            write_json_file(USER_DATA_PATH, records)
            write_json_file(PAYMENTS_PATH, payments)
            return (
                False,
                "Mock payment was declined. No booking was issued and no seats were charged or locked.",
                None,
            )


def calculate_refund_quote(booking: Dict[str, Any], num_cancelling: int) -> Dict[str, Any]:
    """Compute transparent mock refund amount based on days prior to departure."""
    try:
        dep_dt = date.fromisoformat(str(booking.get("departure_date", ""))[:10])
        days_prior = (dep_dt - date.today()).days
    except ValueError:
        days_prior = 0

    if days_prior >= 15:
        pct, policy = 0.90, "15+ days prior (90% refund)"
    elif days_prior >= 7:
        pct, policy = 0.75, "7–14 days prior (75% refund)"
    elif days_prior >= 3:
        pct, policy = 0.50, "3–6 days prior (50% refund)"
    elif days_prior >= 1:
        pct, policy = 0.25, "1–2 days prior (25% refund)"
    else:
        pct, policy = 0.10, "Same-day cancellation (10% refund)"

    orig_count = max(1, int(booking.get("original_passenger_count", booking.get("passenger_count", 1))))
    orig_total = float(booking.get("original_total_price", booking.get("total_price", booking.get("total_fare", 0))))
    per_ticket_price = orig_total / orig_count
    gross_cancelled = per_ticket_price * num_cancelling
    refund_amount = int(round(gross_cancelled * pct))
    cancellation_fee = int(round(gross_cancelled - refund_amount))

    return {
        "days_prior": days_prior,
        "refund_pct": int(pct * 100),
        "policy_label": policy,
        "per_ticket_price": int(round(per_ticket_price)),
        "refund_amount": refund_amount,
        "cancellation_fee": cancellation_fee,
    }


def process_partial_or_full_cancellation(
    username: str,
    booking_id: str,
    seat_indices_to_cancel: List[int],
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Cancel one, several, or all tickets within a confirmed booking belonging
    strictly to `username`. Frees cancelled seats in seat_availability.json,
    updates bookings.json, and records a mock refund in payments.json.
    """
    if not seat_indices_to_cancel:
        return False, "Please select at least one ticket to cancel.", None

    with FILE_LOCK:
        bookings = read_json_file(BOOKINGS_PATH, [])
        booking = next((b for b in bookings if b.get("booking_id") == booking_id), None)
        if not booking:
            return False, "Booking record not found.", None
        if normalize_str(booking.get("username")) != normalize_str(username):
            return False, "Access denied: you may only cancel your own bookings.", None
        if normalize_str(booking.get("status")) == "cancelled":
            return False, "This booking has already been fully cancelled.", None

        passengers = list(booking.get("passengers", []))
        seats = list(booking.get("seat_numbers", []))
        active_count = len(seats)
        valid_indices = sorted({i for i in seat_indices_to_cancel if 0 <= i < active_count})
        if not valid_indices:
            return False, "Invalid ticket selection.", None

        quote = calculate_refund_quote(booking, len(valid_indices))
        freed_seats = [int(seats[i]) for i in valid_indices]
        cancelled_passengers = [passengers[i] for i in valid_indices if i < len(passengers)]

        remaining_seats = [seats[i] for i in range(active_count) if i not in valid_indices]
        remaining_passengers = [passengers[i] for i in range(len(passengers)) if i not in valid_indices]

        # 1. Release seats in seat_availability.json
        seat_data = read_json_file(SEAT_AVAILABILITY_PATH, {})
        day_map = seat_data.get(booking["departure_date"], {})
        seat_rec = day_map.get(booking["flight_id"])
        if seat_rec:
            is_biz = normalize_str(booking.get("seat_type")) == "business"
            avail_key = "available_seats_business" if is_biz else "available_seats_economy"
            booked_key = "booked_seats_business" if is_biz else "booked_seats_economy"
            existing_booked = [int(s) for s in seat_rec.get(booked_key, [])]
            freed_set = set(freed_seats)
            actually_removed = sum(1 for s in existing_booked if s in freed_set)
            seat_rec[booked_key] = [s for s in existing_booked if s not in freed_set]
            seat_rec[avail_key] = int(seat_rec.get(avail_key, 0)) + (actually_removed or len(freed_seats))
            write_json_file(SEAT_AVAILABILITY_PATH, seat_data)

        # 2. Update booking record
        refund_id = generate_code("REF")
        now = utc_now_iso()
        cancellation_entry = {
            "refund_id": refund_id,
            "cancelled_at": now,
            "cancelled_seats": freed_seats,
            "cancelled_passengers": cancelled_passengers,
            "refund_amount": quote["refund_amount"],
            "cancellation_fee": quote["cancellation_fee"],
            "refund_percentage": quote["refund_pct"],
            "policy": quote["policy_label"],
        }

        booking["passengers"] = remaining_passengers
        booking["seat_numbers"] = remaining_seats
        booking["passenger_count"] = len(remaining_seats)
        booking.setdefault("cancelled_seats", [])
        booking["cancelled_seats"].extend(freed_seats)
        booking["total_refund"] = int(booking.get("total_refund", 0)) + quote["refund_amount"]
        booking.setdefault("cancellation_history", [])
        booking["cancellation_history"].append(cancellation_entry)
        booking["status"] = "CANCELLED" if len(remaining_seats) == 0 else "PARTIALLY_CANCELLED"
        booking["total_price"] = max(
            0,
            int(booking.get("total_price", booking.get("total_fare", 0)))
            - (quote["per_ticket_price"] * len(valid_indices)),
        )
        booking["total_fare"] = booking["total_price"]
        write_json_file(BOOKINGS_PATH, bookings)

        # 3. Record mock refund transaction in payments.json
        payments = read_json_file(PAYMENTS_PATH, [])
        payments.append(
            {
                "payment_id": refund_id,
                "checkout_id": booking.get("checkout_id"),
                "booking_id": booking_id,
                "username": username,
                "amount": -abs(quote["refund_amount"]),
                "refund_amount": quote["refund_amount"],
                "currency": booking.get("currency", CURRENCY_CODE),
                "payment_method": "Original Mode (Mock Refund)",
                "status": "REFUNDED",
                "transaction_reference": generate_code("MOCKREF"),
                "created_at": now,
            }
        )
        write_json_file(PAYMENTS_PATH, payments)

        return True, "Cancellation processed and mock refund initiated.", cancellation_entry


def get_user_bookings(username: str) -> List[Dict[str, Any]]:
    """Return ONLY bookings owned by `username`, newest first."""
    all_bookings = read_json_file(BOOKINGS_PATH, [])
    own = [b for b in all_bookings if normalize_str(b.get("username")) == normalize_str(username)]
    own.sort(key=lambda x: str(x.get("confirmed_at") or x.get("created_at") or ""), reverse=True)
    return own


# =============================================================================
# 7. CLASSIC LUXURY EDITORIAL STYLING (NO AI SLOP)
# =============================================================================

def inject_luxury_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;0,700;1,400&family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

        :root {
            --ivory: #F8F6F1;
            --ivory-deep: #EFECE4;
            --paper: #FFFFFF;
            --navy: #111C2D;
            --navy-hover: #1D2D44;
            --gold: #A68446;
            --gold-soft: #C5A059;
            --gold-tint: #FBF7EE;
            --ink: #1C1F26;
            --ink-muted: #5C6370;
            --border: #E5DFD3;
            --border-strong: #CFC6B4;
            --forest: #1B4D3E;
            --forest-bg: #ECF4F0;
            --burgundy: #7F1D1D;
            --burgundy-bg: #FDF2F2;
            --amber: #854D0E;
            --amber-bg: #FEF9E7;
        }

        /* Hide default Streamlit chrome for authentic bespoke website feel */
        #MainMenu, footer, header[data-testid="stHeader"],
        [data-testid="stToolbar"], [data-testid="stSidebar"],
        [data-testid="collapsedControl"] {
            display: none !important;
            visibility: hidden !important;
        }

        html, body, [data-testid="stAppViewContainer"], .stApp {
            background-color: var(--ivory) !important;
            color: var(--ink) !important;
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }

        .block-container {
            padding-top: 0rem !important;
            padding-bottom: 4rem !important;
            max-width: 1240px !important;
        }

        /* Editorial Typography */
        h1, h2, h3, .serif-display {
            font-family: 'Cormorant Garamond', Georgia, serif !important;
            color: var(--navy) !important;
            letter-spacing: -0.01em !important;
            font-weight: 600 !important;
        }

        .mono-code {
            font-family: 'JetBrains Mono', monospace !important;
            font-variant-numeric: tabular-nums !important;
        }

        .eyebrow {
            font-family: 'Plus Jakarta Sans', sans-serif;
            font-size: 0.70rem;
            font-weight: 600;
            letter-spacing: 0.18em;
            text-transform: uppercase;
            color: var(--gold);
            margin-bottom: 0.35rem;
        }

        /* Top Masthead */
        .masthead {
            background-color: var(--navy);
            color: #F8F6F1;
            margin: 0 -4rem 0 -4rem;
            padding: 1.05rem 4rem;
            border-bottom: 1px solid rgba(197, 160, 89, 0.35);
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .brand-mark {
            display: flex;
            align-items: baseline;
            gap: 0.85rem;
        }
        .brand-title {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 1.65rem;
            font-weight: 600;
            letter-spacing: 0.14em;
            color: #F8F6F1;
            line-height: 1;
        }
        .brand-sub {
            font-size: 0.66rem;
            letter-spacing: 0.22em;
            text-transform: uppercase;
            color: var(--gold-soft);
            font-weight: 500;
        }
        .masthead-user {
            font-size: 0.78rem;
            letter-spacing: 0.06em;
            color: #D8D2C5;
        }
        .masthead-user strong {
            color: #FFFFFF;
            font-weight: 600;
        }
        .role-pill-admin {
            display: inline-block;
            border: 1px solid var(--gold-soft);
            color: var(--gold-soft);
            padding: 0.15rem 0.55rem;
            font-size: 0.65rem;
            letter-spacing: 0.16em;
            text-transform: uppercase;
            margin-left: 0.6rem;
            border-radius: 2px;
        }

        /* Navigation Sub-bar */
        .nav-divider {
            height: 1px;
            background: var(--border);
            margin: 0.35rem 0 1.75rem 0;
        }

        /* Editorial Hero Banner */
        .hero-band {
            background: linear-gradient(135deg, #111C2D 0%, #19283F 62%, #22344D 100%);
            color: #F8F6F1;
            padding: 2.6rem 3rem;
            border-radius: 4px;
            border: 1px solid rgba(197, 160, 89, 0.28);
            margin-bottom: 1.75rem;
            position: relative;
            overflow: hidden;
        }
        .hero-band::after {
            content: "";
            position: absolute;
            right: -40px;
            top: -40px;
            width: 300px;
            height: 300px;
            border-radius: 50%;
            border: 1px solid rgba(197, 160, 89, 0.15);
            pointer-events: none;
        }
        .hero-band::before {
            content: "";
            position: absolute;
            right: 25px;
            top: 25px;
            width: 170px;
            height: 170px;
            border-radius: 50%;
            border: 1px solid rgba(197, 160, 89, 0.10);
            pointer-events: none;
        }
        .hero-heading {
            font-family: 'Cormorant Garamond', Georgia, serif !important;
            font-size: 2.55rem !important;
            font-weight: 500 !important;
            color: #FFFFFF !important;
            margin: 0.25rem 0 0.55rem 0 !important;
            line-height: 1.12 !important;
        }
        .hero-copy {
            color: #D2CBBF;
            font-size: 0.94rem;
            max-width: 640px;
            line-height: 1.65;
            margin: 0;
        }

        /* Luxury Surface Cards */
        .lux-card {
            background: var(--paper);
            border: 1px solid var(--border);
            border-radius: 4px;
            padding: 1.5rem 1.75rem;
            box-shadow: 0 2px 12px rgba(17, 28, 45, 0.035);
            margin-bottom: 1rem;
        }

        /* Flight Timetable Card */
        .flight-card {
            background: var(--paper);
            border: 1px solid var(--border);
            border-left: 3px solid var(--navy);
            border-radius: 3px;
            padding: 1.35rem 1.6rem;
            margin-bottom: 0.85rem;
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }
        .flight-card:hover {
            border-left-color: var(--gold);
            box-shadow: 0 6px 20px rgba(17, 28, 45, 0.06);
        }
        .fc-grid {
            display: grid;
            grid-template-columns: 1.35fr 2.2fr 1.15fr;
            gap: 1.25rem;
            align-items: center;
        }
        .fc-airline {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 1.32rem;
            font-weight: 600;
            color: var(--navy);
            line-height: 1.2;
        }
        .fc-meta {
            font-size: 0.76rem;
            color: var(--ink-muted);
            margin-top: 0.25rem;
            letter-spacing: 0.04em;
        }
        .fc-route {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
        }
        .fc-time {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.35rem;
            font-weight: 500;
            color: var(--navy);
            line-height: 1.1;
        }
        .fc-city {
            font-size: 0.74rem;
            color: var(--ink-muted);
            text-transform: uppercase;
            letter-spacing: 0.1em;
            margin-top: 0.2rem;
        }
        .fc-line-wrap {
            flex: 1;
            text-align: center;
        }
        .fc-duration {
            font-size: 0.72rem;
            color: var(--ink-muted);
            letter-spacing: 0.06em;
            margin-bottom: 0.3rem;
        }
        .fc-line {
            height: 1px;
            background: linear-gradient(90deg, var(--border-strong), var(--gold), var(--border-strong));
            position: relative;
        }
        .fc-nonstop {
            font-size: 0.67rem;
            color: var(--gold);
            text-transform: uppercase;
            letter-spacing: 0.14em;
            margin-top: 0.3rem;
        }
        .fc-price-col {
            text-align: right;
            border-left: 1px solid var(--border);
            padding-left: 1.25rem;
        }
        .fc-price {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.45rem;
            font-weight: 500;
            color: var(--navy);
        }
        .fc-price-sub {
            font-size: 0.73rem;
            color: var(--ink-muted);
            margin-top: 0.15rem;
        }
        .badge-tag {
            display: inline-block;
            font-size: 0.66rem;
            font-weight: 600;
            letter-spacing: 0.09em;
            text-transform: uppercase;
            padding: 0.18rem 0.55rem;
            border-radius: 2px;
            margin-top: 0.35rem;
            margin-right: 0.3rem;
        }
        .badge-festival {
            background: var(--amber-bg);
            color: var(--amber);
            border: 1px solid #F3E1A5;
        }
        .badge-confirmed {
            background: var(--forest-bg);
            color: var(--forest);
            border: 1px solid #C6DFD4;
        }
        .badge-partial {
            background: var(--amber-bg);
            color: var(--amber);
            border: 1px solid #F3E1A5;
        }
        .badge-cancelled {
            background: var(--burgundy-bg);
            color: var(--burgundy);
            border: 1px solid #F0C4C4;
        }
        .badge-neutral {
            background: var(--ivory-deep);
            color: var(--ink-muted);
            border: 1px solid var(--border);
        }

        /* Checkout Progress Ribbon */
        .step-ribbon {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 0.75rem;
            margin-bottom: 1.75rem;
        }
        .step-item {
            background: var(--paper);
            border: 1px solid var(--border);
            border-top: 2px solid var(--border);
            padding: 0.75rem 1rem;
            border-radius: 2px;
        }
        .step-item.active {
            border-top: 2px solid var(--gold);
            background: var(--gold-tint);
        }
        .step-item.done {
            border-top: 2px solid var(--navy);
        }
        .step-num {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.68rem;
            color: var(--gold);
            letter-spacing: 0.12em;
        }
        .step-label {
            font-size: 0.80rem;
            font-weight: 600;
            color: var(--navy);
            margin-top: 0.15rem;
        }

        /* Boarding Pass Confirmation Voucher */
        .boarding-pass {
            background: var(--paper);
            border: 1px solid var(--border-strong);
            border-radius: 4px;
            overflow: hidden;
            box-shadow: 0 8px 30px rgba(17, 28, 45, 0.06);
            margin-bottom: 1.5rem;
        }
        .bp-header {
            background: var(--navy);
            color: #F8F6F1;
            padding: 1.2rem 1.8rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 2px solid var(--gold);
        }
        .bp-body {
            padding: 1.8rem;
        }
        .bp-tear {
            border-top: 1px dashed var(--border-strong);
            margin: 1.25rem 0;
        }

        /* KPI Strip */
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 1rem;
            margin-bottom: 1.5rem;
        }
        .kpi-box {
            background: var(--paper);
            border: 1px solid var(--border);
            border-top: 2px solid var(--navy);
            padding: 1.15rem 1.35rem;
            border-radius: 3px;
        }
        .kpi-label {
            font-size: 0.68rem;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            color: var(--ink-muted);
            font-weight: 600;
        }
        .kpi-value {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 2rem;
            font-weight: 600;
            color: var(--navy);
            margin-top: 0.25rem;
            line-height: 1.1;
        }

        /* Aircraft Cabin Frame */
        .cabin-shell {
            background: var(--paper);
            border: 1px solid var(--border);
            border-radius: 18px 18px 4px 4px;
            padding: 1.4rem 1.6rem;
            margin-bottom: 1rem;
        }
        .cabin-legend {
            display: flex;
            gap: 1.5rem;
            align-items: center;
            font-size: 0.78rem;
            color: var(--ink-muted);
            margin-bottom: 1rem;
        }
        .swatch {
            display: inline-block;
            width: 13px;
            height: 13px;
            border-radius: 2px;
            margin-right: 0.4rem;
            vertical-align: -2px;
        }

        /* Refined Native Streamlit Controls */
        div.stButton > button {
            border-radius: 3px !important;
            font-family: 'Plus Jakarta Sans', sans-serif !important;
            font-size: 0.80rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.08em !important;
            text-transform: uppercase !important;
            padding: 0.55rem 1.15rem !important;
            border: 1px solid var(--border-strong) !important;
            background-color: var(--paper) !important;
            color: var(--navy) !important;
            transition: all 0.18s ease !important;
        }
        div.stButton > button:hover {
            border-color: var(--gold) !important;
            color: var(--gold) !important;
            background-color: var(--gold-tint) !important;
        }
        div.stButton > button[kind="primary"],
        div.stFormSubmitButton > button[kind="primary"],
        div.stFormSubmitButton > button {
            background-color: var(--navy) !important;
            color: #F8F6F1 !important;
            border: 1px solid var(--navy) !important;
            border-radius: 3px !important;
            font-size: 0.80rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.10em !important;
            text-transform: uppercase !important;
            padding: 0.6rem 1.25rem !important;
        }
        div.stButton > button[kind="primary"]:hover,
        div.stFormSubmitButton > button:hover {
            background-color: var(--navy-hover) !important;
            border-color: var(--gold-soft) !important;
            color: #FFFFFF !important;
        }
        div.stButton > button:disabled {
            background-color: #ECEAE3 !important;
            color: #A19B8F !important;
            border-color: #DFDCD2 !important;
            opacity: 0.85 !important;
        }

        /* Inputs */
        [data-baseweb="input"] > div,
        [data-baseweb="select"] > div,
        [data-baseweb="textarea"] > div {
            background-color: #FFFFFF !important;
            border: 1px solid #D8D1C5 !important;
            border-radius: 3px !important;
            color: var(--ink) !important;
        }
        [data-baseweb="input"] > div:focus-within,
        [data-baseweb="select"] > div:focus-within {
            border-color: var(--gold) !important;
            box-shadow: 0 0 0 1px rgba(166, 132, 70, 0.25) !important;
        }
        label, .stTextInput label, .stSelectbox label, .stDateInput label, .stNumberInput label {
            font-size: 0.75rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.08em !important;
            text-transform: uppercase !important;
            color: var(--ink-muted) !important;
        }

        /* Tabs */
        button[data-baseweb="tab"] {
            font-family: 'Plus Jakarta Sans', sans-serif !important;
            font-size: 0.78rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.10em !important;
            text-transform: uppercase !important;
            color: var(--ink-muted) !important;
            padding-bottom: 0.65rem !important;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            color: var(--navy) !important;
            border-bottom-color: var(--gold) !important;
        }

        /* Expander */
        details[data-testid="stExpander"] {
            background-color: var(--paper) !important;
            border: 1px solid var(--border) !important;
            border-radius: 3px !important;
        }

        @media (max-width: 900px) {
            .masthead { margin: 0 -1rem; padding: 1rem 1.25rem; }
            .fc-grid { grid-template-columns: 1fr; }
            .fc-price-col { text-align: left; border-left: none; padding-left: 0; border-top: 1px solid var(--border); padding-top: 0.85rem; }
            .kpi-grid, .step-ribbon { grid-template-columns: repeat(2, 1fr); }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# 8. SESSION STATE MANAGEMENT
# =============================================================================

def init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "view": "search",  # search | bookings | checkout | auth | admin_login | admin
        "authenticated": False,
        "username": None,
        "is_admin": False,
        "admin_id": None,
        # Search parameters & results
        "search_origin": None,
        "search_dest": None,
        "search_date": date.today() + timedelta(days=5),
        "search_passengers": 1,
        "search_cabin": "Economy",
        "search_category": "Normal",
        "search_performed": False,
        # Active checkout workflow
        "checkout_stage": 1,  # 1: Passengers | 2: Seats | 3: Payment | 4: Confirmed
        "selected_flight": None,
        "selected_pricing": None,
        "active_checkout_id": None,
        "active_checkout_record": None,
        "selected_seats_draft": [],
        "confirmed_booking": None,
        "seat_zone_idx": 0,
        # Auth recovery helper
        "recovery_user": None,
        "recovery_question": None,
        # Flash notification
        "flash_msg": None,
        "flash_kind": "info",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def set_flash(message: str, kind: str = "success") -> None:
    st.session_state["flash_msg"] = message
    st.session_state["flash_kind"] = kind


def show_flash() -> None:
    msg = st.session_state.pop("flash_msg", None)
    kind = st.session_state.get("flash_kind", "info")
    if msg:
        if kind == "success":
            st.success(msg)
        elif kind == "error":
            st.error(msg)
        elif kind == "warning":
            st.warning(msg)
        else:
            st.info(msg)


def reset_checkout_state() -> None:
    st.session_state["checkout_stage"] = 1
    st.session_state["selected_flight"] = None
    st.session_state["selected_pricing"] = None
    st.session_state["active_checkout_id"] = None
    st.session_state["active_checkout_record"] = None
    st.session_state["selected_seats_draft"] = []
    st.session_state["confirmed_booking"] = None
    st.session_state["seat_zone_idx"] = 0


def logout_session() -> None:
    st.session_state["authenticated"] = False
    st.session_state["username"] = None
    st.session_state["is_admin"] = False
    st.session_state["admin_id"] = None
    reset_checkout_state()
    st.session_state["view"] = "search"
    set_flash("You have been signed out securely.", "info")


# =============================================================================
# 9. MASTHEAD & NAVIGATION BAR
# =============================================================================

def render_masthead_and_nav() -> None:
    if st.session_state["is_admin"]:
        user_html = (
            f"Signed in as <strong>{esc(st.session_state['admin_id'])}</strong>"
            f"<span class='role-pill-admin'>Operations Admin</span>"
        )
    elif st.session_state["authenticated"]:
        user_html = f"Member &nbsp;·&nbsp; <strong>{esc(st.session_state['username'])}</strong>"
    else:
        user_html = "Guest Explorer &nbsp;·&nbsp; Sign in to reserve"

    st.markdown(
        f"""
        <div class="masthead">
            <div class="brand-mark">
                <span class="brand-title">AURELIA AIRWAYS</span>
                <span class="brand-sub">Flagship Aviation · Est. 1998</span>
            </div>
            <div class="masthead-user">{user_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

    # Clean horizontal navigation strip
    if st.session_state["is_admin"]:
        cols = st.columns([1.4, 1.4, 4.2, 1.3])
        with cols[0]:
            if st.button("Operations Console", key="nav_admin_home", use_container_width=True, type="primary" if st.session_state["view"] == "admin" else "secondary"):
                st.session_state["view"] = "admin"
                st.rerun()
        with cols[1]:
            if st.button("Public Timetable", key="nav_admin_search", use_container_width=True, type="primary" if st.session_state["view"] == "search" else "secondary"):
                st.session_state["view"] = "search"
                st.rerun()
        with cols[3]:
            if st.button("Sign Out", key="nav_admin_logout", use_container_width=True):
                logout_session()
                st.rerun()
    elif st.session_state["authenticated"]:
        cols = st.columns([1.3, 1.3, 1.5, 3.0, 1.2])
        with cols[0]:
            if st.button("Book a Flight", key="nav_book", use_container_width=True, type="primary" if st.session_state["view"] == "search" else "secondary"):
                st.session_state["view"] = "search"
                st.rerun()
        with cols[1]:
            if st.button("My Journeys", key="nav_journeys", use_container_width=True, type="primary" if st.session_state["view"] == "bookings" else "secondary"):
                st.session_state["view"] = "bookings"
                st.rerun()
        with cols[2]:
            if st.session_state["selected_flight"] is not None:
                if st.button("Resume Checkout", key="nav_checkout", use_container_width=True, type="primary" if st.session_state["view"] == "checkout" else "secondary"):
                    st.session_state["view"] = "checkout"
                    st.rerun()
        with cols[4]:
            if st.button("Sign Out", key="nav_logout", use_container_width=True):
                logout_session()
                st.rerun()
    else:
        cols = st.columns([1.3, 4.1, 1.3, 1.3])
        with cols[0]:
            if st.button("Flight Search", key="nav_guest_search", use_container_width=True, type="primary" if st.session_state["view"] == "search" else "secondary"):
                st.session_state["view"] = "search"
                st.rerun()
        with cols[2]:
            if st.button("Member Sign In", key="nav_guest_auth", use_container_width=True, type="primary" if st.session_state["view"] == "auth" else "secondary"):
                st.session_state["view"] = "auth"
                st.rerun()
        with cols[3]:
            if st.button("Staff Portal", key="nav_staff", use_container_width=True, type="primary" if st.session_state["view"] == "admin_login" else "secondary"):
                st.session_state["view"] = "admin_login"
                st.rerun()

    st.markdown("<div class='nav-divider'></div>", unsafe_allow_html=True)


# =============================================================================
# 10. VIEW: PASSENGER AUTHENTICATION & PASSWORD RECOVERY
# =============================================================================

def render_auth_view() -> None:
    st.markdown(
        """
        <div class="eyebrow">Member Access</div>
        <h1 style="margin-top:0; font-size:2.2rem;">Your Private Reservation Desk</h1>
        <p style="color:#5C6370; max-width:620px; margin-bottom:1.5rem;">
            Sign in to reserve flights, choose your cabin seating, view electronic boarding passes,
            or manage partial ticket cancellations.
        </p>
        """,
        unsafe_allow_html=True,
    )

    col_main, col_side = st.columns([1.45, 1.0], gap="large")

    with col_main:
        tab_login, tab_signup, tab_reset = st.tabs(["Sign In", "Create Account", "Recover Password"])

        # --- SIGN IN ---
        with tab_login:
            st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
            with st.form("passenger_login_form", clear_on_submit=False):
                u_in = st.text_input("Username", placeholder="Enter your member username")
                p_in = st.text_input("Password", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("Sign In to Account", use_container_width=True)

            if submitted:
                ok, msg = auth_login(u_in, p_in)
                if ok:
                    st.session_state["authenticated"] = True
                    st.session_state["username"] = u_in.strip()
                    st.session_state["is_admin"] = False
                    st.session_state["admin_id"] = None
                    # If the user had already selected a flight before signing in, take them straight to checkout
                    if st.session_state.get("selected_flight"):
                        st.session_state["view"] = "checkout"
                    else:
                        st.session_state["view"] = "search"
                    set_flash(msg, "success")
                    st.rerun()
                else:
                    st.error(msg)

        # --- CREATE ACCOUNT ---
        with tab_signup:
            st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
            with st.form("passenger_signup_form", clear_on_submit=False):
                new_user = st.text_input("Choose Username", placeholder="e.g., ananya.kapoor")
                c1, c2 = st.columns(2)
                with c1:
                    new_pw = st.text_input(
                        "Password",
                        type="password",
                        placeholder="Min. 8 chars, 1 uppercase, 1 symbol",
                    )
                with c2:
                    confirm_pw = st.text_input(
                        "Confirm Password",
                        type="password",
                        placeholder="Re-enter password",
                    )
                sec_q = st.selectbox(
                    "Security Question (for password recovery)",
                    [
                        "What city were you born in?",
                        "What was the name of your first school?",
                        "What is your mother's maiden name?",
                        "What is your favourite travel destination?",
                    ],
                )
                sec_a = st.text_input("Security Answer", placeholder="Your confidential answer")
                reg_submit = st.form_submit_button("Register Member Account", use_container_width=True)

            if reg_submit:
                ok, msg = auth_signup(new_user, new_pw, confirm_pw, sec_q, sec_a)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

        # --- FORGOT PASSWORD ---
        with tab_reset:
            st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
            with st.form("lookup_question_form"):
                rec_user = st.text_input(
                    "Account Username",
                    value=st.session_state.get("recovery_user") or "",
                    placeholder="Enter username to retrieve security question",
                )
                find_q = st.form_submit_button("Retrieve Security Question", use_container_width=True)

            if find_q:
                ok, result = auth_get_security_question(rec_user)
                if ok:
                    st.session_state["recovery_user"] = rec_user.strip()
                    st.session_state["recovery_question"] = result
                else:
                    st.session_state["recovery_user"] = None
                    st.session_state["recovery_question"] = None
                    st.error(result)

            if st.session_state.get("recovery_question"):
                st.markdown(
                    f"""
                    <div class="lux-card" style="background:#FBF7EE; border-color:#E2CFA5; margin-top:0.75rem;">
                        <div class="eyebrow">Security Verification · {esc(st.session_state['recovery_user'])}</div>
                        <div style="font-size:0.96rem; color:#111C2D; font-weight:500;">
                            {esc(st.session_state['recovery_question'])}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.form("reset_pw_form"):
                    ans = st.text_input("Your Security Answer", placeholder="Enter your answer")
                    r1, r2 = st.columns(2)
                    with r1:
                        npw = st.text_input("New Password", type="password", placeholder="Min. 8 chars, 1 uppercase, 1 symbol")
                    with r2:
                        cpw = st.text_input("Confirm New Password", type="password")
                    do_reset = st.form_submit_button("Reset Password", use_container_width=True)

                if do_reset:
                    ok, msg = auth_reset_password(
                        st.session_state["recovery_user"], ans, npw, cpw
                    )
                    if ok:
                        st.session_state["recovery_user"] = None
                        st.session_state["recovery_question"] = None
                        st.success(msg)
                    else:
                        st.error(msg)

    with col_side:
        st.markdown(
            """
            <div class="lux-card" style="margin-top:2.75rem;">
                <div class="eyebrow">Account Security & Privacy</div>
                <h3 style="margin-top:0.2rem; font-size:1.45rem;">Protected at Every Step</h3>
                <p style="font-size:0.86rem; color:#5C6370; line-height:1.65;">
                    Passwords and recovery answers are hashed with salted SHA-256 cryptography prior to storage.
                    Every itinerary, seat assignment, and payment receipt is strictly scoped to your member profile.
                </p>
                <div style="border-top:1px solid #E5DFD3; margin:1.1rem 0;"></div>
                <div style="font-size:0.80rem; color:#5C6370; line-height:1.7;">
                    <strong style="color:#111C2D;">Member Privileges</strong><br/>
                    &bull;&nbsp; Real-time dynamic &amp; festive fare transparency<br/>
                    &bull;&nbsp; Visual cabin seat selection before settlement<br/>
                    &bull;&nbsp; Partial ticket cancellation with instant mock refund calculation<br/>
                    &bull;&nbsp; Multi-date itinerary archive
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# =============================================================================
# 11. VIEW: EPHEMERAL ADMIN LOGIN
# =============================================================================

def render_admin_login_view() -> None:
    _, center, _ = st.columns([1, 1.35, 1])
    with center:
        st.markdown(
            """
            <div class="lux-card" style="border-top:3px solid #111C2D; margin-top:1.5rem;">
                <div class="eyebrow">Restricted Operations Access</div>
                <h2 style="margin-top:0.15rem; font-size:2rem;">Airline Operations Portal</h2>
                <p style="font-size:0.85rem; color:#5C6370; line-height:1.6; margin-bottom:1.25rem;">
                    Administrative credentials are generated dynamically in memory on each server boot
                    and output exclusively to the backend server console. Passenger accounts cannot
                    access this interface.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("admin_auth_form"):
            adm_id = st.text_input("Ephemeral Admin ID", placeholder="ADM-XXXXXXXX")
            adm_pw = st.text_input("Ephemeral Admin Password", type="password", placeholder="Enter server-generated password")
            submit_adm = st.form_submit_button("Verify & Enter Operations Console", use_container_width=True)

        if submit_adm:
            if verify_admin_credentials(adm_id, adm_pw):
                st.session_state["authenticated"] = True
                st.session_state["username"] = None
                st.session_state["is_admin"] = True
                st.session_state["admin_id"] = adm_id.strip().upper()
                st.session_state["view"] = "admin"
                set_flash("Operations session verified.", "success")
                st.rerun()
            else:
                st.error("Invalid administrative credentials. Check the server terminal for the active boot credentials.")


# =============================================================================
# 12. VIEW: FLIGHT SEARCH & DYNAMIC FARE TIMETABLE
# =============================================================================

def render_search_view() -> None:
    flights = load_flights()
    festivals = load_festivals()

    origins = sorted({f["origin"] for f in flights if f.get("origin")})
    destinations = sorted({f["destination"] for f in flights if f.get("destination")})

    # Editorial Hero
    st.markdown(
        """
        <div class="hero-band">
            <div class="eyebrow" style="color:#C5A059;">Daily Scheduled Departures</div>
            <h1 class="hero-heading">Quiet Luxury Across Every Horizon.</h1>
            <p class="hero-copy">
                Explore daily scheduled flights with transparent dynamic fares, live cabin seat selection,
                and flexible partial ticket cancellation.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Search Console
    st.markdown("<div class='eyebrow'>Search Daily Timetable</div>", unsafe_allow_html=True)
    with st.container():
        with st.form("flight_search_form"):
            r1 = st.columns([1.3, 1.3, 1.15, 0.9, 1.0, 1.1])
            with r1[0]:
                default_o_idx = origins.index(st.session_state["search_origin"]) if st.session_state["search_origin"] in origins else 0
                sel_origin = st.selectbox("From", origins, index=default_o_idx)
            with r1[1]:
                default_d = st.session_state["search_dest"]
                if default_d not in destinations or default_d == sel_origin:
                    alt = next((c for c in destinations if c != sel_origin), destinations[0])
                    default_d_idx = destinations.index(alt)
                else:
                    default_d_idx = destinations.index(default_d)
                sel_dest = st.selectbox("To", destinations, index=default_d_idx)
            with r1[2]:
                sel_date = st.date_input(
                    "Departure Date",
                    value=st.session_state["search_date"],
                    min_value=date.today(),
                    max_value=date.today() + timedelta(days=365),
                )
            with r1[3]:
                sel_pax = st.number_input(
                    "Travellers",
                    min_value=1,
                    max_value=MAX_PASSENGERS,
                    value=int(st.session_state["search_passengers"]),
                    step=1,
                )
            with r1[4]:
                sel_cabin = st.selectbox(
                    "Cabin",
                    ["Economy", "Business"],
                    index=0 if st.session_state["search_cabin"] == "Economy" else 1,
                )
            with r1[5]:
                cats = ["Normal", "Student", "Senior Citizen"]
                cat_idx = cats.index(st.session_state["search_category"]) if st.session_state["search_category"] in cats else 0
                sel_cat = st.selectbox("Passenger Type", cats, index=cat_idx)

            submit_search = st.form_submit_button("Search Available Flights", use_container_width=True)

        if submit_search:
            if normalize_str(sel_origin) == normalize_str(sel_dest):
                st.warning("Origin and destination cities must be different.")
            else:
                st.session_state["search_origin"] = sel_origin
                st.session_state["search_dest"] = sel_dest
                st.session_state["search_date"] = sel_date
                st.session_state["search_passengers"] = int(sel_pax)
                st.session_state["search_cabin"] = sel_cabin
                st.session_state["search_category"] = sel_cat
                st.session_state["search_performed"] = True

    # Quick Upcoming Festival Notice
    chosen_date_obj: date = st.session_state["search_date"]
    chosen_date_str = chosen_date_obj.isoformat()
    if chosen_date_str in festivals:
        st.markdown(
            f"""
            <div style="background:#FEF9E7; border:1px solid #F3E1A5; border-left:3px solid #A68446;
                        padding:0.75rem 1.15rem; border-radius:3px; margin:0.75rem 0 1.25rem 0;
                        font-size:0.84rem; color:#854D0E;">
                <strong>Festive Travel Advisory</strong> &nbsp;·&nbsp;
                {chosen_date_obj.strftime('%d %B %Y')} coincides with <strong>{esc(festivals[chosen_date_str])}</strong>.
                Peak-season dynamic pricing is reflected in the fares displayed below.
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Display Flight Results
    if st.session_state["search_performed"]:
        s_origin = st.session_state["search_origin"]
        s_dest = st.session_state["search_dest"]
        s_pax = int(st.session_state["search_passengers"])
        s_cabin = st.session_state["search_cabin"]
        s_cat = st.session_state["search_category"]

        matched = [
            f for f in flights
            if normalize_str(f["origin"]) == normalize_str(s_origin)
            and normalize_str(f["destination"]) == normalize_str(s_dest)
        ]

        # Enrich with seat availability & dynamic pricing
        enriched: List[Tuple[Dict[str, Any], Dict[str, Any], int]] = []
        avail_key = "available_seats_business" if normalize_str(s_cabin) == "business" else "available_seats_economy"

        for f in matched:
            seat_info = ensure_seat_entry(f, chosen_date_str)
            seats_left = int(seat_info.get(avail_key, 0))
            if seats_left >= s_pax:
                pricing = compute_dynamic_pricing(f, chosen_date_obj, s_cabin, s_cat, s_pax, festivals)
                enriched.append((f, pricing, seats_left))

        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        hdr_l, hdr_r = st.columns([2.2, 1.0])
        with hdr_l:
            st.markdown(
                f"""
                <div class="eyebrow">
                    {esc(city_to_iata(s_origin))} &rarr; {esc(city_to_iata(s_dest))} &nbsp;·&nbsp;
                    {chosen_date_obj.strftime('%A, %d %B %Y')} &nbsp;·&nbsp;
                    {s_pax} {esc(s_cat)} · {esc(s_cabin)}
                </div>
                <h2 style="margin-top:0; font-size:1.85rem;">
                    {len(enriched)} Available Departure{'s' if len(enriched) != 1 else ''}
                </h2>
                """,
                unsafe_allow_html=True,
            )
        with hdr_r:
            sort_choice = st.selectbox(
                "Sort Departures",
                ["Lowest Fare", "Earliest Departure", "Most Seats Available"],
                key="flight_sort_select",
            )

        if sort_choice == "Lowest Fare":
            enriched.sort(key=lambda x: x[1]["total_fare"])
        elif sort_choice == "Earliest Departure":
            enriched.sort(key=lambda x: x[0]["departure_time"])
        else:
            enriched.sort(key=lambda x: x[2], reverse=True)

        if not enriched:
            st.markdown(
                """
                <div class="lux-card" style="text-align:center; padding:2.5rem;">
                    <div class="eyebrow">No Direct Departures Found</div>
                    <h3 style="margin-top:0.2rem;">No matching flights satisfy your criteria</h3>
                    <p style="color:#5C6370; font-size:0.88rem; max-width:460px; margin:0.5rem auto 0;">
                        Try selecting an alternate route, reducing the passenger count, or switching cabin class.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            return

        for f, pricing, seats_left in enriched:
            fest_badge = (
                f"<span class='badge-tag badge-festival'>Festive · {esc(pricing['festival_name'])}</span>"
                if pricing["festival_name"]
                else ""
            )
            seat_urgency = (
                f"<span class='badge-tag badge-cancelled'>Only {seats_left} left</span>"
                if seats_left <= 6
                else f"<span class='badge-tag badge-neutral'>{seats_left} {esc(s_cabin)} seats open</span>"
            )

            card_col, action_col = st.columns([4.4, 1.15], gap="medium")
            with card_col:
                st.markdown(
                    f"""
                    <div class="flight-card">
                        <div class="fc-grid">
                            <div>
                                <div class="fc-airline">{esc(f['airline'])}</div>
                                <div class="fc-meta mono-code">{esc(f['flight_id'])} &nbsp;·&nbsp; {esc(f['aircraft'])}</div>
                                <div style="margin-top:0.35rem;">{seat_urgency}{fest_badge}</div>
                            </div>
                            <div class="fc-route">
                                <div>
                                    <div class="fc-time">{esc(f['departure_time'])}</div>
                                    <div class="fc-city">{esc(city_to_iata(f['origin']))} · {esc(f['origin'])}</div>
                                </div>
                                <div class="fc-line-wrap">
                                    <div class="fc-duration">{esc(f['duration'])}</div>
                                    <div class="fc-line"></div>
                                    <div class="fc-nonstop">Non-Stop Daily</div>
                                </div>
                                <div style="text-align:right;">
                                    <div class="fc-time">{esc(f['arrival_time'])}</div>
                                    <div class="fc-city">{esc(city_to_iata(f['destination']))} · {esc(f['destination'])}</div>
                                </div>
                            </div>
                            <div class="fc-price-col">
                                <div class="fc-price">{format_inr(pricing['total_fare'])}</div>
                                <div class="fc-price-sub">
                                    {format_inr(pricing['per_person'])} / traveller · {esc(s_cabin)}
                                </div>
                                <div class="fc-price-sub" style="font-size:0.68rem; color:#A68446;">
                                    {esc(pricing['proximity_label'])}
                                </div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with action_col:
                st.markdown("<div style='height:1.15rem;'></div>", unsafe_allow_html=True)
                if st.button(
                    "Select Flight",
                    key=f"select_btn_{f['flight_id']}_{chosen_date_str}",
                    type="primary",
                    use_container_width=True,
                ):
                    if st.session_state["is_admin"]:
                        st.warning("Sign out of the Operations Admin account and sign in as a passenger to book tickets.")
                    else:
                        reset_checkout_state()
                        st.session_state["selected_flight"] = f
                        st.session_state["selected_pricing"] = pricing
                        if st.session_state["authenticated"]:
                            st.session_state["view"] = "checkout"
                        else:
                            set_flash("Please sign in or register an account to complete your reservation.", "info")
                            st.session_state["view"] = "auth"
                        st.rerun()

                with st.popover("Fare Breakdown", use_container_width=True):
                    st.markdown(f"**{f['flight_id']} · {s_cabin} Fare Summary**")
                    st.markdown(f"- Base Fare: `{format_inr(pricing['base_price'])}`")
                    st.markdown(f"- Cabin Adjusted: `{format_inr(pricing['cabin_fare'])}`")
                    st.markdown(f"- Booking Window ({pricing['days_until']}d prior): `{pricing['proximity_label']}`")
                    st.markdown(f"- Passenger Category: `{pricing['category_label']}`")
                    if pricing["festival_name"]:
                        st.markdown(f"- Festive Surge: `{pricing['festival_name']}`")
                    st.markdown("---")
                    st.markdown(f"**Per Traveller:** `{format_inr(pricing['per_person'])}`")
                    st.markdown(f"**Total ({s_pax} pax):** `{format_inr(pricing['total_fare'])}`")
    else:
        # Subtle curated routes preview before search
        sample_routes = []
        seen_pairs = set()
        for f in flights:
            pair = (f["origin"], f["destination"])
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                sample_routes.append(f)
            if len(sample_routes) == 3:
                break

        if sample_routes:
            st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)
            st.markdown("<div class='eyebrow'>Featured Daily Corridors</div>", unsafe_allow_html=True)
            rc = st.columns(len(sample_routes))
            for col, rf in zip(rc, sample_routes):
                with col:
                    st.markdown(
                        f"""
                        <div class="lux-card" style="padding:1.25rem 1.4rem;">
                            <div class="eyebrow">{esc(rf['airline'])} · {esc(rf['flight_id'])}</div>
                            <div style="font-family:'Cormorant Garamond',serif; font-size:1.55rem; color:#111C2D; font-weight:600;">
                                {esc(rf['origin'])} &mdash; {esc(rf['destination'])}
                            </div>
                            <div style="font-size:0.80rem; color:#5C6370; margin-top:0.35rem;">
                                Departs <span class="mono-code">{esc(rf['departure_time'])}</span> &nbsp;·&nbsp;
                                {esc(rf['duration'])} &nbsp;·&nbsp; From <strong>{format_inr(rf['base_price'])}</strong>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )


# =============================================================================
# 13. VIEW: PASSENGER DETAILS, VISUAL SEAT MAP & MOCK PAYMENT
# =============================================================================

def render_step_ribbon(active_stage: int) -> None:
    steps = [
        (1, "01", "Traveller Manifest"),
        (2, "02", "Cabin Seat Selection"),
        (3, "03", "Review & Settlement"),
        (4, "04", "Electronic Ticket"),
    ]
    blocks = []
    for num, code, label in steps:
        cls = "active" if num == active_stage else ("done" if num < active_stage else "")
        blocks.append(
            f"<div class='step-item {cls}'><div class='step-num'>STEP {code}</div><div class='step-label'>{label}</div></div>"
        )
    st.markdown(f"<div class='step-ribbon'>{''.join(blocks)}</div>", unsafe_allow_html=True)


def render_checkout_view() -> None:
    if not st.session_state["authenticated"] or st.session_state["is_admin"]:
        st.session_state["view"] = "auth"
        st.rerun()
        return

    flight = st.session_state.get("selected_flight")
    pricing = st.session_state.get("selected_pricing")
    if not flight or not pricing:
        st.info("Select a flight from the timetable to begin a reservation.")
        if st.button("Return to Flight Search", type="primary"):
            st.session_state["view"] = "search"
            st.rerun()
        return

    stage = int(st.session_state.get("checkout_stage", 1))
    dep_date: date = st.session_state["search_date"]
    dep_date_str = dep_date.isoformat()
    pax_count = int(st.session_state["search_passengers"])
    cabin = st.session_state["search_cabin"]
    category = st.session_state["search_category"]

    render_step_ribbon(stage)

    # Persistent Selected Flight Summary Ribbon
    if stage < 4:
        st.markdown(
            f"""
            <div class="lux-card" style="padding:1.05rem 1.5rem; border-left:3px solid #A68446; background:#FBF9F4;">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem;">
                    <div>
                        <div class="eyebrow">{esc(flight['airline'])} · {esc(flight['flight_id'])} · {esc(cabin)} Class</div>
                        <div style="font-family:'Cormorant Garamond',serif; font-size:1.55rem; color:#111C2D; font-weight:600;">
                            {esc(flight['origin'])} ({esc(city_to_iata(flight['origin']))})
                            &rarr;
                            {esc(flight['destination'])} ({esc(city_to_iata(flight['destination']))})
                        </div>
                        <div style="font-size:0.80rem; color:#5C6370;">
                            {dep_date.strftime('%A, %d %B %Y')} &nbsp;·&nbsp;
                            <span class="mono-code">{esc(flight['departure_time'])} — {esc(flight['arrival_time'])}</span> &nbsp;·&nbsp;
                            {pax_count} {esc(category)} Traveller{'s' if pax_count > 1 else ''}
                        </div>
                    </div>
                    <div style="text-align:right;">
                        <div class="eyebrow" style="margin-bottom:0.1rem;">Total Payable</div>
                        <div class="mono-code" style="font-size:1.6rem; color:#111C2D; font-weight:600;">
                            {format_inr(pricing['total_fare'])}
                        </div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # -------------------------------------------------------------------------
    # STAGE 1: TRAVELLER DETAILS
    # -------------------------------------------------------------------------
    if stage == 1:
        st.markdown(
            """
            <div class="eyebrow">Step 01 · Manifest Entry</div>
            <h2 style="margin-top:0;">Enter Passenger Details</h2>
            <p style="color:#5C6370; font-size:0.88rem; margin-bottom:1.25rem;">
                Provide the full name (matching government identification), age, and gender for each traveller.
            </p>
            """,
            unsafe_allow_html=True,
        )

        with st.form("traveller_manifest_form"):
            entered_passengers: List[Dict[str, Any]] = []
            for idx in range(pax_count):
                st.markdown(
                    f"<div style='font-size:0.76rem; font-weight:700; letter-spacing:0.14em; text-transform:uppercase; color:#A68446; margin-top:0.65rem; margin-bottom:0.3rem;'>Passenger {idx + 1}</div>",
                    unsafe_allow_html=True,
                )
                c1, c2, c3 = st.columns([2.2, 0.85, 1.15])
                with c1:
                    p_name = st.text_input(
                        "Full Name",
                        key=f"pax_name_{idx}",
                        placeholder="e.g., Siddharth Mehta",
                    )
                with c2:
                    p_age = st.number_input(
                        "Age",
                        min_value=0,
                        max_value=120,
                        value=28,
                        step=1,
                        key=f"pax_age_{idx}",
                    )
                with c3:
                    p_gender = st.selectbox(
                        "Gender",
                        ["Male", "Female", "Other", "Prefer not to say"],
                        key=f"pax_gender_{idx}",
                    )
                entered_passengers.append(
                    {"name": p_name.strip(), "age": int(p_age), "gender": p_gender}
                )

            st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
            btn_cols = st.columns([1.2, 2.5, 1.5])
            with btn_cols[2]:
                save_pax = st.form_submit_button("Continue to Seat Selection", use_container_width=True)

        if st.button("Back to Flight Search", key="back_to_search_from_s1"):
            reset_checkout_state()
            st.session_state["view"] = "search"
            st.rerun()

        if save_pax:
            errors = []
            for idx, p in enumerate(entered_passengers, start=1):
                if len(p["name"]) < 2:
                    errors.append(f"Passenger {idx}: please enter a valid full name (at least 2 characters).")
            if errors:
                for e in errors:
                    st.error(e)
            else:
                checkout_rec = create_checkout_record(
                    username=st.session_state["username"],
                    flight=flight,
                    dep_date_str=dep_date_str,
                    seat_type=cabin,
                    passenger_category=category,
                    passengers=entered_passengers,
                    total_fare=pricing["total_fare"],
                )
                st.session_state["active_checkout_id"] = checkout_rec["checkout_id"]
                st.session_state["active_checkout_record"] = checkout_rec
                st.session_state["selected_seats_draft"] = []
                st.session_state["checkout_stage"] = 2
                st.rerun()

    # -------------------------------------------------------------------------
    # STAGE 2: INTERACTIVE CABIN SEAT MAP
    # -------------------------------------------------------------------------
    elif stage == 2:
        checkout_id = st.session_state["active_checkout_id"]
        checkout_rec = st.session_state["active_checkout_record"]
        seat_info = ensure_seat_entry(flight, dep_date_str)

        is_biz = normalize_str(cabin) == "business"
        avail_key = "available_seats_business" if is_biz else "available_seats_economy"
        booked_key = "booked_seats_business" if is_biz else "booked_seats_economy"

        booked_seats = {int(s) for s in seat_info.get(booked_key, [])}
        avail_count = int(seat_info.get(avail_key, 0))
        total_cabin_seats = max(avail_count + len(booked_seats), int(flight.get("business_seats" if is_biz else "economy_seats", 40)))

        selected_draft: List[int] = list(st.session_state.get("selected_seats_draft", []))

        st.markdown(
            f"""
            <div class="eyebrow">Step 02 · Interactive Seat Map · Checkout <span class="mono-code">{esc(checkout_id)}</span></div>
            <h2 style="margin-top:0;">Select Your {esc(cabin)} Cabin Seats</h2>
            <p style="color:#5C6370; font-size:0.88rem; margin-bottom:1rem;">
                Select exactly <strong>{pax_count}</strong> seat{'s' if pax_count > 1 else ''}.
                Currently selected: <strong class="mono-code">{len(selected_draft)} / {pax_count}</strong>.
            </p>
            """,
            unsafe_allow_html=True,
        )

        map_col, summary_col = st.columns([2.25, 1.05], gap="large")

        with map_col:
            seats_per_row = 4 if is_biz else 6
            rows_per_zone = 8
            seats_per_zone = seats_per_row * rows_per_zone
            num_zones = max(1, (total_cabin_seats + seats_per_zone - 1) // seats_per_zone)

            zone_labels = []
            for z in range(num_zones):
                s_start = z * seats_per_zone + 1
                s_end = min(total_cabin_seats, (z + 1) * seats_per_zone)
                section_name = "Forward" if z == 0 else ("Aft" if z == num_zones - 1 else f"Mid Section {z}")
                zone_labels.append(f"{section_name} (Seats {s_start}–{s_end})")

            if num_zones > 1:
                chosen_zone_label = st.radio(
                    "Cabin Section",
                    zone_labels,
                    index=min(st.session_state.get("seat_zone_idx", 0), num_zones - 1),
                    horizontal=True,
                    key="seat_zone_radio",
                )
                zone_idx = zone_labels.index(chosen_zone_label)
                st.session_state["seat_zone_idx"] = zone_idx
            else:
                zone_idx = 0

            st.markdown(
                """
                <div class="cabin-legend">
                    <span><span class="swatch" style="background:#FFFFFF; border:1px solid #CFC6B4;"></span>Available</span>
                    <span><span class="swatch" style="background:#111C2D; border:1px solid #A68446;"></span>Selected by You</span>
                    <span><span class="swatch" style="background:#ECEAE3; border:1px solid #DFDCD2;"></span>Occupied</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            # Column letter guide
            if is_biz:
                hdr_cols = st.columns([0.5, 1, 1, 0.45, 1, 1])
                hdr_texts = ["ROW", "A · WND", "B · ASL", "", "C · ASL", "D · WND"]
            else:
                hdr_cols = st.columns([0.55, 1, 1, 1, 0.4, 1, 1, 1])
                hdr_texts = ["ROW", "A", "B", "C", "", "D", "E", "F"]

            for c, txt in zip(hdr_cols, hdr_texts):
                c.markdown(
                    f"<div style='text-align:center; font-size:0.68rem; font-weight:700; letter-spacing:0.12em; color:#78716C; margin-bottom:0.35rem;'>{txt}</div>",
                    unsafe_allow_html=True,
                )

            start_seat = zone_idx * seats_per_zone + 1
            end_seat = min(total_cabin_seats, (zone_idx + 1) * seats_per_zone)

            seat_cursor = start_seat
            while seat_cursor <= end_seat:
                row_num = ((seat_cursor - 1) // seats_per_row) + 1
                if is_biz:
                    row_cols = st.columns([0.5, 1, 1, 0.45, 1, 1])
                    slot_positions = [1, 2, 4, 5]
                else:
                    row_cols = st.columns([0.55, 1, 1, 1, 0.4, 1, 1, 1])
                    slot_positions = [1, 2, 3, 5, 6, 7]

                row_cols[0].markdown(
                    f"<div class='mono-code' style='text-align:center; padding-top:0.55rem; font-size:0.78rem; color:#78716C;'>{row_num:02d}</div>",
                    unsafe_allow_html=True,
                )

                for pos in slot_positions:
                    if seat_cursor > end_seat:
                        break
                    s_num = seat_cursor
                    seat_cursor += 1
                    is_booked = s_num in booked_seats
                    is_selected = s_num in selected_draft

                    with row_cols[pos]:
                        if is_booked:
                            st.button(
                                f"× {s_num}",
                                key=f"seat_occ_{s_num}",
                                disabled=True,
                                use_container_width=True,
                            )
                        else:
                            label = f"✓ {s_num}" if is_selected else f"{s_num}"
                            if st.button(
                                label,
                                key=f"seat_btn_{s_num}",
                                type="primary" if is_selected else "secondary",
                                use_container_width=True,
                            ):
                                if is_selected:
                                    selected_draft.remove(s_num)
                                else:
                                    if len(selected_draft) >= pax_count:
                                        selected_draft.pop(0)
                                    selected_draft.append(s_num)
                                st.session_state["selected_seats_draft"] = sorted(selected_draft)
                                st.rerun()

        with summary_col:
            passengers = checkout_rec.get("passengers", [])
            rows_html = []
            for idx, p in enumerate(passengers):
                assigned = f"Seat {selected_draft[idx]}" if idx < len(selected_draft) else "Unassigned"
                badge_cls = "badge-confirmed" if idx < len(selected_draft) else "badge-neutral"
                rows_html.append(
                    f"""
                    <div style="display:flex; justify-content:space-between; align-items:center;
                                padding:0.6rem 0; border-bottom:1px solid #EFECE4;">
                        <div>
                            <div style="font-size:0.86rem; font-weight:600; color:#111C2D;">{esc(p['name'])}</div>
                            <div style="font-size:0.72rem; color:#5C6370;">{esc(p['gender'])}, {p['age']} yrs</div>
                        </div>
                        <span class="badge-tag {badge_cls} mono-code">{assigned}</span>
                    </div>
                    """
                )

            st.markdown(
                f"""
                <div class="lux-card">
                    <div class="eyebrow">Seat Assignments</div>
                    <h3 style="margin-top:0.1rem; font-size:1.35rem;">{esc(cabin)} Cabin</h3>
                    {''.join(rows_html)}
                </div>
                """,
                unsafe_allow_html=True,
            )

            # Quick auto-assign convenience button
            if st.button("Auto-Assign Adjacent Seats", key="auto_assign_seats", use_container_width=True):
                available_list = [s for s in range(1, total_cabin_seats + 1) if s not in booked_seats]
                if len(available_list) >= pax_count:
                    st.session_state["selected_seats_draft"] = available_list[:pax_count]
                    st.rerun()
                else:
                    st.error("Not enough seats available in this cabin.")

            st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
            can_proceed = len(selected_draft) == pax_count
            if st.button(
                "Proceed to Settlement",
                key="confirm_seats_btn",
                type="primary",
                disabled=not can_proceed,
                use_container_width=True,
            ):
                ok, msg, updated_rec = save_checkout_seats(
                    st.session_state["username"], checkout_id, selected_draft
                )
                if ok and updated_rec:
                    st.session_state["active_checkout_record"] = updated_rec
                    st.session_state["checkout_stage"] = 3
                    st.rerun()
                else:
                    st.error(msg)

            if st.button("Edit Passenger Details", key="back_to_s1", use_container_width=True):
                st.session_state["checkout_stage"] = 1
                st.rerun()

    # -------------------------------------------------------------------------
    # STAGE 3: REVIEW & MOCK PAYMENT SETTLEMENT
    # -------------------------------------------------------------------------
    elif stage == 3:
        checkout_id = st.session_state["active_checkout_id"]
        checkout_rec = st.session_state["active_checkout_record"]
        passengers = checkout_rec.get("passengers", [])
        seats = checkout_rec.get("seat_numbers", [])

        st.markdown(
            f"""
            <div class="eyebrow">Step 03 · Final Review &amp; Mock Settlement · <span class="mono-code">{esc(checkout_id)}</span></div>
            <h2 style="margin-top:0;">Complete Your Reservation</h2>
            """,
            unsafe_allow_html=True,
        )

        left_col, right_col = st.columns([1.25, 1.1], gap="large")

        with left_col:
            pax_rows = "".join(
                f"""
                <tr>
                    <td style="padding:0.55rem 0; border-bottom:1px solid #EFECE4; font-weight:600; color:#111C2D;">{esc(p['name'])}</td>
                    <td style="padding:0.55rem 0; border-bottom:1px solid #EFECE4; color:#5C6370;">{esc(p['gender'])}, {p['age']}</td>
                    <td style="padding:0.55rem 0; border-bottom:1px solid #EFECE4; text-align:right;" class="mono-code">Seat {seats[i] if i < len(seats) else '-'}</td>
                </tr>
                """
                for i, p in enumerate(passengers)
            )
            st.markdown(
                f"""
                <div class="lux-card">
                    <div class="eyebrow">Itinerary Summary</div>
                    <h3 style="margin-top:0.1rem; font-size:1.45rem;">
                        {esc(flight['origin'])} &rarr; {esc(flight['destination'])}
                    </h3>
                    <div style="font-size:0.84rem; color:#5C6370; margin-bottom:1rem;">
                        {esc(flight['airline'])} · <span class="mono-code">{esc(flight['flight_id'])}</span> &nbsp;|&nbsp;
                        {dep_date.strftime('%d %b %Y')} &nbsp;|&nbsp; {esc(cabin)} Class
                    </div>
                    <table style="width:100%; border-collapse:collapse; font-size:0.85rem;">
                        <thead>
                            <tr style="font-size:0.70rem; text-transform:uppercase; letter-spacing:0.12em; color:#78716C; border-bottom:1px solid #D8D1C5;">
                                <th style="text-align:left; padding-bottom:0.45rem;">Traveller</th>
                                <th style="text-align:left; padding-bottom:0.45rem;">Details</th>
                                <th style="text-align:right; padding-bottom:0.45rem;">Assigned Seat</th>
                            </tr>
                        </thead>
                        <tbody>{pax_rows}</tbody>
                    </table>
                    <div style="display:flex; justify-content:space-between; align-items:baseline; margin-top:1.15rem; padding-top:0.85rem; border-top:1px solid #D8D1C5;">
                        <span style="font-size:0.80rem; text-transform:uppercase; letter-spacing:0.12em; color:#5C6370; font-weight:600;">Total Fare ({pax_count} pax)</span>
                        <span class="mono-code" style="font-size:1.5rem; font-weight:600; color:#111C2D;">{format_inr(checkout_rec['total_fare'])}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.button("Change Seat Selection", key="back_to_s2"):
                st.session_state["checkout_stage"] = 2
                st.rerun()

        with right_col:
            st.markdown(
                """
                <div class="lux-card" style="margin-bottom:0.8rem; border-top:2px solid #A68446;">
                    <div class="eyebrow">Mock Payment Gateway</div>
                    <h3 style="margin-top:0.1rem; font-size:1.4rem;">Simulated Settlement</h3>
                    <p style="font-size:0.80rem; color:#5C6370; margin-bottom:0;">
                        No real financial transaction occurs. Seats are locked and Booking &amp; Payment IDs
                        are issued strictly upon payment authorization.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            pay_method = st.selectbox(
                "Payment Instrument",
                ["UPI", "Card", "Net Banking", "Wallet"],
                key="mock_pay_method",
            )

            with st.form("mock_payment_form"):
                if pay_method == "UPI":
                    st.text_input("UPI Virtual Address", placeholder="name@okaxis", value="member@aureliaupi")
                elif pay_method == "Card":
                    st.text_input("Cardholder Name", placeholder="Name on card", value=passengers[0]["name"] if passengers else "")
                    cc1, cc2 = st.columns([2, 1])
                    with cc1:
                        st.text_input("Card Number (Mock)", value="4532 •••• •••• 8841")
                    with cc2:
                        st.text_input("Expiry", value="08/29")
                elif pay_method == "Net Banking":
                    st.selectbox("Select Bank", ["HDFC Bank", "ICICI Bank", "State Bank of India", "Axis Bank"])
                else:
                    st.selectbox("Digital Wallet", ["Aurelia Pay", "Amazon Pay", "Paytm Wallet"])

                sim_outcome = st.radio(
                    "Mock Gateway Simulation",
                    ["Authorize Payment (Success)", "Decline Payment (Test Failure)"],
                    horizontal=True,
                )

                pay_now = st.form_submit_button(
                    f"Pay {format_inr(checkout_rec['total_fare'])} & Issue Ticket",
                    use_container_width=True,
                )

            if pay_now:
                should_succeed = sim_outcome.startswith("Authorize")
                ok, msg, booking_rec = execute_mock_payment(
                    username=st.session_state["username"],
                    checkout_id=checkout_id,
                    payment_method=pay_method,
                    simulate_success=should_succeed,
                )
                if ok and booking_rec:
                    st.session_state["confirmed_booking"] = booking_rec
                    st.session_state["checkout_stage"] = 4
                    st.rerun()
                else:
                    st.error(msg)

    # -------------------------------------------------------------------------
    # STAGE 4: CONFIRMED ELECTRONIC TICKET VOUCHER
    # -------------------------------------------------------------------------
    elif stage == 4:
        bkg = st.session_state.get("confirmed_booking")
        if not bkg:
            st.session_state["view"] = "bookings"
            st.rerun()
            return

        passengers = bkg.get("passengers", [])
        seats = bkg.get("seat_numbers", [])
        manifest_html = "".join(
            f"""
            <div style="display:flex; justify-content:space-between; padding:0.45rem 0; border-bottom:1px solid #EFECE4; font-size:0.86rem;">
                <span><strong>{esc(p['name'])}</strong> &nbsp;·&nbsp; <span style="color:#5C6370;">{esc(p['gender'])}, {p['age']} yrs</span></span>
                <span class="mono-code" style="color:#111C2D; font-weight:600;">SEAT {seats[i] if i < len(seats) else '-'}</span>
            </div>
            """
            for i, p in enumerate(passengers)
        )

        st.markdown(
            f"""
            <div class="boarding-pass">
                <div class="bp-header">
                    <div>
                        <div style="font-size:0.68rem; letter-spacing:0.2em; text-transform:uppercase; color:#C5A059;">
                            Electronic Ticket &amp; Boarding Confirmation
                        </div>
                        <div style="font-family:'Cormorant Garamond',serif; font-size:1.75rem; font-weight:600; margin-top:0.15rem;">
                            {esc(bkg.get('airline', 'Aurelia Airways'))} &nbsp;·&nbsp; {esc(bkg['flight_id'])}
                        </div>
                    </div>
                    <div style="text-align:right;">
                        <span class="badge-tag badge-confirmed" style="margin:0;">CONFIRMED</span>
                    </div>
                </div>
                <div class="bp-body">
                    <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:1rem; margin-bottom:1.25rem;">
                        <div>
                            <div class="eyebrow">Booking ID</div>
                            <div class="mono-code" style="font-size:1.05rem; font-weight:600; color:#111C2D;">{esc(bkg['booking_id'])}</div>
                        </div>
                        <div>
                            <div class="eyebrow">Payment ID</div>
                            <div class="mono-code" style="font-size:1.05rem; font-weight:600; color:#111C2D;">{esc(bkg['payment_id'])}</div>
                        </div>
                        <div>
                            <div class="eyebrow">Departure Date</div>
                            <div class="mono-code" style="font-size:1.02rem; color:#111C2D;">{esc(bkg['departure_date'])}</div>
                        </div>
                        <div>
                            <div class="eyebrow">Total Settled</div>
                            <div class="mono-code" style="font-size:1.1rem; font-weight:600; color:#1B4D3E;">{format_inr(bkg['total_price'])}</div>
                        </div>
                    </div>
                    <div class="bp-tear"></div>
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:1.25rem;">
                        <div>
                            <div class="mono-code" style="font-size:1.7rem; color:#111C2D;">{esc(city_to_iata(bkg.get('origin', '')))}</div>
                            <div style="font-size:0.80rem; color:#5C6370;">{esc(bkg.get('origin', ''))} · {esc(bkg.get('departure_time', ''))}</div>
                        </div>
                        <div style="flex:1; margin:0 2rem; text-align:center;">
                            <div style="font-size:0.72rem; letter-spacing:0.14em; text-transform:uppercase; color:#A68446;">{esc(bkg['seat_type'])} Cabin</div>
                            <div class="fc-line" style="margin:0.35rem 0;"></div>
                            <div style="font-size:0.72rem; color:#5C6370;">Account: {esc(bkg['username'])}</div>
                        </div>
                        <div style="text-align:right;">
                            <div class="mono-code" style="font-size:1.7rem; color:#111C2D;">{esc(city_to_iata(bkg.get('destination', '')))}</div>
                            <div style="font-size:0.80rem; color:#5C6370;">{esc(bkg.get('destination', ''))} · {esc(bkg.get('arrival_time', ''))}</div>
                        </div>
                    </div>
                    <div class="bp-tear"></div>
                    <div class="eyebrow">Confirmed Passenger Manifest</div>
                    {manifest_html}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2, _ = st.columns([1.3, 1.3, 2.4])
        with c1:
            if st.button("View My Journeys", type="primary", use_container_width=True):
                reset_checkout_state()
                st.session_state["view"] = "bookings"
                st.rerun()
        with c2:
            if st.button("Book Another Flight", use_container_width=True):
                reset_checkout_state()
                st.session_state["view"] = "search"
                st.rerun()


# =============================================================================
# 14. VIEW: MY JOURNEYS & PARTIAL TICKET CANCELLATION
# =============================================================================

def render_my_journeys_view() -> None:
    if not st.session_state["authenticated"] or st.session_state["is_admin"]:
        st.session_state["view"] = "auth"
        st.rerun()
        return

    username = st.session_state["username"]
    my_bookings = get_user_bookings(username)
    flights_map = {f["flight_id"]: f for f in load_flights()}

    active_count = sum(1 for b in my_bookings if normalize_str(b.get("status")) in {"confirmed", "partially_cancelled"})
    total_active_seats = sum(len(b.get("seat_numbers", [])) for b in my_bookings if normalize_str(b.get("status")) != "cancelled")
    total_refunds = sum(int(b.get("total_refund", 0)) for b in my_bookings)

    st.markdown(
        f"""
        <div class="eyebrow">Private Itinerary Ledger · {esc(username)}</div>
        <h1 style="margin-top:0; font-size:2.2rem;">My Journeys &amp; Cancellations</h1>
        <p style="color:#5C6370; font-size:0.90rem; margin-bottom:1.5rem;">
            Review your confirmed tickets across all travel dates, or selectively cancel individual seats
            with instant mock refund calculation.
        </p>
        <div class="kpi-grid">
            <div class="kpi-box">
                <div class="kpi-label">Total Reservations</div>
                <div class="kpi-value">{len(my_bookings)}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Active Itineraries</div>
                <div class="kpi-value">{active_count}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Confirmed Seats</div>
                <div class="kpi-value">{total_active_seats}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Mock Refunds Credited</div>
                <div class="kpi-value">{format_inr(total_refunds)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not my_bookings:
        st.markdown(
            """
            <div class="lux-card" style="text-align:center; padding:2.75rem;">
                <div class="eyebrow">No Reservations Yet</div>
                <h3 style="margin-top:0.2rem;">Your journey ledger is currently empty</h3>
                <p style="color:#5C6370; font-size:0.88rem;">
                    Begin by searching our daily timetable to reserve your next departure.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Explore Daily Flights", type="primary"):
            st.session_state["view"] = "search"
            st.rerun()
        return

    for bkg in my_bookings:
        bid = bkg["booking_id"]
        fid = bkg["flight_id"]
        f_meta = flights_map.get(fid, {})
        origin = bkg.get("origin") or f_meta.get("origin", "—")
        dest = bkg.get("destination") or f_meta.get("destination", "—")
        airline = bkg.get("airline") or f_meta.get("airline", "Aurelia Airways")
        dep_time = bkg.get("departure_time") or f_meta.get("departure_time", "")
        arr_time = bkg.get("arrival_time") or f_meta.get("arrival_time", "")

        status_raw = str(bkg.get("status", "CONFIRMED")).upper()
        if status_raw == "CONFIRMED":
            badge_cls = "badge-confirmed"
        elif status_raw == "PARTIALLY_CANCELLED":
            badge_cls = "badge-partial"
        else:
            badge_cls = "badge-cancelled"

        seats = bkg.get("seat_numbers", [])
        passengers = bkg.get("passengers", [])
        cancelled_seats = bkg.get("cancelled_seats", [])

        st.markdown(
            f"""
            <div class="flight-card" style="margin-bottom:0.4rem;">
                <div class="fc-grid">
                    <div>
                        <div class="eyebrow" style="margin-bottom:0.1rem;">Booking <span class="mono-code">{esc(bid)}</span></div>
                        <div class="fc-airline">{esc(airline)} · {esc(fid)}</div>
                        <div class="fc-meta">Payment: <span class="mono-code">{esc(bkg.get('payment_id', '—'))}</span></div>
                        <span class="badge-tag {badge_cls}">{esc(status_raw.replace('_', ' '))}</span>
                        <span class="badge-tag badge-neutral">{esc(bkg.get('seat_type', 'Economy'))}</span>
                    </div>
                    <div>
                        <div style="font-family:'Cormorant Garamond',serif; font-size:1.55rem; font-weight:600; color:#111C2D;">
                            {esc(origin)} ({esc(city_to_iata(origin))}) &rarr; {esc(dest)} ({esc(city_to_iata(dest))})
                        </div>
                        <div style="font-size:0.82rem; color:#5C6370; margin-top:0.2rem;">
                            Date: <strong class="mono-code">{esc(bkg.get('departure_date'))}</strong>
                            {f' &nbsp;·&nbsp; <span class="mono-code">{esc(dep_time)} — {esc(arr_time)}</span>' if dep_time else ''}
                        </div>
                        <div style="font-size:0.78rem; color:#5C6370; margin-top:0.25rem;">
                            Active Seats: <strong class="mono-code">{esc(', '.join(str(s) for s in seats) if seats else 'None')}</strong>
                            {f' &nbsp;|&nbsp; Cancelled: <span class="mono-code">{esc(", ".join(str(s) for s in cancelled_seats))}</span>' if cancelled_seats else ''}
                        </div>
                    </div>
                    <div class="fc-price-col">
                        <div class="fc-price">{format_inr(bkg.get('total_price', bkg.get('total_fare', 0)))}</div>
                        <div class="fc-price-sub">{len(seats)} active ticket{'s' if len(seats) != 1 else ''}</div>
                        {f"<div class='fc-price-sub' style='color:#1B4D3E;'>Refunded: {format_inr(bkg.get('total_refund', 0))}</div>" if bkg.get('total_refund', 0) > 0 else ""}
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander(f"Manage Tickets & Cancellations · {bid}", expanded=False):
            m_col, c_col = st.columns([1.25, 1.15], gap="large")
            with m_col:
                st.markdown("**Active Passenger Manifest**")
                if not seats:
                    st.caption("All tickets in this reservation have been cancelled.")
                else:
                    for idx, s_num in enumerate(seats):
                        p = passengers[idx] if idx < len(passengers) else {"name": f"Traveller {idx + 1}", "age": "-", "gender": "-"}
                        st.markdown(
                            f"- **{p['name']}** ({p['gender']}, {p['age']} yrs) — Seat `{s_num}`"
                        )

                history = bkg.get("cancellation_history", [])
                if history:
                    st.markdown("---")
                    st.markdown("**Refund & Cancellation History**")
                    for h in history:
                        st.markdown(
                            f"- Refund `{h.get('refund_id')}` · Seats `{h.get('cancelled_seats')}` · "
                            f"Credited **{format_inr(h.get('refund_amount', 0))}** ({h.get('policy', '')})"
                        )

            with c_col:
                if status_raw != "CANCELLED" and seats:
                    st.markdown("**Partial or Full Ticket Cancellation**")
                    st.caption(
                        "Select one, several, or all tickets below to release the seats and receive a mock refund."
                    )
                    chosen_indices: List[int] = []
                    for idx, s_num in enumerate(seats):
                        p = passengers[idx] if idx < len(passengers) else {"name": f"Traveller {idx + 1}"}
                        if st.checkbox(
                            f"Cancel Seat {s_num} — {p['name']}",
                            key=f"cancel_chk_{bid}_{idx}_{s_num}",
                        ):
                            chosen_indices.append(idx)

                    if chosen_indices:
                        quote = calculate_refund_quote(bkg, len(chosen_indices))
                        st.markdown(
                            f"""
                            <div style="background:#FBF7EE; border:1px solid #E2CFA5; padding:0.85rem 1rem; border-radius:3px; margin:0.6rem 0; font-size:0.82rem;">
                                <div class="eyebrow" style="margin-bottom:0.2rem;">Mock Refund Estimate</div>
                                <div>Policy: <strong>{esc(quote['policy_label'])}</strong></div>
                                <div>Tickets Selected: <strong>{len(chosen_indices)}</strong></div>
                                <div>Estimated Refund: <strong class="mono-code" style="color:#1B4D3E;">{format_inr(quote['refund_amount'])}</strong>
                                &nbsp;(Fee: <span class="mono-code">{format_inr(quote['cancellation_fee'])}</span>)</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            f"Confirm Cancellation ({len(chosen_indices)} Ticket{'s' if len(chosen_indices) > 1 else ''})",
                            key=f"exec_cancel_{bid}",
                            type="primary",
                            use_container_width=True,
                        ):
                            ok, msg, entry = process_partial_or_full_cancellation(
                                username=username,
                                booking_id=bid,
                                seat_indices_to_cancel=chosen_indices,
                            )
                            if ok and entry:
                                set_flash(
                                    f"Cancelled seat(s) {entry['cancelled_seats']}. "
                                    f"Mock refund {entry['refund_id']} of {format_inr(entry['refund_amount'])} credited.",
                                    "success",
                                )
                                st.rerun()
                            else:
                                st.error(msg)
                else:
                    st.info("No active tickets remain for cancellation on this reservation.")

        st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)


# =============================================================================
# 15. VIEW: ADMIN OPERATIONS CONSOLE (STRICTLY GATED)
# =============================================================================

def render_admin_view() -> None:
    # Hard server-side guard — zero privilege escalation path
    if not st.session_state.get("is_admin") or not st.session_state.get("admin_id"):
        st.session_state["view"] = "admin_login"
        st.rerun()
        return

    flights = load_flights()
    festivals = load_festivals()
    all_bookings = read_json_file(BOOKINGS_PATH, [])
    all_payments = read_json_file(PAYMENTS_PATH, [])

    gross_revenue = sum(
        int(p.get("amount", 0))
        for p in all_payments
        if normalize_str(p.get("status")) == "success"
    )
    total_refunds = sum(
        abs(int(p.get("refund_amount", p.get("amount", 0))))
        for p in all_payments
        if normalize_str(p.get("status")) == "refunded"
    )
    confirmed_bookings = sum(
        1 for b in all_bookings if normalize_str(b.get("status")) in {"confirmed", "partially_cancelled"}
    )

    st.markdown(
        f"""
        <div class="eyebrow">Operations Command · Session {esc(st.session_state['admin_id'])}</div>
        <h1 style="margin-top:0; font-size:2.2rem;">Airline Administration &amp; Financial Ledger</h1>
        <div class="kpi-grid">
            <div class="kpi-box">
                <div class="kpi-label">Daily Scheduled Fleet</div>
                <div class="kpi-value">{len(flights)}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Active Bookings</div>
                <div class="kpi-value">{confirmed_bookings}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Gross Collections</div>
                <div class="kpi-value">{format_inr(gross_revenue)}</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Total Refunds Issued</div>
                <div class="kpi-value">{format_inr(total_refunds)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    t_fleet, t_fest, t_book, t_pay = st.tabs(
        ["Fleet & Schedule", "Festival Calendar", "Booking Ledger", "Payment Ledger"]
    )

    # -------------------------------------------------------------------------
    # TAB 1: FLEET & SCHEDULE (EDIT & ADD DAILY FLIGHTS)
    # -------------------------------------------------------------------------
    with t_fleet:
        st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
        col_list, col_edit = st.columns([1.45, 1.1], gap="large")

        with col_list:
            q_flight = st.text_input(
                "Filter Schedule",
                placeholder="Search by Flight ID, Airline, Origin or Destination",
                key="admin_flight_filter",
            )
            filtered_f = flights
            if q_flight.strip():
                q = q_flight.strip().casefold()
                filtered_f = [
                    f for f in flights
                    if q in f["flight_id"].casefold()
                    or q in f["airline"].casefold()
                    or q in f["origin"].casefold()
                    or q in f["destination"].casefold()
                ]

            df_f = pd.DataFrame(
                [
                    {
                        "Flight ID": f["flight_id"],
                        "Airline": f["airline"],
                        "Origin": f["origin"],
                        "Destination": f["destination"],
                        "Dep": f["departure_time"],
                        "Arr": f["arrival_time"],
                        "Base (INR)": f["base_price"],
                        "Econ": f["economy_seats"],
                        "Biz": f["business_seats"],
                    }
                    for f in filtered_f
                ]
            )
            st.dataframe(df_f, use_container_width=True, height=440, hide_index=True)

        with col_edit:
            mode = st.radio(
                "Operation",
                ["Edit Existing Flight", "Add New Daily Flight"],
                horizontal=True,
                key="admin_fleet_mode",
            )

            if mode == "Edit Existing Flight":
                flight_ids = [f["flight_id"] for f in flights]
                chosen_fid = st.selectbox("Select Flight to Edit", flight_ids, key="admin_edit_fid")
                current_f = next(f for f in flights if f["flight_id"] == chosen_fid)

                with st.form("admin_edit_flight_form"):
                    e_airline = st.text_input("Airline", value=current_f["airline"])
                    ec1, ec2 = st.columns(2)
                    with ec1:
                        e_origin = st.text_input("Origin City", value=current_f["origin"])
                        e_dep = st.text_input("Departure (HH:MM)", value=current_f["departure_time"])
                        e_econ = st.number_input("Economy Capacity", min_value=10, max_value=450, value=int(current_f["economy_seats"]))
                    with ec2:
                        e_dest = st.text_input("Destination City", value=current_f["destination"])
                        e_arr = st.text_input("Arrival (HH:MM)", value=current_f["arrival_time"])
                        e_biz = st.number_input("Business Capacity", min_value=0, max_value=120, value=int(current_f["business_seats"]))
                    e_price = st.number_input("Base Economy Fare (INR)", min_value=500, max_value=250000, value=int(current_f["base_price"]), step=100)
                    e_aircraft = st.text_input("Aircraft", value=current_f.get("aircraft", "Airbus A321neo"))
                    save_edit = st.form_submit_button("Save Flight Updates", use_container_width=True)

                if save_edit:
                    ok, msg = upsert_flight_in_db(
                        {
                            "flight_id": chosen_fid,
                            "airline": e_airline,
                            "origin": e_origin,
                            "destination": e_dest,
                            "departure_time": e_dep,
                            "arrival_time": e_arr,
                            "base_price": e_price,
                            "economy_seats": e_econ,
                            "business_seats": e_biz,
                            "aircraft": e_aircraft,
                        },
                        is_new=False,
                    )
                    if ok:
                        set_flash(msg, "success")
                        st.rerun()
                    else:
                        st.error(msg)
            else:
                next_num = len(flights) + 1
                with st.form("admin_add_flight_form"):
                    n_fid = st.text_input("Flight ID", value=f"FLIGHT-{next_num:03d}")
                    n_airline = st.text_input("Airline", value="Aurelia Airways")
                    nc1, nc2 = st.columns(2)
                    with nc1:
                        n_origin = st.text_input("Origin City", placeholder="e.g., Bengaluru")
                        n_dep = st.text_input("Departure (HH:MM)", value="09:15")
                        n_econ = st.number_input("Economy Capacity", min_value=10, max_value=450, value=160)
                    with nc2:
                        n_dest = st.text_input("Destination City", placeholder="e.g., Delhi")
                        n_arr = st.text_input("Arrival (HH:MM)", value="12:00")
                        n_biz = st.number_input("Business Capacity", min_value=0, max_value=120, value=24)
                    n_price = st.number_input("Base Economy Fare (INR)", min_value=500, max_value=250000, value=6200, step=100)
                    n_aircraft = st.text_input("Aircraft", value="Airbus A350-900")
                    save_new = st.form_submit_button("Add Daily Flight", use_container_width=True)

                if save_new:
                    if not n_fid.strip() or not n_origin.strip() or not n_dest.strip():
                        st.error("Flight ID, origin, and destination are required.")
                    elif normalize_str(n_origin) == normalize_str(n_dest):
                        st.error("Origin and destination must be distinct.")
                    else:
                        ok, msg = upsert_flight_in_db(
                            {
                                "flight_id": n_fid,
                                "airline": n_airline,
                                "origin": n_origin,
                                "destination": n_dest,
                                "departure_time": n_dep,
                                "arrival_time": n_arr,
                                "base_price": n_price,
                                "economy_seats": n_econ,
                                "business_seats": n_biz,
                                "aircraft": n_aircraft,
                            },
                            is_new=True,
                        )
                        if ok:
                            set_flash(msg, "success")
                            st.rerun()
                        else:
                            st.error(msg)

    # -------------------------------------------------------------------------
    # TAB 2: FESTIVAL & HOLIDAY CALENDAR
    # -------------------------------------------------------------------------
    with t_fest:
        st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
        fc1, fc2 = st.columns([1.35, 1.0], gap="large")

        with fc1:
            st.markdown("<div class='eyebrow'>Active Peak &amp; Festive Dates</div>", unsafe_allow_html=True)
            if festivals:
                df_fest = pd.DataFrame(
                    [{"Date": d, "Festival / Occasion": name} for d, name in festivals.items()]
                )
                st.dataframe(df_fest, use_container_width=True, height=360, hide_index=True)
            else:
                st.info("No festival dates configured.")

        with fc2:
            st.markdown("<div class='eyebrow'>Add or Update Festival Date</div>", unsafe_allow_html=True)
            with st.form("admin_add_fest_form"):
                f_date = st.date_input("Festival Date", value=date.today() + timedelta(days=14))
                f_name = st.text_input("Festival Name", placeholder="e.g., Diwali, Christmas, Pongal")
                add_f = st.form_submit_button("Save Festival Date", use_container_width=True)

            if add_f:
                if not f_name.strip():
                    st.error("Please enter a festival name.")
                else:
                    updated_fests = dict(festivals)
                    updated_fests[f_date.isoformat()] = f_name.strip()
                    save_festivals(updated_fests)
                    set_flash(f"Festival '{f_name.strip()}' on {f_date.isoformat()} saved.", "success")
                    st.rerun()

            if festivals:
                st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)
                st.markdown("<div class='eyebrow'>Remove Festival Date</div>", unsafe_allow_html=True)
                rem_options = [f"{d} — {name}" for d, name in festivals.items()]
                rem_choice = st.selectbox("Select Entry to Remove", rem_options, key="admin_rem_fest")
                if st.button("Remove Selected Festival", key="admin_rem_fest_btn", use_container_width=True):
                    d_key = rem_choice.split(" — ")[0].strip()
                    updated_fests = dict(festivals)
                    updated_fests.pop(d_key, None)
                    save_festivals(updated_fests)
                    set_flash(f"Removed festival date {d_key}.", "info")
                    st.rerun()

    # -------------------------------------------------------------------------
    # TAB 3: BOOKING LEDGER
    # -------------------------------------------------------------------------
    with t_book:
        st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
        b_filt1, b_filt2 = st.columns([1.6, 1.0])
        with b_filt1:
            b_query = st.text_input("Search Bookings", placeholder="Booking ID, Username, or Flight ID", key="adm_b_q")
        with b_filt2:
            b_status = st.selectbox("Status Filter", ["ALL", "CONFIRMED", "PARTIALLY_CANCELLED", "CANCELLED"], key="adm_b_st")

        filtered_b = all_bookings
        if b_status != "ALL":
            filtered_b = [b for b in filtered_b if normalize_str(b.get("status")) == normalize_str(b_status)]
        if b_query.strip():
            q = b_query.strip().casefold()
            filtered_b = [
                b for b in filtered_b
                if q in str(b.get("booking_id", "")).casefold()
                or q in str(b.get("username", "")).casefold()
                or q in str(b.get("flight_id", "")).casefold()
            ]

        if filtered_b:
            df_b = pd.DataFrame(
                [
                    {
                        "Booking ID": b.get("booking_id"),
                        "Username": b.get("username"),
                        "Flight": b.get("flight_id"),
                        "Departure": b.get("departure_date"),
                        "Cabin": b.get("seat_type"),
                        "Active Seats": ", ".join(str(s) for s in b.get("seat_numbers", [])),
                        "Fare (INR)": b.get("total_price", b.get("total_fare", 0)),
                        "Refunded (INR)": b.get("total_refund", 0),
                        "Status": b.get("status"),
                        "Payment ID": b.get("payment_id"),
                    }
                    for b in filtered_b
                ]
            )
            st.dataframe(df_b, use_container_width=True, height=380, hide_index=True)

            csv_buf = io.StringIO()
            df_b.to_csv(csv_buf, index=False)
            st.download_button(
                "Export Booking Ledger (CSV)",
                data=csv_buf.getvalue(),
                file_name=f"aurelia_bookings_{date.today().isoformat()}.csv",
                mime="text/csv",
            )
        else:
            st.info("No booking records match the current filter.")

    # -------------------------------------------------------------------------
    # TAB 4: PAYMENT & REFUND LEDGER
    # -------------------------------------------------------------------------
    with t_pay:
        st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
        p_filt1, p_filt2 = st.columns([1.6, 1.0])
        with p_filt1:
            p_query = st.text_input("Search Payments", placeholder="Payment ID, Booking ID, or Username", key="adm_p_q")
        with p_filt2:
            p_status = st.selectbox("Payment Status", ["ALL", "SUCCESS", "FAILED", "REFUNDED"], key="adm_p_st")

        filtered_p = all_payments
        if p_status != "ALL":
            filtered_p = [p for p in filtered_p if normalize_str(p.get("status")) == normalize_str(p_status)]
        if p_query.strip():
            q = p_query.strip().casefold()
            filtered_p = [
                p for p in filtered_p
                if q in str(p.get("payment_id", "")).casefold()
                or q in str(p.get("booking_id", "")).casefold()
                or q in str(p.get("username", "")).casefold()
            ]

        if filtered_p:
            df_p = pd.DataFrame(
                [
                    {
                        "Payment ID": p.get("payment_id"),
                        "Booking ID": p.get("booking_id") or "—",
                        "Username": p.get("username"),
                        "Amount (INR)": p.get("amount"),
                        "Method": p.get("payment_method"),
                        "Status": p.get("status"),
                        "Reference": p.get("transaction_reference") or "—",
                        "Timestamp": str(p.get("created_at", ""))[:19].replace("T", " "),
                    }
                    for p in filtered_p
                ]
            )
            st.dataframe(df_p, use_container_width=True, height=380, hide_index=True)

            csv_p = io.StringIO()
            df_p.to_csv(csv_p, index=False)
            st.download_button(
                "Export Payment Ledger (CSV)",
                data=csv_p.getvalue(),
                file_name=f"aurelia_payments_{date.today().isoformat()}.csv",
                mime="text/csv",
            )
        else:
            st.info("No payment records match the current filter.")


# =============================================================================
# 16. APPLICATION ENTRYPOINT
# =============================================================================

def main() -> None:
    inject_luxury_css()
    init_session_state()
    render_masthead_and_nav()
    show_flash()

    view = st.session_state.get("view", "search")

    if view == "search":
        render_search_view()
    elif view == "auth":
        render_auth_view()
    elif view == "checkout":
        render_checkout_view()
    elif view == "bookings":
        render_my_journeys_view()
    elif view == "admin_login":
        render_admin_login_view()
    elif view == "admin":
        render_admin_view()
    else:
        render_search_view()


if __name__ == "__main__":
    main()