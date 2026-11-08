# SECTION 3: PYDANTIC MODELS

# PART A: USER MODEL
class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    age: int = Field(ge=1, le=130)
    gender: Literal[
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    ]

class UserUpdate(BaseModel):
    name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=60
    )
    email: Optional[EmailStr] = None
    age: Optional[int] = Field(
        default=None,
        ge=1,
        le=120
    )
    gender: Optional[Literal[
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    ]] = None
    
class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    age: int
    gender: str



# PART B: PAYMENT MODEL
class PaymentCreate(BaseModel):
    booking_id: int
    payment_method: Literal["UPI", "CARD", "NET_BANKING"]
    mock_result: Literal["success", "failed"] = "success"

class PaymentResponse(BaseModel):
    id: int
    booking_id: int
    user_id: int
    amount: int
    payment_method: str
    status: str
    transaction_reference: str
    created_at: str 