from typing import Any
from pathlib import Path

from requests import Response

from API.auth.abstract_requester import AbstractRequester


MSG_CERT_PATH_INVALID = "%s is not a valid path. Cert file does not exist."

MSG_KEY_PATH_INVALID = "%s is not a valid path. Key file does not exist."


class CertRequester(AbstractRequester):
    def __init__(self, cert_path: str | None = None, key_path: str | None = None, first_part_url: str = ""):
        super().__init__(first_part_url=first_part_url)

        if cert_path is None or not Path(cert_path).exists():
            raise FileNotFoundError(MSG_CERT_PATH_INVALID % cert_path)
        if key_path is None or not Path(key_path).exists():
            raise FileNotFoundError(MSG_KEY_PATH_INVALID % key_path)

        self.cert_path = cert_path
        self.key_path = key_path
        self.first_part_url = first_part_url

    def get(self, url: str | bytes, params: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if params is not None:
            kwargs["params"] = params
        return super().get(url=url, cert=(self.cert_path, self.key_path), **kwargs)

    def post(self, url: str | bytes, data: Any = None, json: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        if json is not None:
            kwargs["json"] = json
        return super().post(url=url, cert=(self.cert_path, self.key_path), **kwargs)

    def put(self, url: str | bytes, data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().put(url=url, cert=(self.cert_path, self.key_path), **kwargs)

    def patch(self, url: str | bytes, data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().patch(url=url, cert=(self.cert_path, self.key_path), **kwargs)

    def delete(self, url: str | bytes, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        return super().delete(url=url, cert=(self.cert_path, self.key_path), **kwargs)

    @staticmethod
    def modify_kwargs_for_bearer_token(kwargs: dict) -> dict:
        if "headers" not in kwargs:
            kwargs["headers"] = {}

        for arg, headers in kwargs.items():
            if arg == "headers":
                if "accept" not in headers:
                    headers["accept"] = ""
                if headers["accept"] is not None:
                    headers["accept"] = (
                        headers["accept"] + ", application/json" if headers["accept"] != "" else "application/json"
                    )
                headers["Content-Type"] = "application/vnd.awv.eminfra.v1+json"
                kwargs["headers"] = headers
        return kwargs
