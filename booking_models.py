from enum import Enum
from typing import List
from pydantic import BaseModel, Field, computed_field


class passengercategory(str, Enum):
    NORMAL = "Normal"
    STUDENT = "Student"


class seattype(str, Enum):
    ECONOMY = "Economy"
    BUSINESS = "Business"

class cityname(str, Enum):
    DELHI = "Delhi"
    MUMBAI = "Mumbai"
    BANGALORE = "Bangalore"
    DUBAI = "Dubai"
    TOKYO = "Tokyo"
    BEIJING = "Beijing"
    LONDON = "London"
    SYDNEY = "Sydney"


class flightsearchrequest(BaseModel):
    origin: cityname = Field(cityname.MUMBAI, description="The origin airport name")
    destination: cityname = Field(cityname.BANGALORE, description="The destination airport name")
    departure_date: str = Field(..., description="The departure date in YYYY-MM-DD format")
    num_passengers: int = Field(..., ge=1, le=9, description="The number of passengers")
    category: passengercategory = Field(passengercategory.NORMAL, description="The passenger category")
    seat: seattype = Field(seattype.ECONOMY, description="The seat type")


class flightcarddisplay(BaseModel):
    flight_id: str
    airline: str
    origin: str
    destination: str
    departure_date: str
    departure_time: str
    arrival_time: str
    available_seats: int
    price: float
    total_price: float
    passengercategory: str
    baggage_type_selected: str
    seat_type_selected: str
    layover: str
    duration: str


class searchresponse(BaseModel):
    origin: str
    destination: str
    departure_date: str
    num_passengers: int
    total_flights_found: int
    flights: List[flightcarddisplay]
    passengercategory: str
    seat_type_selected: str

    @computed_field(return_type=str)
    @property
    def baggage_allowance(self) -> str:
        if self.passengercategory.lower() == "student":
            return "25 + 7 kgs"
        return "15 + 7 kgs"