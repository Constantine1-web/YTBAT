"""Domain-specific exceptions mapped to explicit HTTP responses."""

from fastapi import HTTPException, status


class DomainError(Exception):
    """Base domain error."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST, code: str = "domain_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code

    def to_http(self) -> HTTPException:
        return HTTPException(
            status_code=self.status_code,
            detail={"code": self.code, "message": self.message},
        )


class InvalidTransitionError(DomainError):
    def __init__(self, current_state: str, target_state: str):
        super().__init__(
            f"Invalid production state transition from '{current_state}' to '{target_state}'.",
            status_code=status.HTTP_409_CONFLICT,
            code="invalid_state_transition",
        )


class BudgetExceededError(DomainError):
    def __init__(self, message: str):
        super().__init__(
            message,
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            code="budget_exceeded",
        )


class PaidIntegrationDisabledError(DomainError):
    def __init__(self, integration: str):
        super().__init__(
            f"Paid integration '{integration}' is disabled. Enable it explicitly in configuration/settings.",
            status_code=status.HTTP_403_FORBIDDEN,
            code="paid_integration_disabled",
        )


class ApprovalRequiredError(DomainError):
    def __init__(self, message: str):
        super().__init__(
            message,
            status_code=status.HTTP_403_FORBIDDEN,
            code="approval_required",
        )


class RightsVerificationError(DomainError):
    def __init__(self, message: str):
        super().__init__(
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="rights_verification_failed",
        )
