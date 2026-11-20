from datetime import date, timedelta
import os
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests
import streamlit as st

API_BASE_URL = os.getenv("FLIGHT_API_BASE_URL", "http://127.0.0.1:8000")

CITIES = [
    "Mumbai",
    "Bangalore",
    "Delhi",
    "Dubai",
    "Tokyo",
    "Beijing",
    "London",
    "Sydney",
]

st.set_page_config(
    page_title="Flight Booking System",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =============================================================================
# CLASSIC EDITORIAL LUXURY STYLING
# =============================================================================

def inject_styles() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Inter:wght@300;400;500;600&display=swap');

        :root {
            --ivory: #F7F5F0;
            --porcelain: #FFFFFF;
            --navy: #16263B;
            --navy-hover: #213754;
            --brass: #9A7B4F;
            --brass-soft: #EDE6D9;
            --ink: #1C1E21;
            --muted: #5F6368;
            --border: #E2DDD3;
        }

        html, body, [data-testid="stAppViewContainer"] {
            background-color: var(--ivory);
            color: var(--ink);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        [data-testid="stHeader"] {
            background-color: rgba(247, 245, 240, 0.92);
            border-bottom: 1px solid var(--border);
        }

        [data-testid="stSidebar"] {
            background-color: var(--navy);
            color: #F4F1EA;
            border-right: 1px solid #0F1B2B;
        }

        [data-testid="stSidebar"] * {
            color: #F4F1EA !important;
        }

        [data-testid="stSidebar"] .stRadio > label,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] span {
            color: #E8E3D9 !important;
        }

        [data-testid="stSidebar"] button {
            background-color: transparent !important;
            border: 1px solid rgba(154, 123, 79, 0.7) !important;
            color: #F4F1EA !important;
            border-radius: 3px !important;
        }

        [data-testid="stSidebar"] button:hover {
            background-color: rgba(154, 123, 79, 0.22) !important;
            border-color: #C4A474 !important;
        }

        h1, h2, h3, .serif-title {
            font-family: 'Cormorant Garamond', Georgia, serif !important;
            color: var(--navy) !important;
            letter-spacing: 0.01em;
        }

        .page-title {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 2.35rem;
            font-weight: 600;
            color: var(--navy);
            margin-bottom: 0.15rem;
            line-height: 1.15;
        }

        .page-subtitle {
            font-size: 0.92rem;
            color: var(--muted);
            margin-bottom: 1.5rem;
            letter-spacing: 0.02em;
        }

        .gold-rule {
            height: 1px;
            background-color: var(--border);
            border: none;
            margin: 1.25rem 0 1.75rem 0;
        }

        .card {
            background-color: var(--porcelain);
            border: 1px solid var(--border);
            border-radius: 4px;
            padding: 1.35rem 1.5rem;
            margin-bottom: 1rem;
            box-shadow: 0 2px 10px rgba(22, 38, 59, 0.035);
        }

        .flight-card {
            background-color: var(--porcelain);
            border: 1px solid var(--border);
            border-left: 3px solid var(--navy);
            border-radius: 4px;
            padding: 1.15rem 1.4rem;
            margin-bottom: 0.85rem;
        }

        .flight-meta {
            font-size: 0.82rem;
            color: var(--muted);
            text-transform: uppercase;
            letter-spacing: 0.06em;
        }

        .flight-time {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 1.65rem;
            font-weight: 600;
            color: var(--navy);
            font-variant-numeric: tabular-nums;
        }

        .flight-price {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 1.65rem;
            font-weight: 700;
            color: var(--navy);
            font-variant-numeric: tabular-nums;
        }

        .stepper {
            display: flex;
            gap: 0.5rem;
            margin: 0.5rem 0 1.6rem 0;
            flex-wrap: wrap;
        }

        .step-item {
            flex: 1;
            min-width: 130px;
            background: var(--porcelain);
            border: 1px solid var(--border);
            border-radius: 3px;
            padding: 0.65rem 0.85rem;
            font-size: 0.8rem;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: var(--muted);
        }

        .step-active {
            background: var(--navy);
            border-color: var(--navy);
            color: #F7F5F0;
            font-weight: 600;
        }

        .step-done {
            background: var(--brass-soft);
            border-color: var(--brass);
            color: var(--navy);
            font-weight: 500;
        }

        .badge {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            font-size: 0.72rem;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            border-radius: 2px;
            border: 1px solid var(--brass);
            color: var(--navy);
            background-color: var(--brass-soft);
            font-weight: 600;
        }

        .stButton > button[kind="primary"] {
            background-color: var(--navy) !important;
            color: #F7F5F0 !important;
            border: 1px solid var(--navy) !important;
            border-radius: 3px !important;
            font-weight: 500 !important;
            letter-spacing: 0.03em;
            padding: 0.45rem 1.25rem;
        }

        .stButton > button[kind="primary"]:hover {
            background-color: var(--navy-hover) !important;
            border-color: var(--navy-hover) !important;
        }

        .stButton > button[kind="secondary"] {
            background-color: var(--porcelain) !important;
            color: var(--navy) !important;
            border: 1px solid var(--border) !important;
            border-radius: 3px !important;
        }

        .stButton > button[kind="secondary"]:hover {
            border-color: var(--brass) !important;
            color: var(--navy) !important;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 1.5rem;
            border-bottom: 1px solid var(--border);
        }

        .stTabs [data-baseweb="tab"] {
            font-size: 0.86rem;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            color: var(--muted);
            padding-bottom: 0.65rem;
        }

        .stTabs [aria-selected="true"] {
            color: var(--navy) !important;
            border-bottom-color: var(--brass) !important;
            font-weight: 600;
        }

        div[data-testid="stMetric"] {
            background-color: var(--porcelain);
            border: 1px solid var(--border);
            border-radius: 4px;
            padding: 0.85rem 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# SESSION STATE & API CLIENT
# =============================================================================

def init_state() -> None:
    defaults = {
        "member_logged_in": False,
        "member_username": "",
        "member_section": "Book a Flight",
        "booking_step": 1,  # 1: Search, 2: Passengers, 3: Seats, 4: Review & Payment, 5: Confirmation
        "search_results": None,
        "selected_flight": None,
        "checkout_id": None,
        "checkout_summary": None,
        "selected_seats": [],
        "last_confirmation": None,
        "admin_logged_in": False,
        "admin_id": "",
        "admin_key": "",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def reset_booking_flow() -> None:
    st.session_state["booking_step"] = 1
    st.session_state["search_results"] = None
    st.session_state["selected_flight"] = None
    st.session_state["checkout_id"] = None
    st.session_state["checkout_summary"] = None
    st.session_state["selected_seats"] = []
    st.session_state["last_confirmation"] = None


def api_request(
    method: str,
    path: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    as_admin: bool = False,
) -> Tuple[bool, Any]:
    url = f"{API_BASE_URL.rstrip('/')}{path}"
    headers: Dict[str, str] = {}

    if as_admin:
        headers["X-Admin-ID"] = st.session_state.get("admin_id", "")
        headers["X-Admin-Key"] = st.session_state.get("admin_key", "")
    elif st.session_state.get("member_logged_in") and st.session_state.get("member_username"):
        headers["X-Member-Username"] = st.session_state["member_username"]

    try:
        resp = requests.request(
            method=method,
            url=url,
            params=params,
            json=json_body,
            headers=headers,
            timeout=15,
        )
    except requests.exceptions.ConnectionError:
        return False, f"Cannot reach backend at {API_BASE_URL}. Start the FastAPI server first."
    except requests.exceptions.RequestException as exc:
        return False, f"Request error: {exc}"

    try:
        data = resp.json()
    except ValueError:
        data = resp.text

    if 200 <= resp.status_code < 300:
        return True, data

    if isinstance(data, dict):
        detail = data.get("detail", data)
        if isinstance(detail, list):
            messages = [item.get("msg", str(item)) for item in detail if isinstance(item, dict)]
            return False, "; ".join(messages) if messages else str(detail)
        return False, str(detail)
    return False, f"Error {resp.status_code}: {data}"


def format_inr(amount: Any) -> str:
    try:
        return f"INR {float(amount):,.0f}"
    except (TypeError, ValueError):
        return f"INR {amount}"


def render_stepper(current_step: int) -> None:
    steps = [
        (1, "1. Flight Search"),
        (2, "2. Passenger Details"),
        (3, "3. Seat Selection"),
        (4, "4. Review & Payment"),
        (5, "5. Confirmation"),
    ]
    items_html = []
    for num, label in steps:
        if num < current_step:
            cls = "step-item step-done"
        elif num == current_step:
            cls = "step-item step-active"
        else:
            cls = "step-item"
        items_html.append(f'<div class="{cls}">{label}</div>')
    st.markdown(f'<div class="stepper">{"".join(items_html)}</div>', unsafe_allow_html=True)


# =============================================================================
# MEMBER PORTAL - AUTHENTICATION (security_router)
# =============================================================================

def render_member_auth() -> None:
    st.markdown('<div class="page-title">Member Access</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="page-subtitle">Sign in to search flights, complete bookings, and manage reservations.</div>',
        unsafe_allow_html=True,
    )

    tab_login, tab_signup, tab_reset = st.tabs(["Sign In", "Create Account", "Recover Password"])

    with tab_login:
        with st.form("member_login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", type="primary")
        if submitted:
            if not username.strip() or not password:
                st.error("Enter both username and password.")
            else:
                ok, res = api_request(
                    "GET",
                    "/login",
                    params={"username": username.strip(), "password": password},
                )
                if ok:
                    st.session_state["member_logged_in"] = True
                    st.session_state["member_username"] = username.strip()
                    reset_booking_flow()
                    st.rerun()
                else:
                    st.error(res)

    with tab_signup:
        with st.form("member_signup_form"):
            new_user = st.text_input("Username")
            col1, col2 = st.columns(2)
            with col1:
                new_pass = st.text_input(
                    "Password",
                    type="password",
                    help="At least 8 characters, 1 uppercase letter, and 1 special character.",
                )
            with col2:
                confirm_pass = st.text_input("Confirm Password", type="password")
            sec_q = st.text_input("Security Question", placeholder="e.g., What is your hometown?")
            sec_a = st.text_input("Security Answer", type="password")
            submitted = st.form_submit_button("Create Account", type="primary")
        if submitted:
            ok, res = api_request(
                "POST",
                "/signup",
                params={
                    "create_username": new_user.strip(),
                    "create_password": new_pass,
                    "rewrite_password": confirm_pass,
                    "security_question": sec_q.strip(),
                    "security_answer": sec_a.strip(),
                },
            )
            if ok:
                st.success(res.get("message", "Account created. You may now sign in."))
            else:
                st.error(res)

    with tab_reset:
        lookup_user = st.text_input("Account Username", key="reset_lookup_user")
        if st.button("Fetch Security Question"):
            if not lookup_user.strip():
                st.error("Enter a username.")
            else:
                ok, res = api_request(
                    "GET",
                    "/forgot-password/question",
                    params={"username": lookup_user.strip()},
                )
                if ok:
                    st.session_state["reset_question_data"] = res
                else:
                    st.session_state.pop("reset_question_data", None)
                    st.error(res)

        q_data = st.session_state.get("reset_question_data")
        if q_data:
            st.info(f"Security Question: {q_data.get('security_question')}")
            with st.form("member_reset_form"):
                answer = st.text_input("Security Answer", type="password")
                col1, col2 = st.columns(2)
                with col1:
                    new_pw = st.text_input("New Password", type="password")
                with col2:
                    rew_pw = st.text_input("Confirm New Password", type="password")
                reset_btn = st.form_submit_button("Reset Password", type="primary")
            if reset_btn:
                ok, res = api_request(
                    "POST",
                    "/forgot-password/reset",
                    params={
                        "username": q_data["username"],
                        "security_answer": answer.strip(),
                        "new_password": new_pw,
                        "rewrite_password": rew_pw,
                    },
                )
                if ok:
                    st.success(res.get("message", "Password updated."))
                    st.session_state.pop("reset_question_data", None)
                else:
                    st.error(res)


# =============================================================================
# MEMBER PORTAL - STRICT BOOKING SEQUENCE
# =============================================================================

def render_step_1_search() -> None:
    with st.form("flight_search_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            origin = st.selectbox("Origin", CITIES, index=0)
        with c2:
            destination = st.selectbox("Destination", CITIES, index=1)
        with c3:
            dep_date = st.date_input(
                "Departure Date",
                value=date.today() + timedelta(days=7),
                min_value=date.today(),
            )

        c4, c5, c6 = st.columns(3)
        with c4:
            num_passengers = st.number_input("Passengers", min_value=1, max_value=9, value=1, step=1)
        with c5:
            category = st.selectbox("Passenger Category", ["Normal", "Student"])
        with c6:
            seat = st.selectbox("Cabin Class", ["Economy", "Business"])

        search_clicked = st.form_submit_button("Search Flights", type="primary")

    if search_clicked:
        payload = {
            "origin": origin,
            "destination": destination,
            "departure_date": dep_date.isoformat(),
            "num_passengers": int(num_passengers),
            "category": category,
            "seat": seat,
        }
        ok, res = api_request("POST", "/search_flights", json_body=payload)
        if ok:
            st.session_state["search_results"] = res
        else:
            st.session_state["search_results"] = None
            st.error(res)

    results = st.session_state.get("search_results")
    if results:
        flights = results.get("flights", [])
        st.markdown(
            f"**{results['origin']} to {results['destination']}** &nbsp;|&nbsp; "
            f"{results['departure_date']} &nbsp;|&nbsp; {results['num_passengers']} Passenger(s) &nbsp;|&nbsp; "
            f"{results['seat_type_selected']} &nbsp;|&nbsp; Baggage: {results.get('baggage_allowance', 'N/A')}"
        )

        if not flights:
            st.warning("No available flights match your criteria for this date.")
            return

        for idx, fl in enumerate(flights):
            st.markdown(
                f"""
                <div class="flight-card">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem;">
                        <div>
                            <div class="flight-meta">{fl['airline']} &middot; {fl['flight_id']} &middot; {fl['layover']}</div>
                            <div class="flight-time">{fl['departure_time']} &rarr; {fl['arrival_time']}</div>
                            <div style="font-size:0.85rem; color:#5F6368;">
                                Duration: {fl['duration']} &nbsp;&middot;&nbsp; Available Seats: {fl['available_seats']} &nbsp;&middot;&nbsp; Baggage: {fl['baggage_type_selected']}
                            </div>
                        </div>
                        <div style="text-align:right;">
                            <div class="flight-meta">Total ({results['num_passengers']} pax)</div>
                            <div class="flight-price">{format_inr(fl['total_price'])}</div>
                            <div style="font-size:0.82rem; color:#5F6368;">{format_inr(fl['price'])} per passenger</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(f"Select {fl['flight_id']}", key=f"select_fl_{idx}_{fl['flight_id']}", type="primary"):
                sel_payload = {
                    "flight_id": fl["flight_id"],
                    "departure_date": fl["departure_date"],
                    "seat_type": fl["seat_type_selected"],
                    "passenger_category": fl["passengercategory"],
                    "passenger_count": int(results["num_passengers"]),
                    "total_fare": float(fl["total_price"]),
                }
                ok, sel_res = api_request("POST", "/passenger/select-flight", json_body=sel_payload)
                if ok:
                    st.session_state["selected_flight"] = {
                        **fl,
                        "num_passengers": int(results["num_passengers"]),
                    }
                    st.session_state["booking_step"] = 2
                    st.rerun()
                else:
                    st.error(sel_res)


def render_step_2_passengers() -> None:
    fl = st.session_state.get("selected_flight")
    if not fl:
        st.session_state["booking_step"] = 1
        st.rerun()
        return

    st.markdown(
        f"""
        <div class="card">
            <div class="flight-meta">Selected Itinerary</div>
            <div style="font-size:1.05rem; font-weight:600; color:#16263B; margin-top:0.2rem;">
                {fl['flight_id']} &middot; {fl['airline']} &mdash; {fl['origin']} to {fl['destination']} on {fl['departure_date']}
            </div>
            <div style="font-size:0.88rem; color:#5F6368; margin-top:0.25rem;">
                Cabin: {fl['seat_type_selected']} &middot; Category: {fl['passengercategory']} &middot;
                Passengers: {fl['num_passengers']} &middot; Total Fare: {format_inr(fl['total_price'])}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    count = int(fl["num_passengers"])
    with st.form("passenger_details_form"):
        passengers_input = []
        for i in range(count):
            st.markdown(f"**Passenger {i + 1}**")
            c1, c2, c3 = st.columns([3, 1, 2])
            with c1:
                p_name = st.text_input("Full Name", key=f"pax_name_{i}")
            with c2:
                p_age = st.number_input("Age", min_value=0, max_value=120, value=25, key=f"pax_age_{i}")
            with c3:
                p_gender = st.selectbox(
                    "Gender",
                    ["Male", "Female", "Other", "Prefer not to say"],
                    key=f"pax_gender_{i}",
                )
            passengers_input.append({"name": p_name.strip(), "age": int(p_age), "gender": p_gender})

        col_back, col_next = st.columns([1, 3])
        with col_back:
            go_back = st.form_submit_button("Back to Search")
        with col_next:
            submit_pax = st.form_submit_button("Save Passengers & Continue to Seats", type="primary")

    if go_back:
        st.session_state["booking_step"] = 1
        st.rerun()

    if submit_pax:
        if any(len(p["name"]) < 2 for p in passengers_input):
            st.error("Each passenger name must be at least 2 characters long.")
            return
        payload = {
            "flight_id": fl["flight_id"],
            "departure_date": fl["departure_date"],
            "passengers": passengers_input,
        }
        ok, res = api_request("POST", "/passenger/passenger-details", json_body=payload)
        if ok:
            st.session_state["checkout_id"] = res["checkout_id"]
            st.session_state["checkout_summary"] = res
            st.session_state["booking_step"] = 3
            st.rerun()
        else:
            st.error(res)


def render_step_3_seats() -> None:
    fl = st.session_state.get("selected_flight")
    checkout_id = st.session_state.get("checkout_id")
    if not fl or not checkout_id:
        st.session_state["booking_step"] = 1
        st.rerun()
        return

    ok, seat_map = api_request(
        "GET",
        f"/passenger/seat-map/{fl['flight_id']}/{fl['departure_date']}/{fl['seat_type_selected']}",
    )
    if not ok:
        st.error(seat_map)
        return

    needed = int(fl["num_passengers"])
    total_seats = int(seat_map["total_seats"])
    booked_set = set(seat_map["booked_seats"])
    available_options = [s for s in range(1, total_seats + 1) if s not in booked_set]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Checkout ID", checkout_id)
    m2.metric("Cabin", seat_map["seat_type"])
    m3.metric("Available Seats", seat_map["available_count"])
    m4.metric("Seats Required", needed)

    if booked_set:
        st.caption(f"Currently occupied seats: {', '.join(str(s) for s in sorted(booked_set))}")

    selected_seats = st.multiselect(
        f"Select exactly {needed} seat number(s)",
        options=available_options,
        default=st.session_state.get("selected_seats", [])[:needed]
        if all(s in available_options for s in st.session_state.get("selected_seats", []))
        else [],
        max_selections=needed,
    )

    col_back, col_next = st.columns([1, 3])
    with col_back:
        if st.button("Back to Passenger Details"):
            st.session_state["booking_step"] = 2
            st.rerun()
    with col_next:
        if st.button("Confirm Seats & Review Checkout", type="primary"):
            if len(selected_seats) != needed:
                st.error(f"Select exactly {needed} seat(s).")
            else:
                ok, res = api_request(
                    "POST",
                    f"/passenger/checkouts/{checkout_id}/seats",
                    json_body={"seat_numbers": [int(s) for s in selected_seats]},
                )
                if ok:
                    st.session_state["selected_seats"] = [int(s) for s in selected_seats]
                    st.session_state["booking_step"] = 4
                    st.rerun()
                else:
                    st.error(res)


def render_step_4_review_payment() -> None:
    checkout_id = st.session_state.get("checkout_id")
    if not checkout_id:
        st.session_state["booking_step"] = 1
        st.rerun()
        return

    ok, checkout = api_request("GET", f"/passenger/checkouts/{checkout_id}")
    if not ok:
        st.error(checkout)
        return

    st.markdown(
        f"""
        <div class="card">
            <div class="flight-meta">Checkout Summary &middot; {checkout['checkout_id']}</div>
            <div style="font-size:1.15rem; font-weight:600; color:#16263B; margin-top:0.25rem;">
                Flight {checkout['flight_id']} &mdash; Departure {checkout['departure_date']}
            </div>
            <div style="font-size:0.9rem; color:#5F6368; margin-top:0.3rem;">
                Cabin: {checkout['seat_type']} &middot; Category: {checkout.get('passenger_category', 'Normal')} &middot;
                Seats: {', '.join(str(s) for s in checkout.get('seat_numbers', []))}
            </div>
            <div style="margin-top:0.8rem; font-family:'Cormorant Garamond', Georgia, serif; font-size:1.65rem; font-weight:700; color:#16263B;">
                Total Payable: {format_inr(checkout.get('total_fare', checkout.get('total_price', 0)))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pax_df = pd.DataFrame(checkout.get("passengers", []))
    if not pax_df.empty:
        pax_df.insert(0, "Seat", checkout.get("seat_numbers", [])[: len(pax_df)])
        st.dataframe(pax_df, use_container_width=True, hide_index=True)

    st.markdown("#### Payment")
    with st.form("payment_form"):
        c1, c2 = st.columns(2)
        with c1:
            method = st.selectbox("Payment Method", ["UPI", "Card", "Net Banking", "Wallet"])
        with c2:
            outcome = st.radio(
                "Payment Simulation",
                ["Approve Payment", "Simulate Failure"],
                horizontal=True,
            )
        col_back, col_pay = st.columns([1, 3])
        with col_back:
            back_btn = st.form_submit_button("Modify Seats")
        with col_pay:
            pay_btn = st.form_submit_button("Complete Payment", type="primary")

    if back_btn:
        st.session_state["booking_step"] = 3
        st.rerun()

    if pay_btn:
        ok, res = api_request(
            "POST",
            f"/passenger/checkouts/{checkout_id}/payment",
            json_body={
                "payment_method": method,
                "simulate_success": outcome == "Approve Payment",
            },
        )
        if ok:
            if res.get("status") == "CONFIRMED":
                st.session_state["last_confirmation"] = res
                st.session_state["booking_step"] = 5
                st.rerun()
            else:
                st.error(res.get("message", "Payment failed. No seats were booked."))
        else:
            st.error(res)


def render_step_5_confirmation() -> None:
    conf = st.session_state.get("last_confirmation")
    if not conf:
        reset_booking_flow()
        st.rerun()
        return

    payment = conf.get("payment", {})
    st.markdown(
        f"""
        <div class="card" style="border-left: 4px solid #9A7B4F;">
            <span class="badge">Booking Confirmed</span>
            <h3 style="margin-top:0.6rem; margin-bottom:0.35rem;">Reservation Reference: {conf.get('booking_id')}</h3>
            <div style="font-size:0.92rem; color:#5F6368;">
                Checkout ID: {conf.get('checkout_id')} &middot;
                Payment ID: {payment.get('payment_id')} &middot;
                Method: {payment.get('payment_method')} &middot;
                Amount Paid: {format_inr(payment.get('amount', 0))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("Book Another Flight", type="primary"):
            reset_booking_flow()
            st.rerun()
    with c2:
        if st.button("View My Bookings"):
            reset_booking_flow()
            st.session_state["member_section"] = "My Bookings & Cancellations"
            st.rerun()


# =============================================================================
# MEMBER PORTAL - BOOKINGS & CANCELLATION (passenger_router + cancellation_router)
# =============================================================================

def render_member_bookings() -> None:
    st.markdown('<div class="page-title">My Bookings & Cancellations</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="page-subtitle">Review confirmed reservations, inspect payment receipts, or cancel individual seats.</div>',
        unsafe_allow_html=True,
    )

    ok, res = api_request("GET", "/passenger/bookings")
    if not ok:
        st.error(res)
        return

    bookings = res.get("bookings", [])
    if not bookings:
        st.info("No active bookings found under your account.")
    else:
        for bkg in bookings:
            bid = bkg["booking_id"]
            active_seats = bkg.get("seat_numbers", [])
            with st.container():
                st.markdown(
                    f"""
                    <div class="flight-card">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
                            <div>
                                <span class="badge">{bkg.get('status')}</span>
                                <div style="font-size:1.05rem; font-weight:600; color:#16263B; margin-top:0.35rem;">
                                    {bid} &middot; {bkg.get('flight_id')} &mdash; {bkg.get('departure_date')}
                                </div>
                                <div style="font-size:0.86rem; color:#5F6368; margin-top:0.2rem;">
                                    Cabin: {bkg.get('seat_type')} &middot; Active Seats: {', '.join(str(s) for s in active_seats) or 'None'} &middot;
                                    Payment ID: {bkg.get('payment_id')}
                                </div>
                            </div>
                            <div style="text-align:right;">
                                <div class="flight-meta">Current Fare</div>
                                <div class="flight-price">{format_inr(bkg.get('total_price', 0))}</div>
                                <div style="font-size:0.82rem; color:#5F6368;">Refunded: {format_inr(bkg.get('total_refund', 0))}</div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                with st.expander(f"Manage Reservation {bid}"):
                    pax = bkg.get("passengers", [])
                    if pax:
                        st.dataframe(pd.DataFrame(pax), use_container_width=True, hide_index=True)

                    if active_seats:
                        st.markdown("**Cancel Tickets**")
                        seats_to_cancel = st.multiselect(
                            "Select seat(s) to cancel",
                            options=active_seats,
                            key=f"cancel_seats_{bid}",
                        )
                        if st.button("Confirm Cancellation", key=f"cancel_btn_{bid}", type="primary"):
                            if not seats_to_cancel:
                                st.error("Select at least one seat to cancel.")
                            else:
                                c_ok, c_res = api_request(
                                    "POST",
                                    f"/passenger/bookings/{bid}/cancel",
                                    json_body={"seat_numbers": [int(s) for s in seats_to_cancel]},
                                )
                                if c_ok:
                                    st.success(
                                        f"Cancelled seats {c_res['cancelled_seats']}. "
                                        f"Refund issued: {format_inr(c_res['total_refund'])} "
                                        f"({c_res['days_before_flight']} days before departure)."
                                    )
                                    st.rerun()
                                else:
                                    st.error(c_res)

                    if bkg.get("cancellation_history"):
                        st.markdown("**Cancellation History**")
                        st.json(bkg["cancellation_history"])

    st.markdown('<hr class="gold-rule">', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Lookup Booking by ID")
        bid_lookup = st.text_input("Booking ID", placeholder="BKG-...")
        if st.button("Retrieve Booking"):
            ok, data = api_request("GET", f"/passenger/bookings/{bid_lookup.strip()}")
            if ok:
                st.json(data)
            else:
                st.error(data)
    with c2:
        st.markdown("#### Lookup Payment Receipt")
        pid_lookup = st.text_input("Payment ID", placeholder="PAY-...")
        if st.button("Retrieve Payment"):
            ok, data = api_request("GET", f"/passenger/payments/{pid_lookup.strip()}")
            if ok:
                st.json(data)
            else:
                st.error(data)


# =============================================================================
# ADMINISTRATOR PORTAL (flight_update, fest_admin, passenger_module.admin_router)
# =============================================================================

def render_admin_login() -> None:
    st.markdown('<div class="page-title">Administrator Portal</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="page-subtitle">Enter the Admin ID and Access Key generated in the backend server terminal.</div>',
        unsafe_allow_html=True,
    )

    with st.form("admin_login_form"):
        admin_id = st.text_input("Admin ID", placeholder="ADM-XXXXXX")
        access_key = st.text_input("Access Key", type="password")
        submit = st.form_submit_button("Authenticate", type="primary")

    if submit:
        ok, res = api_request(
            "POST",
            "/admin/auth/verify",
            json_body={"admin_id": admin_id.strip(), "access_key": access_key.strip()},
        )
        if ok and res.get("authenticated"):
            st.session_state["admin_logged_in"] = True
            st.session_state["admin_id"] = admin_id.strip()
            st.session_state["admin_key"] = access_key.strip()
            st.rerun()
        else:
            st.error(res)


def render_admin_dashboard() -> None:
    st.markdown('<div class="page-title">Administrator Console</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="page-subtitle">Authenticated Session: {st.session_state["admin_id"]}</div>',
        unsafe_allow_html=True,
    )

    tab_flights, tab_holidays, tab_bookings, tab_payments = st.tabs(
        ["Flights", "Holiday Dates", "Booking Records", "Payment Records"]
    )

    # --- TAB 1: FLIGHTS (flight_update.py) ---
    with tab_flights:
        c1, c2, c3 = st.columns(3)
        with c1:
            f_origin = st.selectbox("Filter Origin", ["All"] + CITIES, key="adm_orig")
        with c2:
            f_dest = st.selectbox("Filter Destination", ["All"] + CITIES, key="adm_dest")
        with c3:
            f_airline = st.text_input("Filter Airline", placeholder="Optional", key="adm_air")

        params = {}
        if f_origin != "All":
            params["origin"] = f_origin
        if f_dest != "All":
            params["destination"] = f_dest
        if f_airline.strip():
            params["airline"] = f_airline.strip()

        ok, flights_data = api_request("GET", "/admin/flights", params=params, as_admin=True)
        if ok:
            rows = list(flights_data.values()) if isinstance(flights_data, dict) else []
            st.metric("Matching Flights", len(rows))
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.error(flights_data)

        st.markdown('<hr class="gold-rule">', unsafe_allow_html=True)
        sub_add, sub_patch, sub_del = st.tabs(["Add Flight", "Update Flight", "Delete Flight"])

        with sub_add:
            with st.form("admin_add_flight"):
                a1, a2, a3 = st.columns(3)
                with a1:
                    fid = st.text_input("Flight ID", placeholder="FLIGHT-225")
                    airline = st.text_input("Airline", placeholder="Air India")
                    origin = st.selectbox("Origin", CITIES, key="add_fl_orig")
                    dest = st.selectbox("Destination", CITIES, index=1, key="add_fl_dest")
                with a2:
                    dep_t = st.text_input("Departure Time (HH:MM)", value="08:00")
                    arr_t = st.text_input("Arrival Time (HH:MM)", value="10:00")
                    duration = st.text_input("Duration", value="2h 00m")
                    layover = st.text_input("Layover", value="Direct Flight")
                with a3:
                    eco = st.number_input("Economy Seats", min_value=0, value=150)
                    bus = st.number_input("Business Seats", min_value=0, value=20)
                    base_price = st.number_input("Base Price (INR)", min_value=0.0, value=5500.0, step=100.0)
                add_btn = st.form_submit_button("Add Flight", type="primary")
            if add_btn:
                payload = {
                    "flight_id": fid.strip().upper(),
                    "airline": airline.strip(),
                    "origin": origin,
                    "destination": dest,
                    "departure_time": dep_t.strip(),
                    "arrival_time": arr_t.strip(),
                    "available_seats_economy": int(eco),
                    "available_seats_business": int(bus),
                    "base_price": float(base_price),
                    "layover": layover.strip(),
                    "duration": duration.strip(),
                }
                ok, res = api_request("POST", "/admin/flights", json_body=payload, as_admin=True)
                if ok:
                    st.success(res.get("message", "Flight added."))
                    st.rerun()
                else:
                    st.error(res)

        with sub_patch:
            with st.form("admin_patch_flight"):
                target_fid = st.text_input("Target Flight ID", placeholder="FLIGHT-001")
                p1, p2, p3 = st.columns(3)
                with p1:
                    u_airline = st.text_input("New Airline (optional)")
                    u_dep = st.text_input("New Departure Time (optional)")
                    u_arr = st.text_input("New Arrival Time (optional)")
                with p2:
                    u_price = st.text_input("New Base Price (optional)")
                    u_eco = st.text_input("New Economy Seats (optional)")
                    u_bus = st.text_input("New Business Seats (optional)")
                with p3:
                    u_layover = st.text_input("New Layover (optional)")
                    u_dur = st.text_input("New Duration (optional)")
                patch_btn = st.form_submit_button("Update Flight", type="primary")
            if patch_btn:
                updates: Dict[str, Any] = {}
                if u_airline.strip():
                    updates["airline"] = u_airline.strip()
                if u_dep.strip():
                    updates["departure_time"] = u_dep.strip()
                if u_arr.strip():
                    updates["arrival_time"] = u_arr.strip()
                if u_layover.strip():
                    updates["layover"] = u_layover.strip()
                if u_dur.strip():
                    updates["duration"] = u_dur.strip()
                try:
                    if u_price.strip():
                        updates["base_price"] = float(u_price.strip())
                    if u_eco.strip():
                        updates["available_seats_economy"] = int(u_eco.strip())
                    if u_bus.strip():
                        updates["available_seats_business"] = int(u_bus.strip())
                except ValueError:
                    st.error("Numeric fields must be valid numbers.")
                    updates = {}

                if updates and target_fid.strip():
                    ok, res = api_request(
                        "PATCH",
                        f"/admin/flights/{target_fid.strip().upper()}",
                        json_body=updates,
                        as_admin=True,
                    )
                    if ok:
                        st.success(res.get("message", "Flight updated."))
                        st.rerun()
                    else:
                        st.error(res)
                elif not target_fid.strip():
                    st.error("Enter a Flight ID.")

        with sub_del:
            with st.form("admin_delete_flight"):
                del_fid = st.text_input("Flight ID to Delete", placeholder="FLIGHT-225")
                del_btn = st.form_submit_button("Delete Flight", type="primary")
            if del_btn and del_fid.strip():
                ok, res = api_request(
                    "DELETE",
                    f"/admin/flights/{del_fid.strip().upper()}",
                    as_admin=True,
                )
                if ok:
                    st.success(res.get("message", "Flight deleted."))
                    st.rerun()
                else:
                    st.error(res)

    # --- TAB 2: HOLIDAY DATES (fest_admin.py) ---
    with tab_holidays:
        ok, holidays = api_request("GET", "/admin/holidays/all_holidays", as_admin=True)
        if ok and isinstance(holidays, dict):
            rows = [
                {
                    "Holiday": name,
                    "Dates (DD/MM)": ", ".join(f"{d[0]:02d}/{d[1]:02d}" for d in pairs),
                    "Total Days": len(pairs),
                }
                for name, pairs in holidays.items()
            ]
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                st.info("No holiday dates configured.")
        else:
            st.error(holidays)

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### Add or Update Holiday")
            with st.form("admin_add_holiday"):
                h_name = st.text_input("Holiday Name", placeholder="e.g., holi")
                h_dates_raw = st.text_input(
                    "Dates as DD-MM (comma separated)",
                    placeholder="14-03, 15-03",
                )
                h_overwrite = st.checkbox("Overwrite existing dates for this holiday", value=False)
                h_submit = st.form_submit_button("Save Holiday", type="primary")
            if h_submit:
                try:
                    pairs = []
                    for chunk in h_dates_raw.split(","):
                        chunk = chunk.strip()
                        if not chunk:
                            continue
                        d_str, m_str = chunk.split("-")
                        pairs.append([int(d_str), int(m_str)])
                    if not h_name.strip() or not pairs:
                        raise ValueError("Provide a holiday name and at least one DD-MM date.")
                except ValueError:
                    st.error("Enter valid dates in DD-MM format separated by commas.")
                else:
                    ok, res = api_request(
                        "POST",
                        "/admin/holidays/holidays_post",
                        params={"overwrite": h_overwrite},
                        json_body={"name": h_name.strip().lower(), "dates": pairs},
                        as_admin=True,
                    )
                    if ok:
                        st.success(res.get("message", "Holiday saved."))
                        st.rerun()
                    else:
                        st.error(res)

        with c2:
            st.markdown("#### Remove Holiday or Single Date")
            with st.form("admin_del_holiday"):
                d_name = st.text_input("Holiday Name to Remove", placeholder="e.g., diwali")
                d_single = st.checkbox("Remove only a specific date", value=False)
                dc1, dc2 = st.columns(2)
                with dc1:
                    d_day = st.number_input("Day", min_value=1, max_value=31, value=1)
                with dc2:
                    d_month = st.number_input("Month", min_value=1, max_value=12, value=11)
                d_submit = st.form_submit_button("Remove", type="primary")
            if d_submit and d_name.strip():
                params = {"day": int(d_day), "month": int(d_month)} if d_single else None
                ok, res = api_request(
                    "DELETE",
                    f"/admin/holidays/holidays_delete/{d_name.strip().lower()}",
                    params=params,
                    as_admin=True,
                )
                if ok:
                    st.success(res.get("message", "Removed."))
                    st.rerun()
                else:
                    st.error(res)

    # --- TAB 3: BOOKING RECORDS (passenger_module.admin_router) ---
    with tab_bookings:
        status_filter = st.selectbox(
            "Filter by Status",
            ["All", "CONFIRMED", "PARTIALLY_CANCELLED", "CANCELLED"],
            key="adm_bkg_status",
        )
        params = {} if status_filter == "All" else {"booking_status": status_filter}
        ok, res = api_request("GET", "/admin/booking-records", params=params, as_admin=True)
        if ok:
            records = res.get("bookings", [])
            st.metric("Total Booking Records", res.get("total_records", len(records)))
            if records:
                summary_rows = [
                    {
                        "Booking ID": r.get("booking_id"),
                        "Username": r.get("username"),
                        "Flight": r.get("flight_id"),
                        "Date": r.get("departure_date"),
                        "Cabin": r.get("seat_type"),
                        "Pax": r.get("passenger_count"),
                        "Seats": ", ".join(str(s) for s in r.get("seat_numbers", [])),
                        "Total (INR)": r.get("total_price"),
                        "Refund (INR)": r.get("total_refund", 0),
                        "Status": r.get("status"),
                    }
                    for r in records
                ]
                st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

                inspect_id = st.selectbox(
                    "Inspect Full Booking Record",
                    options=[r["booking_id"] for r in records],
                )
                if st.button("Load Booking Record"):
                    d_ok, d_res = api_request(
                        "GET",
                        f"/admin/booking-records/{inspect_id}",
                        as_admin=True,
                    )
                    if d_ok:
                        st.json(d_res)
                    else:
                        st.error(d_res)
        else:
            st.error(res)

    # --- TAB 4: PAYMENT RECORDS (passenger_module.admin_router) ---
    with tab_payments:
        pay_filter = st.selectbox(
            "Filter by Status",
            ["All", "SUCCESS", "FAILED", "PARTIALLY_REFUNDED", "REFUNDED"],
            key="adm_pay_status",
        )
        params = {} if pay_filter == "All" else {"payment_status": pay_filter}
        ok, res = api_request("GET", "/admin/payment-records", params=params, as_admin=True)
        if ok:
            payments = res.get("payments", [])
            st.metric("Total Payment Records", res.get("total_records", len(payments)))
            if payments:
                p_rows = [
                    {
                        "Payment ID": p.get("payment_id"),
                        "Booking ID": p.get("booking_id"),
                        "Username": p.get("username"),
                        "Method": p.get("payment_method"),
                        "Amount (INR)": p.get("amount"),
                        "Refunded (INR)": p.get("refunded_amount", 0),
                        "Status": p.get("status"),
                        "Timestamp": p.get("created_at"),
                    }
                    for p in payments
                ]
                st.dataframe(pd.DataFrame(p_rows), use_container_width=True, hide_index=True)

                inspect_pid = st.selectbox(
                    "Inspect Full Payment Record",
                    options=[p["payment_id"] for p in payments],
                )
                if st.button("Load Payment Record"):
                    p_ok, p_res = api_request(
                        "GET",
                        f"/admin/payment-records/{inspect_pid}",
                        as_admin=True,
                    )
                    if p_ok:
                        st.json(p_res)
                    else:
                        st.error(p_res)
        else:
            st.error(res)


# =============================================================================
# MAIN APPLICATION SHELL
# =============================================================================

def main() -> None:
    inject_styles()
    init_state()

    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 0.4rem 0 1rem 0; border-bottom: 1px solid rgba(154,123,79,0.45); margin-bottom: 1.2rem;">
                <div style="font-family:'Cormorant Garamond', Georgia, serif; font-size:1.55rem; font-weight:600; letter-spacing:0.03em; color:#F7F5F0;">
                    Flight Booking System
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        portal = st.radio("Portal", ["Member Portal", "Administrator Portal"], index=0)

        if portal == "Member Portal" and st.session_state["member_logged_in"]:
            st.markdown("---")
            st.caption(f"Signed in as: {st.session_state['member_username']}")
            nav = st.radio(
                "Navigation",
                ["Book a Flight", "My Bookings & Cancellations"],
                index=0 if st.session_state["member_section"] == "Book a Flight" else 1,
            )
            st.session_state["member_section"] = nav

            if st.button("Sign Out", use_container_width=True):
                st.session_state["member_logged_in"] = False
                st.session_state["member_username"] = ""
                reset_booking_flow()
                st.rerun()

        if portal == "Administrator Portal" and st.session_state["admin_logged_in"]:
            st.markdown("---")
            st.caption(f"Admin Session: {st.session_state['admin_id']}")
            if st.button("End Admin Session", use_container_width=True):
                st.session_state["admin_logged_in"] = False
                st.session_state["admin_id"] = ""
                st.session_state["admin_key"] = ""
                st.rerun()

    if portal == "Member Portal":
        if not st.session_state["member_logged_in"]:
            render_member_auth()
        elif st.session_state["member_section"] == "Book a Flight":
            st.markdown('<div class="page-title">Flight Reservation</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="page-subtitle">Complete each step in order to confirm your itinerary.</div>',
                unsafe_allow_html=True,
            )
            step = st.session_state["booking_step"]
            render_stepper(step)
            if step == 1:
                render_step_1_search()
            elif step == 2:
                render_step_2_passengers()
            elif step == 3:
                render_step_3_seats()
            elif step == 4:
                render_step_4_review_payment()
            elif step == 5:
                render_step_5_confirmation()
        else:
            render_member_bookings()
    else:
        if not st.session_state["admin_logged_in"]:
            render_admin_login()
        else:
            render_admin_dashboard()


if __name__ == "__main__":
    main()