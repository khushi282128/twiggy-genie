from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user
from app.db import get_db
from app.models import Profile, User
from app.schemas import ProfileResponse, ProfileUpdate

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
def read_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).one()
    return ProfileResponse.model_validate(profile, from_attributes=True)


@router.put("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).one()
    profile.address = payload.address
    profile.city = payload.city
    profile.diet = payload.diet
    profile.allergens = payload.allergens
    profile.default_budget = payload.default_budget
    db.commit()
    db.refresh(profile)
    return ProfileResponse.model_validate(profile, from_attributes=True)