from fastapi import APIRouter

from app.api.v1.routes import auth, tickets, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(tickets.router)
api_router.include_router(users.router)
