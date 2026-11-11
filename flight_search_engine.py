from fastapi import FastAPI, APIRouter,HTTPException,Query,Depends
from datetime import datetime,date
import json
import os

from booking_models import passengercategory,seattype,flightcarddisplay,flightsearchrequest,searchresponse,cityname

from dynamicprice import calculate_flight_price


app = FastAPI(title="Flight Search Engine API", description="API for searching flights based on origin, destination, date, and passenger details.", version="1.0.0")

BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))

FLIGHT_DATABASE_PATH = os.path.join(BASE_FOLDER,"flight_database.json")
SEAT_AVAILABILITY_PATH = os.path.join(BASE_FOLDER,"seat_availability.json")

def load_flight_database():
    if not os.path.exists(FLIGHT_DATABASE_PATH):
        raise HTTPException(status_code=500, detail="Flight database not found.")
    with open(FLIGHT_DATABASE_PATH,"r" , encoding = "utf-8") as file:
        return json.load(file)


def load_seat_availability():
    if not os.path.exists(SEAT_AVAILABILITY_PATH):
        raise HTTPException(status_code=500, detail="Seat availability database not found.")
    with open(SEAT_AVAILABILITY_PATH,"r" , encoding = "utf-8") as file:
        return json.load(file)

def run_flight_search(body: flightsearchrequest, response_model=searchresponse):

    if body.origin == body.destination:
        raise HTTPException(status_code=400, detail="Origin and destination cannot be the same.")

    try:
        flight_date_checkformat = datetime.strptime(body.departure_date.strip(),"%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Please use YYYY-MM-DD.")


    today_date = date.today().strftime("%Y-%m-%d")
    flights_db = load_flight_database()
    seats_availability = load_seat_availability()

    is_student = (body.category == passengercategory.STUDENT)
    is_business = (body.seat == seattype.BUSINESS)

    if is_business:
        seat_key = "available_seats_business"
    else:
        seat_key = "available_seats_economy"

    if is_student:
        baggage_allowance = "25 + 7 kgs"
    else:
        baggage_allowance = "15 + 7 kgs"


    date_key = body.departure_date.strip()
    daily_seats_map = seats_availability.get(date_key,{})

    matched_flights: list[flightcarddisplay] = []



    for record_id,flight in flights_db.items():
        origin_match = (flight.get("origin","").strip().lower() == body.origin.value.strip().lower())
        destination_match = (flight.get("destination","").strip().lower() == body.destination.value.strip().lower())

        if not(origin_match and destination_match):
            continue

        f_id = flight.get("flight_id")

        available_seats = daily_seats_map.get(f_id,{}).get(seat_key,0)

        if available_seats < body.num_passengers:
            continue

        single_flight_price = calculate_flight_price(flight_date_str = date_key, booking_date_str = today_date , base_price = flight.get("base_price",0),is_student = is_student , is_business = is_business)

        total_price = single_flight_price * body.num_passengers


        card = flightcarddisplay(
            flight_id = f_id,
            airline = flight.get("airline",""),
            origin = flight.get("origin",""),
            destination = flight.get("destination",""),
            departure_date = date_key,
            departure_time = flight.get("departure_time",""),
            arrival_time = flight.get("arrival_time",""),
            available_seats = available_seats,
            price = float(single_flight_price),
            total_price = float(total_price),
            passengercategory = body.category.value,
            baggage_type_selected = baggage_allowance,
            seat_type_selected = body.seat.value,
            layover = flight.get("layover","DIRECT FLIGHT"),
            duration = flight.get("duration","N/A")
        )
        matched_flights.append(card)
    matched_flights.sort(key=lambda x: x.price)
    return searchresponse(
        origin = body.origin.value,
        destination = body.destination.value,
        departure_date = date_key,
        num_passengers = body.num_passengers,
        passengercategory=body.category.value,
        seat_type_selected=body.seat.value,
        total_flights_found = len(matched_flights),
        flights = matched_flights
    )



@app.get("/search_flights",summary = "search and showcase flights(get query)",response_model=searchresponse)
def search_flights_get(
    origin:cityname = Query(cityname.MUMBAI, description="The origin airport name",example="New York"),
    destination:cityname = Query(cityname.BANGALORE, description="The destination airport name",example="Los Angeles"),
    departure_date:str = Query(..., description="The departure date in YYYY-MM-DD format",example="2026-12-25"),
    num_passengers:int = Query(..., description="The number of passengers",example=2),
    category:passengercategory= Query(passengercategory.NORMAL, description="The passenger category",example="Normal or Student"),
    seat:seattype = Query(seattype.ECONOMY, description="The seat type",example="Economy or Business")
):
    req = flightsearchrequest(
        
        origin = origin,
        destination = destination,
        departure_date = departure_date,
        num_passengers = num_passengers,
        category = category,
        seat = seat
    )
    return run_flight_search(req)



@app.post("/search_flights",summary = "search and showcase flights(post body)",response_model=searchresponse)
def search_flights_post(body:flightsearchrequest):
    return run_flight_search(body)