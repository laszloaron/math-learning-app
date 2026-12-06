"""Owner commands (docs/backend.md §3.0; architecture.md §9 "Admin commands").

    docker compose exec backend python -m app.cli create-invite [--note TEXT] [--days N]
    docker compose exec backend python -m app.cli list-invites
    docker compose exec backend python -m app.cli revoke-invite <id>
    docker compose exec backend python -m app.cli reset-password <username>
    docker compose exec backend python -m app.cli delete-user <username>

The invite code is printed once, inside the link; it is stored only as a hash (B13). Passwords
are read with `getpass`, never from the command line (it would stay in the shell history).
`delete-user` runs in its own process: a job of that learner still running in the server finds
its rows gone and stops; the cascade removes the rows either way.
"""

import argparse
import asyncio
import getpass
import os
import sys

from app.config import get_settings
from app.container import AppContainer
from app.domain.errors import DomainError
from app.services.auth import username_key


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-invite", help="print a one-time registration link")
    create.add_argument("--note", help='a reminder for you, e.g. "for Anna"')
    create.add_argument("--days", type=int, default=7, help="days until it expires (default 7)")
    sub.add_parser("list-invites", help="open invites with note and expiry")
    revoke = sub.add_parser("revoke-invite", help="delete an open invite")
    revoke.add_argument("invite_id", type=int)
    reset = sub.add_parser("reset-password", help="set a new password; ends all sessions")
    reset.add_argument("username")
    delete = sub.add_parser("delete-user", help="delete a learner and all their data")
    delete.add_argument("username")
    return parser


def _new_password() -> str:
    first = getpass.getpass("New password: ")
    if first != getpass.getpass("Repeat it: "):
        raise SystemExit("The passwords differ.")
    return first


async def _run(args: argparse.Namespace) -> None:
    settings = get_settings()
    container = AppContainer.build(settings)
    try:
        auth = container.auth
        if args.command == "create-invite":
            if not 1 <= args.days <= 365:
                raise SystemExit("--days must be between 1 and 365.")
            invite_id, code = await auth.create_invite(args.note, args.days)
            site = os_site_address()
            print(f"Invite {invite_id} (expires in {args.days} days):")
            print(f"  https://{site}/register?invite={code}")
        elif args.command == "list-invites":
            invites = await auth.list_invites()
            if not invites:
                print("No open invites.")
            for invite in invites:
                note = f"  {invite.note}" if invite.note else ""
                print(f"{invite.id:>5}  expires {invite.expires_at:%Y-%m-%d %H:%M} UTC{note}")
        elif args.command == "revoke-invite":
            await auth.revoke_invite(args.invite_id)
            print(f"Invite {args.invite_id} revoked.")
        elif args.command == "reset-password":
            await auth.reset_password(args.username, await asyncio.to_thread(_new_password))
            print(f"Password of {args.username} changed; their sessions were ended.")
        elif args.command == "delete-user":
            async with container.uow.read() as uow:
                user = await uow.users.by_username_key(username_key(args.username))
            if user is None:
                raise SystemExit("No such user.")
            question = f"Delete {user.username} and all their data? Type the username: "
            answer = await asyncio.to_thread(input, question)
            if answer.strip() != user.username:
                raise SystemExit("Not deleted.")
            await container.account.delete_user(user.id)
            print(f"{user.username} deleted.")
    except DomainError as exc:
        raise SystemExit(exc.message) from exc
    finally:
        await container.close()


def os_site_address() -> str:
    """`SITE_ADDRESS` from the environment (the Caddy site), else a placeholder to edit."""
    return os.environ.get("SITE_ADDRESS", "").strip() or "<your-domain>"


def main(argv: list[str] | None = None) -> None:
    asyncio.run(_run(_parser().parse_args(argv)))


if __name__ == "__main__":
    main(sys.argv[1:])
