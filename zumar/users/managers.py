from typing import TYPE_CHECKING

from tenant_users.tenants.models import UserProfileManager

if TYPE_CHECKING:
    from .models import User  # noqa: F401


class UserManager(UserProfileManager["User"]):
    """Custom manager for the User model."""
    pass
