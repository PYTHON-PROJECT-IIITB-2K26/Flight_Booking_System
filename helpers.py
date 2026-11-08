# SECTION 4: HELPER FUNCTIONS

def find_user(user_id):
    for user in users:
        if user["id"] == user_id:
            return user

    return None

def find_booking(booking_id):
    for booking in bookings:
        if booking["id"] == booking_id:
            return booking

    return None

def check_user_access(user_id, x_role, x_user_id):
    if x_role is None or x_user_id is None:
        raise HTTPException(status_code=401, detail="Missing role or user ID")

    if x_role == "admin":
        return

    if x_role != "passenger":
        raise HTTPException(status_code=403, detail="Passenger or admin access required")

    try:
        requester_id = int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user ID header")

    if requester_id != user_id:
        raise HTTPException(status_code=403, detail="You cannot access another user's information")

def email_exists(email, exclude_user_id=None):
    for user in users:
        if (
            user["email"].lower() == email.lower()
            and user["id"] != exclude_user_id
        ):
            return True

    return False

def successful_payment_exists(booking_id):
    for payment in payments:
        if (
            payment["booking_id"] == booking_id
            and payment["status"] == "success"
        ):
            return True

    return False