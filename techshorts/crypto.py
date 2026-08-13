from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class CredentialEncryptionError(RuntimeError):
    pass


class SecretBox:
    def __init__(self, key: str) -> None:
        if not key:
            raise CredentialEncryptionError("APP_ENCRYPTION_KEY is not configured")
        try:
            self.fernet = Fernet(key.encode("ascii"))
        except (ValueError, TypeError) as exc:
            raise CredentialEncryptionError("APP_ENCRYPTION_KEY is not a valid Fernet key") from exc

    def encrypt_json(self, value: dict[str, Any]) -> str:
        payload = json.dumps(value, separators=(",", ":")).encode("utf-8")
        return self.fernet.encrypt(payload).decode("ascii")

    def decrypt_json(self, value: str) -> dict[str, Any]:
        try:
            decrypted = self.fernet.decrypt(value.encode("ascii"))
            parsed = json.loads(decrypted)
        except (InvalidToken, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise CredentialEncryptionError("Stored OAuth credential cannot be decrypted") from exc
        if not isinstance(parsed, dict):
            raise CredentialEncryptionError("Stored OAuth credential is malformed")
        return parsed
