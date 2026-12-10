from fastapi import APIRouter, HTTPException, Query, Response, status
import json
import os
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, model_validator

router = APIRouter(prefix="/admin", tags=["Admin: Flight Management"])


class FlightModel(BaseModel):
    flight_id: str = Field(..., description="Unique flight identifier (e.g., FLIGHT-001)")
    airline: str = Field(..., description="Airline name")
    origin: str = Field(..., description="Origin city/airport")
    destination: str = Field(..., description="Destination city/airport")
    departure_time: str = Field(..., description="Departure time in HH:MM format")
    arrival_time: str = Field(..., description="Arrival time in HH:MM format")
    available_seats_economy: int = Field(..., ge=0, description="Available economy seats")
    available_seats_business: int = Field(..., ge=0, description="Available business seats")
    base_price: float = Field(..., ge=0.0, description="Base ticket price")
    layover: str = Field(..., description="Layover details or 'Direct Flight'")
    duration: str = Field(..., description="Flight duration (e.g., '1h 45m')")

    @model_validator(mode="after")
    def validate_route(self):
        if self.origin.strip().lower() == self.destination.strip().lower():
            raise ValueError("Origin and destination cannot be the same.")
        return self


class FlightUpdateModel(BaseModel):
    airline: Optional[str] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    departure_time: Optional[str] = None
    arrival_time: Optional[str] = None
    available_seats_economy: Optional[int] = Field(None, ge=0)
    available_seats_business: Optional[int] = Field(None, ge=0)
    base_price: Optional[float] = Field(None, ge=0.0)
    layover: Optional[str] = None
    duration: Optional[str] = None

    @model_validator(mode="after")
    def validate_route_update(self):
        if self.origin and self.destination:
            if self.origin.strip().lower() == self.destination.strip().lower():
                raise ValueError("Origin and destination cannot be the same.")
        return self


BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
FLIGHT_DATABASE_PATH = os.path.join(BASE_FOLDER, "flight_database.json")
SEAT_AVAILABILITY_PATH = os.path.join(BASE_FOLDER, "seat_availability.json")


def _dump_model(model: BaseModel, **kwargs) -> Dict[str, Any]:
    """Compatibility helper supporting both Pydantic v1 (dict) and Pydantic v2 (model_dump)."""
    if hasattr(model, "model_dump"):
        return model.model_dump(**kwargs)
    return model.dict(**kwargs)


def load_flight_database() -> Dict[str, Any]:
    if not os.path.exists(FLIGHT_DATABASE_PATH):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Flight database not found.",
        )
    try:
        with open(FLIGHT_DATABASE_PATH, "r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Corrupted flight_database.json file.",
        )


def load_seat_availability() -> Dict[str, Any]:
    if not os.path.exists(SEAT_AVAILABILITY_PATH):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Seat availability not found.",
        )
    try:
        with open(SEAT_AVAILABILITY_PATH, "r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Corrupted seat_availability.json file.",
        )


def save_flight_database(data: Dict[str, Any]) -> None:
    with open(FLIGHT_DATABASE_PATH, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def save_seat_availability(data: Dict[str, Any]) -> None:
    with open(SEAT_AVAILABILITY_PATH, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


@router.get("/flights", summary="View all flights")
def get_all_flights(
    origin: Optional[str] = Query(None, description="Filter by origin city"),
    destination: Optional[str] = Query(None, description="Filter by destination city"),
    airline: Optional[str] = Query(None, description="Filter by airline name"),
):
    flights_db = load_flight_database()
    result = flights_db

    if origin or destination or airline:
        filtered = {}
        for key, flight in flights_db.items():
            if origin and flight.get("origin", "").strip().lower() != origin.strip().lower():
                continue
            if destination and flight.get("destination", "").strip().lower() != destination.strip().lower():
                continue
            if airline and flight.get("airline", "").strip().lower() != airline.strip().lower():
                continue
            filtered[key] = flight
        result = filtered

    return result


@router.get("/flights/{flight_id}", summary="View a flight by its ID")
def get_flight(flight_id: str):
    flight_id_clean = flight_id.strip()
    flights_db = load_flight_database()
    for key, flight in flights_db.items():
        if str(flight.get("flight_id", "")).strip().lower() == flight_id_clean.lower():
            return flight
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flight not found")


@router.post("/flights", summary="Add a new flight", status_code=status.HTTP_201_CREATED)
def add_flight(flight: FlightModel):
    flights_db = load_flight_database()
    flight_id_clean = flight.flight_id.strip()

    for key, existing_flight in flights_db.items():
        if str(existing_flight.get("flight_id", "")).strip().lower() == flight_id_clean.lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Flight ID '{flight.flight_id}' already exists",
            )

    # Safely generate new integer key even if non-numeric keys exist
    numeric_keys = [int(k) for k in flights_db.keys() if k.isdigit()]
    new_key = str(max(numeric_keys + [0]) + 1)

    flight_dict = _dump_model(flight)
    flight_dict["flight_id"] = flight_id_clean
    flights_db[new_key] = flight_dict
    save_flight_database(flights_db)

    # Sync seat availability across all dates
    seats_db = load_seat_availability()
    for date_key, flight_seats in seats_db.items():
        if isinstance(flight_seats, dict):
            flight_seats[flight_id_clean] = {
                "available_seats_economy": flight.available_seats_economy,
                "available_seats_business": flight.available_seats_business,
            }
    save_seat_availability(seats_db)

    return {
        "message": "Flight added successfully",
        "key": new_key,
        "flight_id": flight_id_clean,
    }


@router.delete("/flights/{flight_id}", summary="Delete an existing flight", status_code=status.HTTP_204_NO_CONTENT)
def delete_flight(flight_id: str):
    flight_id_clean = flight_id.strip()
    flights_db = load_flight_database()
    flight_key_to_delete = None

    for key, flight in flights_db.items():
        if str(flight.get("flight_id", "")).strip().lower() == flight_id_clean.lower():
            flight_key_to_delete = key
            break

    if not flight_key_to_delete:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flight not found")

    del flights_db[flight_key_to_delete]
    save_flight_database(flights_db)

    # Safely remove from seat availability database
    seats_db = load_seat_availability()
    for date_key, flight_seats in seats_db.items():
        if isinstance(flight_seats, dict):
            keys_to_remove = [
                fid for fid in flight_seats.keys()
                if fid.strip().lower() == flight_id_clean.lower()
            ]
            for fid in keys_to_remove:
                del flight_seats[fid]
    save_seat_availability(seats_db)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/flights/{flight_id}", summary="Change specific flight details")
def update_flight(flight_id: str, updates: FlightUpdateModel):
    flight_id_clean = flight_id.strip()
    flights_db = load_flight_database()
    flight_key_to_update = None

    for key, flight in flights_db.items():
        if str(flight.get("flight_id", "")).strip().lower() == flight_id_clean.lower():
            flight_key_to_update = key
            break

    if not flight_key_to_update:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flight not found")

    update_data = _dump_model(updates, exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided to update.",
        )

    # Validate resulting origin and destination if routes are modified
    current_flight = flights_db[flight_key_to_update]
    new_origin = update_data.get("origin", current_flight.get("origin", ""))
    new_destination = update_data.get("destination", current_flight.get("destination", ""))
    if new_origin.strip().lower() == new_destination.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Origin and destination cannot be the same.",
        )

    flights_db[flight_key_to_update].update(update_data)
    save_flight_database(flights_db)

    # Synchronize seat count changes with seat_availability.json
    if "available_seats_economy" in update_data or "available_seats_business" in update_data:
        seats_db = load_seat_availability()
        for date_key, flight_seats in seats_db.items():
            if isinstance(flight_seats, dict):
                for fid in flight_seats.keys():
                    if fid.strip().lower() == flight_id_clean.lower():
                        if "available_seats_economy" in update_data:
                            flight_seats[fid]["available_seats_economy"] = update_data["available_seats_economy"]
                        if "available_seats_business" in update_data:
                            flight_seats[fid]["available_seats_business"] = update_data["available_seats_business"]
        save_seat_availability(seats_db)

    return {
        "message": f"Flight {flight_id_clean} updated successfully",
        "flight": flights_db[flight_key_to_update],
    }