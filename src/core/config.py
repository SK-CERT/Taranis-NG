"""This module contains the configuration class for Taranis-NG."""

import os
from pathlib import Path
from typing import ClassVar

from dotenv import load_dotenv

load_dotenv()


class Config:
    """Configuration class for Taranis-NG.

    This class holds the configuration settings for the Taranis-NG application.
    It provides access to environment variables and other configuration options.

    Attributes:
        REDIS_URL (str): The URL of the Redis server.
        DB_URL (str): The URL of the database server.
        DB_DATABASE (str): The name of the database.
        DB_USER (str): The username for the database connection.
        DB_PASSWORD (str): The password for the database connection.
        SQLALCHEMY_DATABASE_URI (str): The SQLAlchemy database URI.
        SQLALCHEMY_TRACK_MODIFICATIONS (bool): Whether to track modifications in SQLAlchemy.
        SQLALCHEMY_ECHO (bool): Whether to echo SQL queries in SQLAlchemy.
        DB_POOL_SIZE (int): The size of the database connection pool.
        DB_POOL_RECYCLE (int): The time in seconds before a connection is recycled.
        DB_POOL_TIMEOUT (int): The maximum time in seconds to wait for a connection from the pool.
        JWT_SECRET_KEY (str): The secret key for JWT token generation.
        JWT_IDENTITY_CLAIM (str): The claim name for the JWT identity.
        JWT_ACCESS_TOKEN_EXPIRES (int): The expiration time in seconds for JWT access tokens.
        DEBUG (bool): Whether to enable debug mode.
        SECRET_KEY (str): The secret key for the application.
        CORS_ORIGINS (list): The origins allowed to call the API cross-origin with credentials.

    """

    @staticmethod
    def read_secret(secret_name: str) -> str:
        """Read a secret from a file in the /run/secrets/ directory.

        Args:
            secret_name (str): The name of the secret file to read.

        Returns:
            str: The content of the secret file.

        Raises:
            RuntimeError: If the secret file is not found.
        """
        file_path = Path(f"/run/secrets/{secret_name}")
        try:
            with file_path.open() as secret_file:
                return secret_file.read().strip()
        except FileNotFoundError as err:
            msg = f"Secret file not found: {file_path}"
            raise RuntimeError(msg) from err

    REDIS_URL = os.getenv("REDIS_URL")
    DB_URL = os.getenv("DB_URL")
    DB_DATABASE = os.getenv("DB_DATABASE")
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = read_secret("postgres_password")
    SQLALCHEMY_DATABASE_URI = f"postgresql+psycopg://{DB_USER}:{DB_PASSWORD}@{DB_URL}/{DB_DATABASE}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    if "DB_POOL_SIZE" in os.environ:
        DB_POOL_SIZE = os.getenv("DB_POOL_SIZE")
        DB_POOL_RECYCLE = os.getenv("DB_POOL_RECYCLE")
        DB_POOL_TIMEOUT = os.getenv("DB_POOL_TIMEOUT")

        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_size": int(DB_POOL_SIZE),
            "pool_recycle": int(DB_POOL_RECYCLE),
            "pool_pre_ping": True,
            "pool_timeout": int(DB_POOL_TIMEOUT),
        }

    JWT_SECRET_KEY = read_secret("jwt_secret_key")
    JWT_IDENTITY_CLAIM = "sub"
    JWT_ACCESS_TOKEN_EXPIRES = 14400
    # Flask DEBUG enables the Werkzeug interactive debugger (arbitrary code
    # execution from a traceback) - it must never be on in a deployment. Opt in
    # explicitly for local development instead.
    DEBUG = os.getenv("FLASK_DEBUG", "false").strip().lower() in ("1", "true", "yes", "on")

    # Key used to encrypt secrets stored in the database (auth provider client
    # secrets, LDAP bind passwords, TOTP seeds). Falls back to JWT_SECRET_KEY so
    # existing deployments keep booting; a dedicated secret is strongly recommended.
    # The explicit flag records whether the fallback was taken - a deployment that
    # deliberately sets the two secrets to the same value must not be warned.
    try:
        SECRETS_ENCRYPTION_KEY = read_secret("secrets_encryption_key")
        SECRETS_ENCRYPTION_KEY_IS_FALLBACK = False
    except RuntimeError:
        SECRETS_ENCRYPTION_KEY = JWT_SECRET_KEY
        SECRETS_ENCRYPTION_KEY_IS_FALLBACK = True

    SECRET_KEY = ""

    # The largest request body core reads, in bytes (TARANIS_NG_MAX_CONTENT_LENGTH). Without a
    # limit a client could send a body of any size and have it held in memory, also at endpoints
    # that need no sign-in. A longer body is answered with 413 (Request Entity Too Large). The
    # default is generous because attachments and imports are large, and so can be a single news
    # item of a collector; the sign-in endpoints, open to anyone, read far less (see api/auth.py).
    MAX_CONTENT_LENGTH = int(os.getenv("TARANIS_NG_MAX_CONTENT_LENGTH") or 100 * 1024 * 1024)
    if MAX_CONTENT_LENGTH <= 0:
        # Flask would read 0 as "no body at all", and a login would fail with it.
        msg = "TARANIS_NG_MAX_CONTENT_LENGTH must be a positive number of bytes"
        raise ValueError(msg)

    # Where core calls MITRE's CVE Services, instead of the production or test URL the CVE Services
    # account names. Only for development and end-to-end tests against a stand-in service.
    CVE_SERVICES_URL = (os.getenv("TARANIS_CVE_SERVICES_URL") or "").strip().rstrip("/")

    # Origins allowed to drive the GUI cross-origin with credentials. Empty by
    # default: the production deployment serves the GUI and the API from one
    # origin, and a credentials-capable CORS grant must never reflect arbitrary
    # origins. A development GUI on another port opts in explicitly (see
    # TARANIS_NG_CORS_ORIGINS in docker/.env.example). Read here rather than at
    # each use so the CORS grant in app.py and the same-origin check on the
    # redirect-login redemption endpoint can never disagree about the list.
    CORS_ORIGINS: ClassVar[list[str]] = [
        origin.strip() for origin in (os.getenv("TARANIS_NG_CORS_ORIGINS") or "").split(",") if origin.strip()
    ]
