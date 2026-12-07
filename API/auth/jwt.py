import datetime
import json
import logging
import sys
from pathlib import Path

from jwt import encode
import jwt.algorithms as jwt_algo
import requests
import string

from random import choice
from typing import Any

from requests import Response

from API.auth.abstract_requester import AbstractRequester
from API.auth.settings import find_settings_file, resolve_settings_path
from API.constants.http import HTTP_OK

logger = logging.getLogger(__name__)


MSG_CRYPTO_REQUIRED = 'Needs module cryptography to work. Please install it with "pip install pyjwt cryptography"'

MSG_TOKEN_ERROR = "Could not get the acces token: %s"


class JWTRequester(AbstractRequester):
    def __init__(self, private_key_path: Path | str, client_id: str, first_part_url: str = ""):
        if "cryptography" not in sys.modules:
            raise ModuleNotFoundError(MSG_CRYPTO_REQUIRED)

        # Resolve path relative to settings file if it's relative
        settings_path = find_settings_file()
        self.private_key_path: Path = resolve_settings_path(str(private_key_path), settings_path)
        self.client_id: str = client_id
        self.first_part_url: str = first_part_url

        self.oauth_token: str = ""
        self.expires: datetime.datetime = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1)
        self.requested_at: datetime.datetime = self.expires
        super().__init__(first_part_url=first_part_url)

    def get(self, url: str | bytes = "", params: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if params is not None:
            kwargs["params"] = params
        return super().get(url=url, **kwargs)

    def post(self, url: str | bytes = "", data: Any = None, json: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        kwargs = self.modify_kwargs_for_files(kwargs)
        if data is not None:
            kwargs["data"] = data
        if json is not None:
            kwargs["json"] = json
        return super().post(url=url, **kwargs)

    def put(self, url: str | bytes = "", data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().put(url=url, **kwargs)

    def patch(self, url: str | bytes = "", data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().patch(url=url, **kwargs)

    def delete(self, url="", **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        return super().delete(url=url, **kwargs)

    def get_oauth_token(self) -> str:
        if self.expires > datetime.datetime.now(datetime.timezone.utc):
            return self.oauth_token

        authentication_token = self.generate_authentication_token()
        self.oauth_token, expires_in = self.get_access_token(authentication_token)
        self.expires = self.requested_at + datetime.timedelta(seconds=expires_in) - datetime.timedelta(minutes=1)

        return self.oauth_token

    def _ensure_headers(self, kwargs: dict) -> dict:
        if "headers" not in kwargs:
            kwargs["headers"] = {}
        return kwargs

    def _apply_bearer_headers(self, headers: dict, bearer_token: str) -> dict:
        if "accept" not in headers:
            headers["accept"] = ""
        if headers["accept"] is not None:
            headers["accept"] = (
                f"{headers['accept']}, application/json" if headers["accept"] != "" else "application/json"
            )
        headers["authorization"] = f"Bearer {bearer_token}"
        if "Content-Type" not in headers or headers["Content-Type"] is None:
            headers["Content-Type"] = "application/vnd.awv.eminfra.v1+json"
        return headers

    def modify_kwargs_for_bearer_token(self, kwargs: dict) -> dict:
        bearer_token = self.get_oauth_token()
        kwargs = self._ensure_headers(kwargs)
        headers = kwargs.get("headers") or {}
        kwargs["headers"] = self._apply_bearer_headers(headers, bearer_token)
        return kwargs

    def generate_authentication_token(self) -> str:
        self.requested_at = datetime.datetime.now(datetime.timezone.utc)
        # Authentication token generation
        payload = {
            "iss": self.client_id,
            "sub": self.client_id,
            "aud": "https://authenticatie.vlaanderen.be/op",
            "exp": self.requested_at + datetime.timedelta(minutes=9),
            "jti": "".join(choice(string.ascii_lowercase) for _ in range(20)),
        }

        with self.private_key_path.open() as private_key:
            private_key_json = json.load(private_key)
            key: Any = jwt_algo.RSAAlgorithm.from_jwk(json.dumps(private_key_json))
            token = encode(payload=payload, key=key, algorithm="RS256")

        return token

    def get_access_token(self, token: str) -> tuple[str, int]:
        # Authorization access token generation
        url = "https://authenticatie.vlaanderen.be/op/v1/token"
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        request_body = {
            "grant_type": "client_credentials",
            "scope": "awv_toep_services",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_id": self.client_id,
            "client_assertion": token,
        }

        response = requests.post(url, data=request_body, headers=headers)

        # Check for HTTP codes other than 200
        if response.status_code != HTTP_OK:
            logger.error(
                "Status:", response.status_code, "Headers:", response.headers, "Error Response:", response.content
            )
            raise RuntimeError(MSG_TOKEN_ERROR % response.content)

        response_json = response.json()

        return response_json["access_token"], response_json["expires_in"]

    def modify_kwargs_for_files(self, kwargs):
        """
        If the argument "files" is available, remove Content-Type from headers.
        """
        if "files" in kwargs and "headers" in kwargs:
            kwargs["headers"].pop("Content-Type", None)
        return kwargs
