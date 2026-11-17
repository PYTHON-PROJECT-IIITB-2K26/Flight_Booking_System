from fastapi import FastAPI, APIRouter,HTTPException,Query,Depends
from datetime import datetime,date
import json
import os

def calculate_flight_price(flight_date_str, booking_date_str, base_price, is_student=False, is_business=False):
    """
    Calculates dynamic flight pricing based on predefined business rules.
    
    Parameters:
    flight_date_str (str): Date of the flight in 'YYYY-MM-DD' format.
    booking_date_str (str): Date the ticket is being booked in 'YYYY-MM-DD' format.
    base_price (int): The base fare of the flight.
    is_student (bool): True if booking for a student.
    
    Returns:
    int: The final calculated price.
    """

    BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
    FESTIVAL_DATES = os.path.join(BASE_FOLDER,"holiday_dates.json")

    def load_fest_database():
        if not os.path.exists(FESTIVAL_DATES):
            raise HTTPException(status_code=500, detail="Festival database not found.")
        with open(FESTIVAL_DATES,"r" , encoding = "utf-8") as file:
            return json.load(file)

    festivals= load_fest_database()
    # 1. Parse the string dates into datetime objects so we can do math with them
    flight_date = datetime.strptime(flight_date_str, "%Y-%m-%d")
    booking_date = datetime.strptime(booking_date_str, "%Y-%m-%d")
    
    # 2. Calculate the lead time in days (difference between booking date and flight date)
    lead_time = (flight_date - booking_date).days
    
    # 3. Check if the flight is on a weekend
    # .weekday() returns 0 for Monday, 1 for Tuesday ... 5 for Saturday, 6 for Sunday
    is_weekend = (flight_date.weekday() == 5 or flight_date.weekday() == 6)
    
    # Determine if the flight date falls on a festival automatically
    is_festive = False
    month = flight_date.month
    day = flight_date.day
    
    for dateset in festivals.values():
        for date in dateset:
            if day==date[0] and month==date[1]:
                is_festive=True

    # 4. Initialize a base multiplier
    multiplier = 1.0
    
    # 5. Apply the Weekend or Festive Rule

    if is_festive and is_weekend:
        multiplier *= 1.75
    elif is_festive:
        multiplier *= 1.5
    elif is_weekend:
        multiplier *= 1.3
        
    # 6. Apply Lead-Time Rule
    if lead_time < 10:
        multiplier *= 1.5
    elif 10 <= lead_time <= 30:
        multiplier *= 1.1
    # If lead time is more than 30 days, multiplier remains unchanged (* 1.0)

    # 7. Apply Student Rule
    if is_student:
        multiplier *= 1.05

    if is_business:
        multiplier *= 2.5
    # Calculate the final price
    final_price = base_price * multiplier
    
    # Return as an integer (rounding the float to nearest integer is standard for currency)
    return int(final_price)