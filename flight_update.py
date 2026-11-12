from fastapi import APIRouter, HTTPException
import json
import os

from pydantic import BaseModel

router = APIRouter(prefix="/admin", tags=["Admin: Flight Management"])

class FlightModel(BaseModel):
    flight_id: str
    airline: str
    origin: str
    destination: str
    departure_time: str
    arrival_time: str
    available_seats_economy: int
    available_seats_business: int
    base_price: float
    layover: str
    duration: str

class FlightUpdateModel(BaseModel):
    airline: Optional[str] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    departure_time: Optional[str] = None
    arrival_time: Optional[str] = None
    available_seats_economy: Optional[int] = None
    available_seats_business: Optional[int] = None
    base_price: Optional[float] = None
    layover: Optional[str] = None
    duration: Optional[str] = None

BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
FLIGHT_DATABASE_PATH = os.path.join(BASE_FOLDER, "flight_database.json")
SEAT_AVAILABILITY_PATH = os.path.join(BASE_FOLDER, "seat_availability.json")

def load_flight_database():
    if not os.path.exists(FLIGHT_DATABASE_PATH):
        raise HTTPException(status_code=500, detail="Flight database not found.")
    with open(FLIGHT_DATABASE_PATH, "r", encoding="utf-8") as file:
        return json.load(file)

def load_seat_availability():
    if not os.path.exists(SEAT_AVAILABILITY_PATH):
        raise HTTPException(status_code=500, detail="Seat availability not found.")
    with open(SEAT_AVAILABILITY_PATH, "r", encoding="utf-8") as file:
        return json.load(file)

def save_flight_database(data):
    with open(FLIGHT_DATABASE_PATH, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)

def save_seat_availability(data):
    with open(SEAT_AVAILABILITY_PATH, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)

@router.get("/flights/{flight_id}", summary="View a flight by its ID")
def get_flight(flight_id: str):
    flights_db = load_flight_database()
    for key, flight in flights_db.items():
        if flight.get("flight_id") == flight_id:
            return flight
    raise HTTPException(status_code=404, detail="Flight not found")

@router.post("/flights", summary="Add a new flight")
def add_flight(flight: FlightModel):
    flights_db = load_flight_database()
    
    for key, existing_flight in flights_db.items():
        if existing_flight.get("flight_id") == flight.flight_id:
            raise HTTPException(status_code=400, detail="Flight ID already exists")
            
    new_key = str(max([int(k) for k in flights_db.keys()] + [0]) + 1)
    
    flights_db[new_key] = flight.dict()
    save_flight_database(flights_db)
    
    seats_db = load_seat_availability()
    for date_key in seats_db.keys():
        seats_db[date_key][flight.flight_id] = {
            "available_seats_economy": flight.available_seats_economy,
            "available_seats_business": flight.available_seats_business
        }
    save_seat_availability(seats_db)
    
    return {"message": "Flight added successfully", "flight_id": flight.flight_id}

@router.delete("/flights/{flight_id}", summary="Delete an existing flight")
def delete_flight(flight_id: str):
    flights_db = load_flight_database()
    flight_key_to_delete = None
    
    for key, flight in flights_db.items():
        if flight.get("flight_id") == flight_id:
            flight_key_to_delete = key
            break
            
    if not flight_key_to_delete:
        raise HTTPException(status_code=404, detail="Flight not found")
        
    del flights_db[flight_key_to_delete]
    save_flight_database(flights_db)
    
    seats_db = load_seat_availability()
    for date_key in seats_db:
        if flight_id in seats_db[date_key]:
            del seats_db[date_key][flight_id]
    save_seat_availability(seats_db)
    
    return {"message": f"Flight {flight_id} deleted successfully"}

@router.patch("/flights/{flight_id}", summary="Change specific flight details")
def update_flight(flight_id: str, updates: FlightUpdateModel):
    flights_db = load_flight_database()
    flight_key_to_update = None
    
    for key, flight in flights_db.items():
        if flight.get("flight_id") == flight_id:
            flight_key_to_update = key
            break
            
    if not flight_key_to_update:
        raise HTTPException(status_code=404, detail="Flight not found")
        
    update_data = updates.dict(exclude_unset=True)
    flights_db[flight_key_to_update].update(update_data)
    save_flight_database(flights_db)
    
    if "available_seats_economy" in update_data or "available_seats_business" in update_data:
        seats_db = load_seat_availability()
        for date_key in seats_db:
            if flight_id in seats_db[date_key]:
                if "available_seats_economy" in update_data:
                    seats_db[date_key][flight_id]["available_seats_economy"] = update_data["available_seats_economy"]
                if "available_seats_business" in update_data:
                    seats_db[date_key][flight_id]["available_seats_business"] = update_data["available_seats_business"]
        save_seat_availability(seats_db)
        
    return {"message": f"Flight {flight_id} updated successfully", "flight": flights_db[flight_key_to_update]}