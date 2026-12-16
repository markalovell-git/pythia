"""Shared FastAPI dependencies for the routers."""

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.common.database import UserData, get_db


def get_user_or_404(user_id: str, db: Session = Depends(get_db)) -> UserData:
    """The user named by the route's {user_id}, or a 404.

    Declare it as ``user: UserData = Depends(get_user_or_404)``. FastAPI reuses
    one get_db() per request, so the returned user belongs to the same session
    as the route's own ``db``.
    """
    user = db.query(UserData).filter(UserData.user_id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user
