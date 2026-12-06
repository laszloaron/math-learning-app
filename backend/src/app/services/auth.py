"""`AuthService` (docs/backend.md §3.0, §6.6 "Register with an invite"; US-01, US-40, US-41).

- Passwords: Argon2id (`argon2-cffi`); rehashed at login when the parameters were raised.
- Session tokens and invite codes are stored as SHA-256 hashes (B13); the token exists only in
  the cookie, the code only in the printed link.
- Sliding session expiry (30 days after the last use); `last_seen_at` is written at most once a
  minute.
- Login throttling: 5 failed attempts per username / 20 per client IP within 15 minutes, then
  refused for 15 minutes. In memory; a restart resets it (§3.0).
- A wrong username and a wrong password give the same error, and a hash is verified even for an
  unknown user, so the response time doesn't reveal which usernames exist.
"""

import asyncio
import hashlib
import secrets
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy.exc import IntegrityError

from app.db.models import AuthSession, Invite, User, UserSettings, utcnow
from app.db.uow import UnitOfWorkFactory
from app.domain.errors import Conflict, Invalid, NotAuthenticated, NotFound, Throttled

INVALID_INVITE = "This invitation is invalid or has already been used. Ask for a new one."
BAD_LOGIN = "Wrong username or password."
THROTTLED = "Too many failed attempts. Try again in 15 minutes."
USERNAME_TAKEN = "This username is taken."
MIN_PASSWORD = 8
MAX_PASSWORD = 256
MAX_USERNAME = 40

THROTTLE_WINDOW_S = 15 * 60
MAX_FAILS_PER_USER = 5
MAX_FAILS_PER_IP = 20
SEEN_EVERY = timedelta(minutes=1)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def username_key(username: str) -> str:
    return username.strip().casefold()


class LoginThrottle:
    """Failed-attempt counters (§3.0). `clock` is monotonic seconds (a fake in tests)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._by_user: dict[str, deque[float]] = defaultdict(deque)
        self._by_ip: dict[str, deque[float]] = defaultdict(deque)

    def _recent(self, attempts: deque[float]) -> int:
        cutoff = self._clock() - THROTTLE_WINDOW_S
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return len(attempts)

    def blocked(self, user_key: str, ip: str | None) -> bool:
        if self._recent(self._by_user[user_key]) >= MAX_FAILS_PER_USER:
            return True
        return ip is not None and self._recent(self._by_ip[ip]) >= MAX_FAILS_PER_IP

    def failed(self, user_key: str, ip: str | None) -> None:
        now = self._clock()
        self._by_user[user_key].append(now)
        if ip is not None:
            self._by_ip[ip].append(now)

    def succeeded(self, user_key: str) -> None:
        self._by_user.pop(user_key, None)


@dataclass
class NewSession:
    token: str
    user: User
    expires_at: datetime


class AuthService:
    def __init__(
        self,
        uow: UnitOfWorkFactory,
        *,
        session_days: int = 30,
        hasher: PasswordHasher | None = None,
        throttle: LoginThrottle | None = None,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self.uow = uow
        self.session_ttl = timedelta(days=session_days)
        self.hasher = hasher or PasswordHasher()
        self.throttle = throttle or LoginThrottle()
        self.now = now
        # Verified against for an unknown user, so timing doesn't reveal usernames.
        self._dummy_hash = self.hasher.hash(secrets.token_urlsafe(16))

    # --- passwords ----------------------------------------------------------------------------

    async def hash_password(self, password: str) -> str:
        return await asyncio.to_thread(self.hasher.hash, password)

    async def verify_password(self, password_hash: str, password: str) -> bool:
        def verify() -> bool:
            try:
                return self.hasher.verify(password_hash, password)
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                return False

        return await asyncio.to_thread(verify)

    @staticmethod
    def check_password_rules(password: str) -> None:
        if len(password) < MIN_PASSWORD:
            raise Invalid(f"The password needs at least {MIN_PASSWORD} characters.")
        if len(password) > MAX_PASSWORD:
            raise Invalid("The password is too long.")

    # --- invites and registration (US-40) -----------------------------------------------------

    async def check_invite(self, code: str) -> None:
        async with self.uow.read() as uow:
            invite = await uow.invites.by_code_hash(sha256(code))
            if not self._invite_usable(invite):
                raise NotFound(INVALID_INVITE)

    def _invite_usable(self, invite: Invite | None) -> bool:
        return invite is not None and invite.used_at is None and invite.expires_at > self.now()

    async def register(self, invite_code: str, username: str, password: str) -> NewSession:
        name = " ".join(username.split())
        if not name or len(name) > MAX_USERNAME:
            raise Invalid(f"The username needs 1 to {MAX_USERNAME} characters.")
        self.check_password_rules(password)
        password_hash = await self.hash_password(password)  # slow: before the transaction
        token = secrets.token_urlsafe(32)
        now = self.now()
        async with self.uow.write() as uow:  # BEGIN IMMEDIATE: one link can't be used twice
            invite = await uow.invites.by_code_hash(sha256(invite_code))
            if not self._invite_usable(invite):
                raise NotFound(INVALID_INVITE)
            assert invite is not None
            if await uow.users.by_username_key(username_key(name)) is not None:
                raise Conflict(USERNAME_TAKEN)
            user = User(
                username=name,
                username_key=username_key(name),
                password_hash=password_hash,
                last_login_at=now,
            )
            uow.users.add(user)
            await uow.flush()
            uow.session.add(UserSettings(user_id=user.id, last_models={}))
            invite.used_at = now
            invite.used_by_user_id = user.id
            expires = now + self.session_ttl
            uow.sessions.add(
                AuthSession(
                    user_id=user.id, token_hash=sha256(token), expires_at=expires, last_seen_at=now
                )
            )
            try:
                await uow.commit()
            except IntegrityError:
                raise Conflict(USERNAME_TAKEN) from None
        return NewSession(token=token, user=user, expires_at=expires)

    # --- login, logout, sessions --------------------------------------------------------------

    async def login(self, username: str, password: str, client_ip: str | None) -> NewSession:
        key = username_key(username)
        if self.throttle.blocked(key, client_ip):
            raise Throttled(THROTTLED)
        async with self.uow.read() as uow:
            user = await uow.users.by_username_key(key)
            stored_hash = user.password_hash if user else self._dummy_hash
        ok = await self.verify_password(stored_hash, password)
        if user is None or not ok:
            self.throttle.failed(key, client_ip)
            raise NotAuthenticated(BAD_LOGIN)
        self.throttle.succeeded(key)
        new_hash = None
        if self.hasher.check_needs_rehash(stored_hash):
            new_hash = await self.hash_password(password)
        token = secrets.token_urlsafe(32)
        now = self.now()
        expires = now + self.session_ttl
        async with self.uow.write() as uow:
            row = await uow.users.get(user.id)
            if row is None:
                raise NotAuthenticated(BAD_LOGIN)
            row.last_login_at = now
            if new_hash:
                row.password_hash = new_hash
            uow.sessions.add(
                AuthSession(
                    user_id=row.id, token_hash=sha256(token), expires_at=expires, last_seen_at=now
                )
            )
            await uow.commit()
            user = row
        return NewSession(token=token, user=user, expires_at=expires)

    async def logout(self, token: str) -> None:
        async with self.uow.write() as uow:
            await uow.sessions.delete_by_token_hash(sha256(token))
            await uow.commit()

    async def user_for_token(self, token: str | None) -> User:
        """Every request (the `current_user` dependency). Raises `NotAuthenticated`."""
        if not token:
            raise NotAuthenticated()
        token_hash = sha256(token)
        now = self.now()
        async with self.uow.read() as uow:
            session = await uow.sessions.by_token_hash(token_hash)
            if session is None or session.expires_at <= now:
                raise NotAuthenticated()
            user = await uow.users.get(session.user_id)
            if user is None:
                raise NotAuthenticated()
            needs_touch = now - session.last_seen_at >= SEEN_EVERY
        if needs_touch:
            async with self.uow.write() as uow:
                row = await uow.sessions.by_token_hash(token_hash)
                if row is not None:
                    row.last_seen_at = now
                    row.expires_at = now + self.session_ttl
                    await uow.commit()
        return user

    async def end_sessions(self, user_id: int) -> None:
        async with self.uow.write() as uow:
            await uow.sessions.delete_for_user(user_id)
            await uow.commit()

    # --- owner commands (cli.py) --------------------------------------------------------------

    async def create_invite(self, note: str | None = None, days: int = 7) -> tuple[int, str]:
        code = secrets.token_urlsafe(24)
        async with self.uow.write() as uow:
            invite = Invite(
                code_hash=sha256(code), note=note, expires_at=self.now() + timedelta(days=days)
            )
            uow.invites.add(invite)
            await uow.commit()
        return invite.id, code

    async def list_invites(self) -> list[Invite]:
        async with self.uow.read() as uow:
            return list(await uow.invites.list_open(self.now()))

    async def revoke_invite(self, invite_id: int) -> None:
        async with self.uow.write() as uow:
            invite = await uow.invites.get(invite_id)
            if invite is None:
                raise NotFound("No such invite.")
            await uow.invites.delete(invite)
            await uow.commit()

    async def reset_password(self, username: str, password: str) -> None:
        self.check_password_rules(password)
        password_hash = await self.hash_password(password)
        async with self.uow.write() as uow:
            user = await uow.users.by_username_key(username_key(username))
            if user is None:
                raise NotFound("No such user.")
            user.password_hash = password_hash
            # A reset password ends every session of the account.
            await uow.sessions.delete_for_user(user.id)
            await uow.commit()
