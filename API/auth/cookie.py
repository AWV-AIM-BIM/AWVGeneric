from typing import Any
from requests import Response

from API.auth.abstract_requester import AbstractRequester


class CookieRequester(AbstractRequester):
    def __init__(self, cookie: str = "", first_part_url: str = ""):
        super().__init__(first_part_url=first_part_url)
        self.cookie = cookie
        self.headers.update({"Cookie": f"acm-awv={cookie}"})

    def get(self, url: str | bytes, params: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if params is not None:
            kwargs["params"] = params
        return super().get(url=url, **kwargs)

    def post(self, url: str | bytes, data: Any = None, json: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        if json is not None:
            kwargs["json"] = json
        return super().post(url=url, **kwargs)

    def put(self, url: str | bytes, data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().put(url=url, **kwargs)

    def patch(self, url: str | bytes, data: Any = None, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        if data is not None:
            kwargs["data"] = data
        return super().patch(url=url, **kwargs)

    def delete(self, url: str | bytes, **kwargs) -> Response:
        kwargs = self.modify_kwargs_for_bearer_token(kwargs)
        return super().delete(url=url, **kwargs)

    @staticmethod
    def modify_kwargs_for_bearer_token(kwargs: dict) -> dict:
        headers = kwargs.setdefault("headers", {})
        accept = headers.get("accept", "")
        headers["accept"] = f"{accept}, application/json" if accept else "application/json"
        # Only set Content-Type if not already specified (allows DAVIE to use its own)
        if "Content-Type" not in headers:
            headers["Content-Type"] = "application/vnd.awv.eminfra.v1+json"
        return kwargs
