from enum import Enum                     #to make the status of the booking more readable and easier to manage, we can use an Enum class to define the possible statuses. This will help us avoid using magic strings throughout our code and make it clear what each status represents.
from typing import list                   #to specify that the return type of the get_bookings_by_status function is a list of Booking objects, we can use the typing module to import the List type. This will help us ensure that the function returns a list of the correct type and make it easier to work with the returned data.
from pydantic import BaseModel,Field      #to define the Booking model, we can use the Pydantic library, which provides a convenient way to define data models with validation and serialization capabilities. We can use the BaseModel class to define our Booking model and the Field class to specify additional metadata for each field, such as default values or validation rules.


class passengercategory(str, Enum):  # Define an enumeration for passenger categories
    NORMAL = "Normal"
    STUDENT = "Student"





class seattype(str, Enum):  # Define an enumeration for seat types
    ECONOMY = "Economy"
    BUSINESS = "Business"

class flightsearchrequest(BaseModel):  # Define a Pydantic model for flight search requests

    origin: str = Field(..., description="The origin airport name")  # The origin airport code
    destination: str = Field(..., description="The destination airport name")  # The destination airport code
    departure_date: str = Field(..., description="The departure date in YYYY-MM-DD format")  # The departure date
    num_passengers: int = Field(..., description="The number of passengers")  # The number of passengers
    category:passengercategory=Field(passengercategory.NORMAL, description="The passenger category")  # The passenger category
   
    seat: seattype = Field(seattype.ECONOMY, description="The seat type")  # The seat type




class flightcarddisplay(BaseModel):  # Define a Pydantic model for flight card display
    flight_id = str
    airline: str
    origin: str
    destination: str
    departure_date: str
    departure_time: str
    arrival_time: str
    available_seats: int
    price: float
    total_price: float
    category_selected:str
    baggage_type_selected:str
    seat_type_selected:str
    layover: str
    duration: str


class searchresponse(BaseModel):  # Define a Pydantic model for search responses
    origin:str
    destination:str
    departure_date:str
    num_passengers:int
    total_flights_found:int
    flights: list[flightcarddisplay]  # A list of flight card displays representing the available flights that match the search criteria
    category_selected:str
    seat_type_selected:str
   
    @computed_field
    def baggage_allowance(allowed_weight:str):
        if allowed_weight.passangercategory.lower() == "student"
        return " 25 + 7 kgs"
    return "15 + 7 kgs"
   