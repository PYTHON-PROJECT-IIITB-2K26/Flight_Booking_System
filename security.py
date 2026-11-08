import string
import json

# Define the designated admin username
ADMIN_USERNAME = "flight_admin"

def is_valid_password(password: str) -> bool:
    """Checks if the password meets complexity requirements."""
    special = set(string.punctuation)
    upper_case = set(string.ascii_uppercase)
    return (
        len(password) >= 8 
        and len(set(password) & special) >= 1 
        and len(set(password) & upper_case) >= 1
    )

def verify_password(stored_password: str, input_password: str) -> bool:
    """Checks if the entered password matches the stored one."""
    return stored_password == input_password

def verify_security_answer(stored_answer: str, input_answer: str) -> bool:
    """Case-insensitive comparison for security questions."""
    return stored_answer.strip().lower() == input_answer.strip().lower()

def is_admin(username: str) -> bool:
    """Returns True if the logged-in user is the admin."""
    return username == ADMIN_USERNAME

def load_users(filepath: str = 'userdata.json'):
    """Loads user data from the JSON file."""
    try:
        with open(filepath, 'r') as file:
            return json.load(file)
    except FileNotFoundError:
        return []

def save_users(userdata: list, filepath: str = 'userdata.json'):
    """Saves user data back to the JSON file."""
    with open(filepath, 'w') as file:
        json.dump(userdata, file, indent=4)