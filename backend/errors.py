class RouteError(Exception):
    """Base class for errors that should be reported to the API client."""

    status_code = 400

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class InvalidInputError(RouteError):
    status_code = 400


class LocationNotFoundError(RouteError):
    status_code = 404


class NoRouteFoundError(RouteError):
    status_code = 404
