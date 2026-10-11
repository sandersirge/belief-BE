"""Framework-free authentication failures mapped by inbound adapters."""


class UsernameTakenError(Exception):
    """The normalized username is already registered."""


class InvalidCredentialsError(Exception):
    """The username/password pair cannot authenticate."""


class IncorrectPasswordError(Exception):
    """The current password cannot authorize a password replacement."""


class AuthenticationRequiredError(Exception):
    """The operation requires a current session."""
