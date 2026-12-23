"""Password authenticator module."""

import secrets
from functools import cache

from auth.base_authenticator import BaseAuthenticator
from model.user import User
from werkzeug.security import check_password_hash, generate_password_hash


@cache
def _no_account_hash() -> str:
    """The hash a password is checked against when there is no account, or none with a password.

    It is a real hash, made the way an account's is (``generate_password_hash`` with its
    defaults, as ``model.user`` calls it), so that the check costs what the check of a real
    account costs. Against a string that is no hash the check returned at once: an unknown name
    was answered some 20000 times faster than a known one, and the pause after a failed
    sign-in hides that from single samples only. The password behind it is random and kept
    nowhere; it is made once per process, at the first sign-in that needs it.
    """
    return generate_password_hash(secrets.token_urlsafe(32))


class PasswordAuthenticator(BaseAuthenticator):
    """Password authenticator class."""

    @staticmethod
    def verify(credentials: dict) -> User | None:
        """Verify a username/password pair against the local user database.

        Users without a stored password (externally provisioned accounts) can
        never log in with a password.

        Args:
            credentials (dict): The user's credentials.

        Returns:
            User: The matching user, or None when verification fails.
        """
        user = User.find(credentials["username"])
        hashed_password = user.password if user and user.password else _no_account_hash()
        if check_password_hash(hashed_password, credentials["password"]) and user and user.password:
            return user
        return None
