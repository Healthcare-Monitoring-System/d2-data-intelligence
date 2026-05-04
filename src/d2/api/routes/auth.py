from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from d2.api.deps import get_db
from d2.api.auth.login import start_login, logout
from d2.api.auth.exchange_token import handle_callback

router = APIRouter()


@router.get("/login")
async def login_route(request: Request):
    return await start_login(request)


@router.post("/callback")
async def callback_route(
    request: Request,
    db: AsyncSession = Depends(get_db),
    payload: dict = Body(...),
):
    return await handle_callback(request, payload, db)


@router.get("/logout")
async def logout_route(request: Request):
    return await logout(request)

