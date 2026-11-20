# Aero Luxe | Flight Booking System & Fleet Management

Aero Luxe is an end-to-end, full-stack airline reservation and fleet operations system. It combines a FastAPI backend architecture with an editorial, architectural Streamlit frontend. The system manages everyday regular flight schedules across major domestic and international hubs, dynamic algorithmic fare calculations, interactive cabin seat reservations, mock payment gateways, partial ticket cancellations with tiered refunds, and a secure administrator control room.

---

## 1. System Architecture & Core Capabilities

```
+-----------------------------------------------------------------------------------+
|                           STREAMLIT FRONTEND (app.py)                             |
|  - Classic Editorial & Architectural Aesthetic (Anti-AI-Slop Compliant)           |
|  - Flight Search & Dynamic Tariff Breakdown                                       |
|  - Passenger Manifest & Visual Cabin Seat Selection                               |
|  - Mock Payment Settlement & Boarding Pass Confirmation                           |
|  - Passenger Dashboard with Partial & Full Ticket Cancellation                    |
|  - Ephemeral Administrator Command Console                                        |
+-----------------------------------------------------------------------------------+
                                        |
               +------------------------+------------------------+
               |                                                 |
               v                                                 v
+-------------------------------+               +-----------------------------------+
|       BUSINESS LOGIC          |               |       FASTAPI BACKEND APIS        |
|  - dynamicprice.py            |               |  - main.py                        |
|  - flight_search_engine.py    |               |  - flight_search_engine.py        |
|  - cancellation_API.py        |               |  - passenger_module.py            |
|  - password_answer_hashing.py |               |  - cancellation_API.py            |
|  - fest_admin.py              |               |  - fest_admin.py                  |
|  - flight_update.py           |               |  - flight_update.py               |
+-------------------------------+               +-----------------------------------+
               |                                                 |
               +------------------------+------------------------+
                                        |
                                        v
+-----------------------------------------------------------------------------------+
|                             JSON PERSISTENCE LEDGERS                              |
|  - flight_database.json    : 224+ scheduled flights across 8 major hubs           |
|  - seat_availability.json  : Daily cabin seat inventory (72 dates)                |
|  - bookings.json           : Confirmed reservations and cancellation logs         |
|  - payments.json           : Financial transaction audit ledger                   |
|  - userdata.json           : Salted SHA-256 hashed passenger credentials          |
|  - holiday_dates.json      : Festival calendar driving dynamic surge pricing      |
|  - user_data.json          : Active and completed checkout intents                |
+-----------------------------------------------------------------------------------+
```

---

## 2. Directory & File Inventory

| File | Type | Description |
| :--- | :--- | :--- |
| `app.py` | Frontend | Comprehensive Streamlit application featuring luxury aviation UI, passenger workflows, and administrator portal. |
| `main.py` | Backend | Central FastAPI server mounting search, auth, passenger checkout, admin, and cancellation routers. |
| `booking_models.py` | Models | Pydantic data schemas for flight searches, flight cards, cabin types, passenger categories, and baggage allowances. |
| `dynamicprice.py` | Pricing Logic | Dynamic fare pricing algorithm incorporating lead days, weekend surges, holiday dates, student rates, and cabin multipliers. |
| `flight_search_engine.py` | Search Engine | Flight search routing querying flight and seat databases. |
| `passenger_module.py` | Checkout API | Passenger manifest registration, seat conflict validation, mock payment confirmation, and booking persistence. |
| `password_answer_hashing_integration.py` | Security | Salted SHA-256 credentials hashing, registration, login, and security question password recovery. |
| `cancellation_API.py` | Cancellation API | Partial and full ticket cancellation engine with tiered refund calculation and automated seat release. |
| `fest_admin.py` | Holiday API | Administrator endpoints for viewing, adding, and updating festival calendar dates. |
| `flight_update.py` | Fleet API | Administrator endpoints for editing flights and adding new scheduled flights across all dates. |
| `flight_database.json` | Database | Fleet catalog with 224+ daily flights connecting Mumbai, Delhi, Bangalore, Dubai, London, Tokyo, Beijing, and Sydney. |
| `seat_availability.json` | Database | Date-keyed inventory of available and booked seats for Economy and Business cabins across 72 departure dates. |
| `bookings.json` | Database | Immutable ledger of confirmed bookings, allocated seat numbers, and cancellation histories. |
| `payments.json` | Database | Financial transaction audit ledger of mock payments, refunds, and payment methods. |
| `userdata.json` | Database | Registered user accounts with salted SHA-256 hashed passwords and hashed security answers. |
| `holiday_dates.json` | Database | Calendar of festivals (Diwali, Christmas, Black Friday, etc.) that trigger dynamic festive multipliers. |
| `user_data.json` | Database | Session store for active checkout intents and passenger details. |

---

## 3. Dynamic Pricing & Refund Policies

### Dynamic Fare Algorithm (`dynamicprice.py`)
Base ticket prices are adjusted in real time based on five key variables:
1. **Lead Time (Days before Departure)**:
   * Less than 10 days: 1.5x surge (+50%)
   * 10 to 30 days: 1.1x surge (+10%)
   * Greater than 30 days: 1.0x (standard base fare)
2. **Weekend & Festive Multipliers**:
   * Weekend departure: 1.3x (+30%)
   * Festive date (matching `holiday_dates.json`): 1.5x (+50%)
   * Both Festive and Weekend: 1.75x (+75%)
3. **Cabin Class Multiplier**:
   * Economy Class: 1.0x
   * Business Class: 2.5x
4. **Passenger Category & Baggage Allowance**:
   * Normal Passenger: Standard fare, 15 kg check-in + 7 kg cabin baggage.
   * Student Passenger: 1.05x base adjustment, augmented 25 kg check-in + 7 kg cabin baggage.

### Tiered Cancellation Refund Schedule (`cancellation_API.py`)
Refunds are calculated per cancelled seat based on the days remaining until departure:

$$\text{Refund Amount} = \left(\frac{\text{Original Total Fare}}{\text{Original Passenger Count}}\right) \times \text{Refund Percentage}$$

| Days Until Departure | Refund Percentage | Example (₹6,000 Fare) |
| :--- | :--- | :--- |
| **0 to 4 Days** | **20%** | ₹1,200 Refund |
| **5 to 15 Days** | **40%** | ₹2,400 Refund |
| **16 to 30 Days** | **60%** | ₹3,600 Refund |
| **> 30 Days** | **80%** | ₹4,800 Refund |

*Note: Partial cancellations are supported. If a passenger books 4 seats, they can choose to cancel 1, 2, or 3 seats. The cancelled seats are released back to `seat_availability.json` immediately.*

---

## 4. Security Architecture & Zero-Leak Isolation

1. **Strict User Isolation**:
   * Passengers can only view, download, or cancel bookings tied strictly to their authenticated username (`booking["username"].lower() == current_user.lower()`).
   * No passenger can inspect or cancel reservations belonging to another account.
2. **Salted SHA-256 Hashing**:
   * Passwords and security recovery answers are hashed using a static cryptographic salt (`secure_salt_prefix_<string>_secure_salt_suffix`) before saving to `userdata.json`. Plaintext passwords are never stored.
   * Password complexity requires at least 8 characters, 1 uppercase letter, and 1 special symbol.
3. **Ephemeral Startup Administrator Credentials**:
   * There is no static hardcoded administrator username in the database.
   * When the server or Streamlit application boots, it automatically generates a fresh Administrator ID (`admin_<hex>`) and a 14-character high-entropy access key.
   * Credentials are printed to the backend console on startup and stored in a process-bound lockfile (`.admin_ephemeral.json`, chmod `0600`).
   * Upon restarting the server, the previous administrator credentials expire automatically.
   * Regular user registration explicitly prohibits any username starting with `admin`.

---

## 5. Design Philosophy (Anti-AI-Slop Compliant)

The frontend application (`app.py`) follows strict architectural guidelines to eliminate generic AI aesthetic tropes:
* **No Harsh Gradients**: Flat, confident surfaces with monochromatic tonal depth.
* **No Lucide Icon Spam**: Typography and layout hierarchy lead the interface.
* **Calibrated Canvas**: Off-white Alabaster (`#F8F7F4`) and warm stone (`#FAF9F7`) instead of blinding `#FFFFFF`. Deep warm espresso (`#1A1816`) instead of pitch black `#000000`.
* **Disciplined Palette**: Charcoal base, warm stone surfaces, and muted champagne bronze (`#8A6731`) accents.
* **No Drop Shadows**: Structural 1px architectural hairline borders (`#E2DFD8`).
* **Crisp Geometry**: Sharp 2px to 4px borders rather than balloon rounded pills.
* **Typographic Rigor**: `Playfair Display` for editorial headings paired with `Plus Jakarta Sans` for clean data display.
* **Real Working Interface**: Live dynamic flight cards, interactive cabin seat map, mock payment gateway, transparent refund calculations, and full Terms of Service & Privacy Policy routes.

---

## 6. Installation & Execution

### Prerequisites
* Python 3.10+
* Virtual environment (`venv`)

### Setup Environment
```bash
# Navigate to project directory
cd /home/hrishit/Flight_Booking_System

# Activate virtual environment
source .venv/bin/activate

# Install dependencies
pip install streamlit fastapi uvicorn pydantic requests
```

### Running the Streamlit Frontend
```bash
streamlit run app.py
```
* The application will open in your browser at `http://localhost:8501`.
* Check your terminal console on boot to view the ephemeral Administrator credentials generated for the session.

### Running the FastAPI Backend (Optional)
If running the REST API alongside the frontend:
```bash
uvicorn main:app --reload --port 8000
```
* Interactive API Documentation (Swagger UI): `http://127.0.0.1:8000/docs`
* ReDoc UI: `http://127.0.0.1:8000/redoc`

---

## 7. User & Administrator Walkthrough

### Passenger Flow
1. **Search**: Select origin and destination hubs, departure date, passenger count (1-9), passenger category (Normal or Student), and cabin class (Economy or Business).
2. **Review Fares**: Compare flight cards with transparent dynamic fare breakdowns, flight durations, layovers, and baggage allowances.
3. **Register / Authenticate**: Log in or create an account with security recovery questions.
4. **Manifest Entry**: Provide full legal names, ages, and genders for each passenger.
5. **Seat Selection**: Select seats on the cabin map. Occupied seats are locked.
6. **Payment**: Select a mock payment channel (UPI, Card, Net Banking, Wallet) and verify the transaction.
7. **Manage Reservations**: Access "My Bookings" to view tickets, review passenger manifests, and execute partial or full cancellations with instant refund computation.

### Administrator Flow
1. **Authenticate**: Open the "Administrator Portal" navigation tab and enter the ephemeral credentials printed in the backend console.
2. **Fleet Operations**: View all 224+ scheduled flights, edit departure/arrival timings and base fares, or register a new flight (automatically initializes seat inventory across all 72 dates).
3. **Festival Management**: Add or remove festival dates (e.g. Diwali, Christmas, Black Friday) to control surge pricing dates.
4. **Audit Ledgers**: Inspect global passenger booking records and review the financial transaction ledger.
