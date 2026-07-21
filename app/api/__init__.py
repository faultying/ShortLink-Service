from app.api.shorten import router as shorten_router
from app.api.redirect import router as redirect_router
from app.api.auth import router as auth_router

__all__ = ["shorten_router", "redirect_router", "auth_router"]
