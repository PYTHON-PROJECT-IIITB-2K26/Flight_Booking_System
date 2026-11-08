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

