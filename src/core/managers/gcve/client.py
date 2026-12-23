"""HTTP client of a GCVE instance (the Vulnerability-Lookup API, https://db.gcve.eu/api/).

The instance's access policy (``/.well-known/api-policy.json``) asks automated clients to
synchronise through ``since=`` pulls, to identify themselves with a User-Agent carrying a
contact, and to honour rate-limit headers should the operator turn limits on. It also warns
against ``with_linked``: for a CVE with many advisories that is tens of megabytes.
"""

from __future__ import annotations

import time
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import requests
from managers.gcve.normalize import load_json
from managers.log_manager import logger

if TYPE_CHECKING:
    from datetime import date

    from managers.gcve.settings import GcveSettings

DEFAULT_USER_AGENT = "Taranis-NG (+https://github.com/SK-CERT/Taranis-NG)"
TIMEOUT = (10, 120)
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
# A page of the feed larger than this is asked for again in smaller pages: Ubuntu's kernel records
# list every kernel flavour of every release (about 0.5 MB each), so 100 of them run to 50 MB.
LIST_MAX_BYTES = 16 * 1024 * 1024
PAGE_SIZE = 100
BULK_SIZE = 100
RETRIES = 3
MAX_RETRY_AFTER = 120
SEARCH_TIMEOUT = (5, 20)
# While somebody waits for the answer (the detail and its tabs, the source list): one attempt.
INTERACTIVE_TIMEOUT = (5, 30)


class GcveError(Exception):
    """The instance could not be reached or answered with something unusable."""


class GcveNotFoundError(GcveError):
    """The instance does not know the requested object."""


class GcveTooLargeError(GcveError):
    """The answer is larger than the caller is willing to read."""


class GcveClient:
    """Calls to one GCVE instance."""

    def __init__(self, api_url: str, user_agent: str | None = None, api_key: str | None = None, *, interactive: bool = False) -> None:
        """Create a client for the API rooted at ``api_url`` (``https://db.gcve.eu/api/``).

        An ``interactive`` client serves a request somebody waits for: it asks once and gives up
        sooner, where the pull's client tries again and waits as long as the instance says.
        """
        self.base = api_url.rstrip("/") + "/"
        self.timeout = INTERACTIVE_TIMEOUT if interactive else TIMEOUT
        self.retries = 1 if interactive else RETRIES
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent or DEFAULT_USER_AGENT
        self.session.headers["Accept"] = "application/json"
        self.api_key = api_key
        if api_key:
            self.session.headers["X-API-KEY"] = api_key

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        body: Any = None,  # noqa: ANN401 - JSON
        timeout: tuple[int, int] | None = None,
        retries: int | None = None,
        max_bytes: int = MAX_RESPONSE_BYTES,
    ) -> Any:  # noqa: ANN401 - JSON
        url = self.base + path.lstrip("/")
        timeout = timeout or self.timeout
        retries = retries or self.retries
        last_error: Exception | None = None
        for attempt in range(retries):
            # Waiting only makes sense before another attempt.
            again = attempt + 1 < retries
            try:
                response = self.session.request(method, url, params=params, json=body, timeout=timeout, stream=True)
            except requests.exceptions.InvalidHeader:
                # requests quotes the header value it refuses, and that value may be the API key:
                # neither this error nor its cause may reach the log or the sync state.
                msg = f"{path}: the API key or the user agent holds a character no HTTP header can carry"
                raise GcveError(msg) from None
            except requests.RequestException as error:
                last_error = error
                if again:
                    time.sleep(2**attempt)
                continue
            with response:
                if response.status_code == HTTPStatus.NOT_FOUND:
                    msg = f"{path}: not found"
                    raise GcveNotFoundError(msg)
                if response.status_code == HTTPStatus.TOO_MANY_REQUESTS or response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    last_error = GcveError(f"{path}: HTTP {response.status_code}")
                    if again:
                        time.sleep(self._retry_after(response, attempt))
                    continue
                if response.status_code >= HTTPStatus.BAD_REQUEST:
                    msg = f"{path}: HTTP {response.status_code}"
                    raise GcveError(msg)
                return self._read_json(response, path, max_bytes)
        msg = f"{path}: {self._without_key(str(last_error))}"
        raise GcveError(msg)

    def _without_key(self, text: str) -> str:
        """An error text that is safe to log and to show: the API key, should it be quoted, is masked."""
        return text.replace(self.api_key, "***") if self.api_key else text

    @staticmethod
    def _retry_after(response: requests.Response, attempt: int) -> float:
        backoff = float(2 ** (attempt + 1))
        try:
            seconds = float(response.headers.get("Retry-After", ""))
        except ValueError:
            return backoff
        # The time comes in whole seconds, rounded down: "0" is "in less than a second", not "at once".
        # The backoff goes first, so that it also stands in for "nan" and negative numbers.
        return min(max(backoff, seconds + 1), MAX_RETRY_AFTER)

    @staticmethod
    def _read_json(response: requests.Response, path: str, max_bytes: int = MAX_RESPONSE_BYTES) -> Any:  # noqa: ANN401 - JSON
        chunks = []
        size = 0
        for chunk in response.iter_content(chunk_size=256 * 1024):
            size += len(chunk)
            if size > max_bytes:
                msg = f"{path}: response larger than {max_bytes} bytes"
                raise GcveTooLargeError(msg)
            chunks.append(chunk)
        try:
            return load_json(b"".join(chunks))
        except ValueError as error:
            msg = f"{path}: not JSON ({error})"
            raise GcveError(msg) from error

    # --- the feed ------------------------------------------------------------------------

    def list_updated(self, source: str, since: date, page: int, per_page: int = PAGE_SIZE) -> list[dict]:
        """One page of a source's records updated on or after a day, newest first, with metadata.

        Raises:
            GcveTooLargeError: When the page is larger than :data:`LIST_MAX_BYTES` (a single record:
                :data:`MAX_RESPONSE_BYTES`); smaller pages may do.
        """
        payload = self._request(
            "GET",
            "vulnerability/",
            params={
                "source": source,
                "since": since.isoformat(),
                "date_sort": "updated",
                "sort_order": "desc",
                "per_page": per_page,
                "page": page,
                "with_meta": "true",
            },
            max_bytes=LIST_MAX_BYTES if per_page > 1 else MAX_RESPONSE_BYTES,
        )
        if isinstance(payload, dict):
            payload = payload.get("data") or []
        return [record for record in payload if isinstance(record, dict)] if isinstance(payload, list) else []

    def bulk(self, ids: list[str], size: int = BULK_SIZE) -> dict[str, dict]:
        """The records with the given identifiers (with metadata), by requested identifier.

        ``size`` identifiers are asked for at a time. A chunk whose answer is too large to read is
        asked for again in smaller chunks; a single record too large to read is left out.

        The instance keeps an answer within 16 MiB (Vulnerability-Lookup 7.0): a record past that
        comes back empty with ``"omitted": "size_limit"``. Those are asked for one at a time, as
        the instance says to, rather than taken for unknown (Ubuntu's kernel records are 0.2 to
        0.7 MB each, so 25 of them can already be too many).
        """
        result: dict[str, dict] = {}
        omitted: list[str] = []
        size = max(1, min(size, BULK_SIZE))
        pending = [ids[start : start + size] for start in range(0, len(ids), size)]
        while pending:
            chunk = pending.pop(0)
            try:
                payload = self._request("POST", "vulnerability/bulk", body={"ids": chunk, "with_meta": True})
            except GcveTooLargeError:
                if len(chunk) == 1:
                    logger.warning(f"GCVE: skipping {chunk[0]}, too large to read")
                    continue
                smaller = max(1, len(chunk) // 10)
                pending[:0] = [chunk[start : start + smaller] for start in range(0, len(chunk), smaller)]
                continue
            for entry in (payload or {}).get("data") or []:
                if not isinstance(entry, dict):
                    continue
                if isinstance(entry.get("vulnerability"), dict):
                    result[str(entry.get("id"))] = entry["vulnerability"]
                elif entry.get("omitted"):
                    omitted.append(str(entry.get("id")))
        for identifier in omitted:
            record = self._one_with_meta(identifier)
            if record is not None:
                result[identifier] = record
        return result

    def _one_with_meta(self, identifier: str) -> dict | None:
        """One record with its metadata, as the bulk endpoint gives it; None when it cannot be had."""
        try:
            payload = self._request("GET", f"vulnerability/{requests.utils.quote(identifier, safe='')}", params={"with_meta": "true"})
        except GcveNotFoundError:
            return None
        except GcveError as error:
            logger.warning(f"GCVE: could not fetch {identifier}, too large for a bulk answer: {error}")
            return None
        return payload if isinstance(payload, dict) else None

    def kev_since(self, since: date, page: int) -> tuple[list[dict], int]:
        """One page of KEV entries (exploited or withdrawn) recorded on or after a day, and the total."""
        payload = self._request("GET", "kev/", params={"date_from": since.isoformat(), "exploited": "all", "per_page": 1000, "page": page})
        data = (payload or {}).get("data") or []
        return [entry for entry in data if isinstance(entry, dict)], int(((payload or {}).get("metadata") or {}).get("count") or 0)

    def sources(self) -> list[dict]:
        """The sources the instance holds, with their record counts."""
        payload = self._request("GET", "stats/vulnerability/sources")
        entries = (payload or {}).get("sources") or []
        return [
            {"source": str(entry.get("source")), "records": int(entry.get("records") or 0)} for entry in entries if isinstance(entry, dict)
        ]

    def record(self, identifier: str) -> dict | None:
        """One record by its identifier, without metadata (to see which CVEs an advisory covers).

        Asked while someone waits for a search, so it gives up sooner than a pull does.
        """
        payload = self._request("GET", f"vulnerability/{requests.utils.quote(identifier, safe='')}", timeout=SEARCH_TIMEOUT, retries=1)
        return payload if isinstance(payload, dict) else None

    # --- the detail ----------------------------------------------------------------------

    def timeline(self, vulnerability_id: str) -> dict:
        """Every dated event of a vulnerability, oldest first."""
        payload = self._request("GET", f"vulnerability/{requests.utils.quote(vulnerability_id, safe='')}/timeline")
        return payload if isinstance(payload, dict) else {}

    def vex(self, vulnerability_id: str) -> list[dict]:
        """The vendor VEX statements about a vulnerability."""
        payload = self._request("GET", f"vex/{requests.utils.quote(vulnerability_id, safe='')}")
        data = (payload or {}).get("data") if isinstance(payload, dict) else payload
        return [entry for entry in data or [] if isinstance(entry, dict)]

    def vlai(self, description: str) -> dict:
        """The VLAI severity classification of a description (needs an API key)."""
        if not self.api_key:
            msg = "VLAI needs an API key"
            raise GcveError(msg)
        payload = self._request("POST", "vlai/severity-classification", body={"description": description})
        return payload if isinstance(payload, dict) else {}


def client_for(settings: GcveSettings, *, interactive: bool = False) -> GcveClient:
    """The client of the instance a provider's settings point at (``interactive``: see :class:`GcveClient`)."""
    return GcveClient(settings.api_url, settings.user_agent, settings.api_key, interactive=interactive)


def log_failure(what: str, error: Exception) -> None:
    """Log a failed call: a warning, since the instance being away is nothing to crash over."""
    logger.warning(f"GCVE: {what} failed: {error}")
