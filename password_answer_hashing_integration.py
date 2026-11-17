import string
import json
import hashlib
from fastapi import FastAPI, HTTPException, status,APIRouter
from fastapi.middleware.cors import CORSMiddleware
from passenger_module import create_login_session

router = APIRouter(tags=["STEP 0: SECURITY AND ADMIN"])



# Simulating data load for the example context
try:
    with open('userdata.json', 'r') as file:
        userdata = json.load(file)
except FileNotFoundError:
    userdata = []
# ... existing code ...
class UserCredentials:
    """Class representing user credentials including security question and answer with hashing."""
    def __init__(self, username: str, password: str, security_question: str = "", security_answer: str = ""):
        self.username = username
        self.password = password
        self.security_question = security_question
        self.security_answer = security_answer

    @staticmethod
    def hash_text(text: str) -> str:
        """Helper static method to securely hash strings (passwords or security answers)."""
        # Using SHA-256 with a static salt to produce an un-reversible 64-char hash string
        salted = f"secure_salt_prefix_{text.strip()}_secure_salt_suffix"
        return hashlib.sha256(salted.encode('utf-8')).hexdigest()

    def is_valid_password(self) -> bool:
        special = set(string.punctuation)
        upper_case = set(string.ascii_uppercase)
        return (
            len(self.password) >= 8 
            and len(set(self.password) & special) >= 1 
            and len(set(self.password) & upper_case) >= 1
        )

    def verify_password(self, provided_plain_password: str) -> bool:
        """Verifies a plain password input against the stored hashed password."""
        return self.password == self.hash_text(provided_plain_password)

    def verify_security_answer(self, provided_plain_answer: str) -> bool:
        """Verifies a plain security answer input against the stored hashed answer."""
        formatted_answer = provided_plain_answer.strip().lower()
        return self.security_answer == self.hash_text(formatted_answer)


@router.post("/signup")
def signup(
    create_username: str, 
    create_password: str, 
    rewrite_password: str, 
    security_question: str, 
    security_answer: str
):
    # 1. Instantiate the UserCredentials class with raw fields
    user_cred = UserCredentials(create_username, create_password, security_question, security_answer)

    # 2. Check if username already exists
    for item in userdata:
        if user_cred.username == item["username"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, 
                detail="Username already exists."
            )
            
    # 3. Check if passwords match
    if create_password != rewrite_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match."
        )
        
    # 4. Check if password meets complexity requirements
    if not user_cred.is_valid_password():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 8 characters long, contain an uppercase letter, and a special character."
        )

    # 5. Hash password and security answer before saving to database
    hashed_password = UserCredentials.hash_text(create_password)
    hashed_answer = UserCredentials.hash_text(security_answer.strip().lower())

    user = {
        "username": user_cred.username,
        "password": hashed_password,
        "security_question": user_cred.security_question,
        "security_answer": hashed_answer
    }
    
    userdata.append(user)
    with open('userdata.json', 'w') as file:
        json.dump(userdata, file, indent=4)
        
    return {"message": "User successfully registered with hashed credentials!"}


@router.get("/login")
def login(
    username: str,
    password: str,
    role: str = "passenger"
):
    for item in userdata:

        if username.strip().casefold() == item["username"].strip().casefold():

            stored_user = UserCredentials(
                item["username"],
                item["password"],
                item.get("security_question", ""),
                item.get("security_answer", "")
            )

            if stored_user.verify_password(password):

                # Create a session after successful password verification.
                # The role and username will not need to be entered again.
                return create_login_session(
                    item["username"],
                    role
                )

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect password."
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Username not found."
    )


@router.get("/forgot-password/question")
def get_security_question(username: str):
    """Step 1 of password recovery: Fetch the security question for a given username."""
    for item in userdata:
        if username == item["username"]:
            return {
                "username": username,
                "security_question": item.get("security_question", "No security question set.")
            }
            
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Username not found."
    )


@router.post("/forgot-password/reset")
def reset_password(username: str, security_answer: str, new_password: str, rewrite_password: str):
    """Step 2 of password recovery: Verify security answer and update the password."""
    for item in userdata:
        if username == item["username"]:
            stored_user = UserCredentials(
                item["username"], 
                item["password"], 
                item.get("security_question", ""), 
                item.get("security_answer", "")
            )
            
            # Verify security answer against stored hash
            if not stored_user.verify_security_answer(security_answer):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Incorrect security answer."
                )
                
            # Validate matching new passwords
            if new_password != rewrite_password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="New passwords do not match."
                )
                
            # Validate new password complexity
            temp_cred = UserCredentials(username, new_password)
            if not temp_cred.is_valid_password():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Password must be at least 8 characters long, contain an uppercase letter, and a special character."
                )
                
            # Update password with new hash in storage
            item["password"] = UserCredentials.hash_text(new_password)
            with open('userdata.json', 'w') as file:
                json.dump(userdata, file, indent=4)
                
            return {"message": "Password successfully reset!"}

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Username not found."
    )