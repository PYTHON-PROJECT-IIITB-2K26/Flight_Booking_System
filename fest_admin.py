import json
import os
from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/admin/holidays", tags=["Admin Holidays"])

BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
HOLIDAY_FILE = os.path.join(BASE_FOLDER, "holiday_dates.json")


def load_holidays() -> Dict[str, List[List[int]]]:
    if not os.path.exists(HOLIDAY_FILE):
        return {}
    try:
        with open(HOLIDAY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Corrupted holiday_dates.json file.",
        )


def save_holidays(data: Dict[str, List[List[int]]]) -> None:
    with open(HOLIDAY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


class HolidayPayload(BaseModel):
    name: str = Field(..., examples=["diwali"], description="Holiday key name")
    dates: List[List[int]] = Field(
        ...,
        examples=[[[1, 11], [2, 11]]],
        description="List of [day, month] pairs",
    )

    @field_validator("dates")
    @classmethod
    def validate_dates(cls, v: List[List[int]]) -> List[List[int]]:
        if not v:
            raise ValueError("dates list cannot be empty.")
        for pair in v:
            if len(pair) != 2:
                raise ValueError(f"Each date must be a [day, month] pair. Got: {pair}")
            day, month = pair
            if not (1 <= month <= 12):
                raise ValueError(f"Invalid month {month} in {pair}. Must be 1-12.")
            if not (1 <= day <= 31):
                raise ValueError(f"Invalid day {day} in {pair}. Must be 1-31.")
        return v


# --- Endpoints ---

@router.get("/all_holidays", response_model=Dict[str, List[List[int]]])
def get_all_holidays():
    """Retrieve all holidays and their date pairs."""
    return load_holidays()


@router.get("/{holiday_name}", response_model=List[List[int]])
def get_holiday(holiday_name: str):
    """Retrieve dates for a specific holiday."""
    holidays = load_holidays()
    key = holiday_name.strip().lower()
    if key not in holidays:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Holiday '{key}' not found.",
        )
    return holidays[key]


@router.post("/holidays_post", status_code=status.HTTP_201_CREATED)
def add_or_update_holiday(
    payload: HolidayPayload,
    overwrite: bool = Query(
        False,
        description="If True, replaces existing dates for the holiday. If False, appends new unique dates.",
    ),
):
    """Create a new holiday or append/overwrite dates for an existing holiday."""
    holidays = load_holidays()
    key = payload.name.strip().lower()

    if key in holidays and not overwrite:
        existing_dates = holidays[key]
        for date_pair in payload.dates:
            if date_pair not in existing_dates:
                existing_dates.append(date_pair)
        holidays[key] = existing_dates
        action = "updated (dates merged)"
    else:
        # Deduplicate incoming dates while preserving order
        unique_dates = []
        for d in payload.dates:
            if d not in unique_dates:
                unique_dates.append(d)
        holidays[key] = unique_dates
        action = "created/overwritten"

    save_holidays(holidays)
    return {
        "message": f"Holiday '{key}' {action} successfully.",
        "holiday": {key: holidays[key]},
    }


@router.delete("/holidays_delete/{holiday_name}")
def delete_holiday(
    holiday_name: str,
    day: Optional[int] = Query(None, ge=1, le=31, description="Specific day to remove"),
    month: Optional[int] = Query(None, ge=1, le=12, description="Specific month to remove"),
):
    """
    Delete an entire holiday key, or pass both `day` and `month` query parameters
    to delete a single [day, month] pair from that holiday.
    """
    holidays = load_holidays()
    key = holiday_name.strip().lower()

    if key not in holidays:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Holiday '{key}' not found.",
        )

    # If day or month is provided, require both and remove only that specific date
    if day is not None or month is not None:
        if day is None or month is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Both 'day' and 'month' query parameters must be provided to delete a specific date.",
            )
        target = [day, month]
        if target not in holidays[key]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Date {target} not found under holiday '{key}'.",
            )

        holidays[key].remove(target)

        # Clean up the holiday key if no dates remain
        if not holidays[key]:
            del holidays[key]
            save_holidays(holidays)
            return {"message": f"Removed {target}. No dates left, so '{key}' was deleted."}

        save_holidays(holidays)
        return {
            "message": f"Removed date {target} from '{key}'.",
            "remaining_dates": holidays[key],
        }

    # Otherwise, delete the entire holiday entry
    removed_dates = holidays.pop(key)
    save_holidays(holidays)
    return {
        "message": f"Holiday '{key}' deleted successfully.",
        "deleted_dates": removed_dates,
    }