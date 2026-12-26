from secrets import token_urlsafe
from uuid import uuid4

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db import get_db
from app.models import Profile, User
from app.schemas import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    user_id = str(uuid4())
    user = User(
        id=user_id,
        email=f"eval-{user_id}@twiggy.invalid",
        password_hash=hash_password(token_urlsafe(32)),
    )
    user.profile = Profile(
        address=None,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
    )
    db.add(user)
    db.commit()
    return EvalTokenResponse(token=create_access_token(user.id))