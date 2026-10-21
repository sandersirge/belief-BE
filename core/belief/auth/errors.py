"""Framework-free authentication failures mapped by inbound adapters.

AI assistance: developed by Ralf Andreas Vendel with GitHub Copilot (auto mode,
GPT-6) assisting, then reviewed and tested by the team. See README.md#ai-usage.
"""


class UsernameTakenError(Exception):
    """The normalized username is already registered."""


class InvalidCredentialsError(Exception):
    """The username/password pair cannot authenticate."""


class IncorrectPasswordError(Exception):
    """The current password cannot authorize a password replacement."""


class AuthenticationRequiredError(Exception):
    """The operation requires a current session."""
