from http import HTTPStatus


class AppError(Exception):
    status_code: HTTPStatus = HTTPStatus.BAD_REQUEST


class UnauthorizedError(AppError):
    status_code = HTTPStatus.UNAUTHORIZED


class ForbiddenError(AppError):
    status_code = HTTPStatus.FORBIDDEN


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT


class ExternalServiceError(AppError):
    status_code = HTTPStatus.BAD_GATEWAY
