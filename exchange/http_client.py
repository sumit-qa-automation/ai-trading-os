"""
exchange/http_client.py
=======================

Simple HTTP client for Delta Exchange REST API.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

import requests

from exchange.auth import DeltaAuth
from exchange.exceptions import (
    APIError,
    AuthenticationError,
    ConnectionError,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class DeltaHTTPClient:
    """HTTP client for Delta Exchange REST API."""

    def __init__(
        self,
        base_url: str,
        auth: DeltaAuth | None = None,
        timeout: int = 30,
    ) -> None:

        self.base_url = base_url.rstrip("/")
        self.auth = auth
        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    def _build_url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path

        return f"{self.base_url}{path}"

    def _request(
        self,
        method: str,
        path: str,
        params: dict | None = None,
        body: dict | None = None,
        auth_required: bool = False,
    ) -> Any:

        url = self._build_url(path)

        headers = {}

        body_string = ""
        if body:
            body_string = json.dumps(body)

        query_string = ""
        if params:
            query_string = "?" + urlencode(params)

        if auth_required:

            if self.auth is None:
                raise AuthenticationError(
                    "Authentication required."
                )

            headers.update(
                self.auth.get_headers(
                    method=method,
                    request_path=path,
                    query_string=query_string,
                    body=body_string,
                )
            )

        try:

            response = self.session.request(
                method=method,
                url=url,
                params=params,
                data=body_string if body else None,
                headers=headers,
                timeout=self.timeout,
            )

        except requests.exceptions.Timeout as exc:
            raise ConnectionError("Request timed out.") from exc

        except requests.exceptions.RequestException as exc:
            raise ConnectionError(str(exc)) from exc

        if response.status_code in (401, 403):
            raise AuthenticationError(
                f"Authentication failed ({response.status_code})"
            )

        if response.status_code >= 400:
            try:
                error = response.json()
            except Exception:
                error = response.text

            raise APIError(
                f"HTTP {response.status_code}: {error}"
            )

        try:
            return response.json()
        except Exception as exc:
            raise APIError("Invalid JSON response.") from exc

    def get(
        self,
        path: str,
        params: dict | None = None,
        auth_required: bool = False,
    ) -> Any:

        return self._request(
            method="GET",
            path=path,
            params=params,
            auth_required=auth_required,
        )

    def post(
        self,
        path: str,
        body: dict | None = None,
        auth_required: bool = True,
    ) -> Any:

        return self._request(
            method="POST",
            path=path,
            body=body,
            auth_required=auth_required,
        )

    def put(
        self,
        path: str,
        body: dict | None = None,
        auth_required: bool = True,
    ) -> Any:

        return self._request(
            method="PUT",
            path=path,
            body=body,
            auth_required=auth_required,
        )

    def delete(
        self,
        path: str,
        body: dict | None = None,
        auth_required: bool = True,
    ) -> Any:

        return self._request(
            method="DELETE",
            path=path,
            body=body,
            auth_required=auth_required,
        )