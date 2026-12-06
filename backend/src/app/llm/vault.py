"""KeyVault: Fernet encryption of the learners' API keys with APP_ENCRYPTION_KEY
(docs/architecture.md §5, backend.md B13). The decrypted key exists only in memory, inside the
provider client of one job or request."""

from cryptography.fernet import Fernet, InvalidToken


class KeyUnreadable(Exception):
    """The stored key can't be decrypted: APP_ENCRYPTION_KEY changed (the learner must re-enter
    the key; architecture.md §5 calls this the recovery path after a leak)."""


class KeyVault:
    def __init__(self, encryption_key: str) -> None:
        self._fernet = Fernet(encryption_key.encode("ascii"))

    def encrypt(self, key: str) -> bytes:
        return self._fernet.encrypt(key.encode("utf-8"))

    def decrypt(self, token: bytes) -> str:
        try:
            return self._fernet.decrypt(token).decode("utf-8")
        except InvalidToken as exc:
            raise KeyUnreadable("the stored API key can't be decrypted") from exc

    @staticmethod
    def last4(key: str) -> str:
        return key[-4:]
