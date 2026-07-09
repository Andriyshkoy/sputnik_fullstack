from fastapi.routing import APIRoute
from src.domain.errors import DomainError
from src.transport.http_errors import raise_http_exception, to_http_exception
from starlette.requests import Request
from starlette.responses import Response

__all__ = ["DomainErrorRoute", "raise_http_exception", "to_http_exception"]


class DomainErrorRoute(APIRoute):
    def get_route_handler(self):
        original_route_handler = super().get_route_handler()

        async def domain_error_route_handler(request: Request) -> Response:
            try:
                return await original_route_handler(request)
            except DomainError as error:
                raise to_http_exception(error) from error

        return domain_error_route_handler
