import uuid
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy.orm import Session

from app.backend.dependencies import get_user_or_404
from app.common import secrets
from app.common.constants import (
    DEFAULT_HOUSE_SYSTEM,
    DEFAULT_ZODIAC_SYSTEM,
    VALID_HOUSE_SYSTEMS,
    placidus_latitude_error,
)
from app.common.database import (
    ChatMessage,
    ConsultCache,
    DiaryEntry,
    NatalChart,
    UserData,
    UserSettings,
    get_db,
)

user_data_router = APIRouter()


class UserInputBase(BaseModel):
    name: str
    birth_datetime: datetime
    birth_timezone: str
    birth_location: str
    birth_lat: float
    birth_lon: float

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name must not be blank")
        return v

    @field_validator("birth_timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError as e:
            raise ValueError(
                f"Unknown timezone: {v!r}. Use an IANA timezone name e.g. 'America/Chicago'."
            ) from e
        return v

    @field_validator("birth_lat")
    @classmethod
    def validate_lat(cls, v: float) -> float:
        if not -90 <= v <= 90:
            raise ValueError("birth_lat must be between -90 and 90")
        return v

    @field_validator("birth_lon")
    @classmethod
    def validate_lon(cls, v: float) -> float:
        if not -180 <= v <= 180:
            raise ValueError("birth_lon must be between -180 and 180")
        return v


class UserInput(UserInputBase):
    username: str
    house_system: str = DEFAULT_HOUSE_SYSTEM

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("username must not be blank")
        return v

    @field_validator("house_system")
    @classmethod
    def validate_house_system(cls, v: str) -> str:
        if v not in VALID_HOUSE_SYSTEMS:
            raise ValueError(f"house_system must be one of {sorted(VALID_HOUSE_SYSTEMS)}")
        return v

    @model_validator(mode="after")
    def validate_placidus_latitude(self):
        error = placidus_latitude_error(self.house_system, self.birth_lat)
        if error:
            raise ValueError(error)
        return self


class UserUpdateInput(UserInputBase):
    pass


@user_data_router.post("/submit_user_data")
async def submit_user_data(user_input: UserInput, db: Session = Depends(get_db)):
    if db.query(UserData).filter(UserData.username == user_input.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    user_id = str(uuid.uuid4())
    db.add(
        UserData(
            user_id=user_id,
            username=user_input.username,
            name=user_input.name,
            birth_datetime=user_input.birth_datetime,
            birth_timezone=user_input.birth_timezone,
            birth_location=user_input.birth_location,
            birth_lat=user_input.birth_lat,
            birth_lon=user_input.birth_lon,
        )
    )
    db.add(
        UserSettings(
            user_id=user_id,
            zodiac_system=DEFAULT_ZODIAC_SYSTEM,
            house_system=user_input.house_system,
        )
    )
    db.commit()
    return {
        "message": "User data submitted successfully",
        "user_id": user_id,
        "user_data": user_input.model_dump(),
    }


@user_data_router.put("/update_user_data/{user_id}")
async def update_user_data(
    user_id: str,
    user_input: UserUpdateInput,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    settings = user.settings
    error = settings and placidus_latitude_error(settings.house_system, user_input.birth_lat)
    if error:
        raise HTTPException(status_code=422, detail=error)
    user.name = user_input.name
    user.birth_datetime = user_input.birth_datetime
    user.birth_timezone = user_input.birth_timezone
    user.birth_location = user_input.birth_location
    user.birth_lat = user_input.birth_lat
    user.birth_lon = user_input.birth_lon
    chart = db.query(NatalChart).filter(NatalChart.user_id == user_id).first()
    if chart:
        db.delete(chart)
    db.commit()
    return {"message": "User data updated successfully", "user_id": user_id}


@user_data_router.get("/get_user_data/{user_id}")
async def get_user_data(
    user_id: str,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    return {
        "user_data": {
            "username": user.username,
            "name": user.name,
            "birth_datetime": user.birth_datetime,
            "birth_timezone": user.birth_timezone,
            "birth_location": user.birth_location,
            "birth_lat": user.birth_lat,
            "birth_lon": user.birth_lon,
        }
    }


@user_data_router.get("/list_users")
async def list_users(db: Session = Depends(get_db)):
    records = db.query(UserData).all()
    return [{"user_id": r.user_id, "username": r.username, "name": r.name} for r in records]


@user_data_router.delete("/delete_user/{user_id}")
async def delete_user(
    user_id: str,
    db: Session = Depends(get_db),
    user: UserData = Depends(get_user_or_404),
):
    # SQLite does not enforce the user_id foreign keys (no PRAGMA foreign_keys),
    # and only settings/natal_chart cascade through the ORM, so remove the
    # user's other rows explicitly. Same transaction: all of it or none of it.
    for model in (DiaryEntry, ChatMessage, ConsultCache):
        db.query(model).filter(model.user_id == user_id).delete()
    db.delete(user)
    db.commit()
    for provider in ("anthropic", "openai"):
        secrets.delete_api_key(user_id, provider)
    return {"message": "User deleted successfully", "user_id": user_id}


@user_data_router.get("/get_user_by_username/{username}")
async def get_user_by_username(username: str, db: Session = Depends(get_db)):
    record = db.query(UserData).filter(UserData.username == username).first()
    if record is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "user_id": record.user_id,
        "username": record.username,
        "name": record.name,
        "birth_datetime": record.birth_datetime,
        "birth_timezone": record.birth_timezone,
        "birth_location": record.birth_location,
        "birth_lat": record.birth_lat,
        "birth_lon": record.birth_lon,
    }
