"""Production implementation of the auth cryptographic collaborator."""

from application import security


class AuthSecurityAdapter:
    """Delegate to the existing Argon2id and opaque-token helpers."""

    def hash_password(self, password: str) -> str:
        return security.hash_password(password)

    def verify_password(self, password_hash: str, password: str) -> bool:
        return security.verify_password(password_hash, password)

    def create_session_token(self) -> str:
        return security.create_session_token()

    def hash_session_token(self, token: str) -> str:
        return security.hash_session_token(token)
