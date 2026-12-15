"""Foreground refresh of reviewed source selections. No hosted writes."""
import time

from .terminal import status


def register_sync(sub):
    parser = sub.add_parser("sync", help="Watch a snapshot and stage local changes for review")
    parser.add_argument("id", metavar="ID", help="Snapshot to refresh")
    parser.add_argument("--once", action="store_true", help="Check once and exit")
    parser.add_argument("--interval", type=int, default=300, metavar="SECONDS",
                        help="Seconds between checks (default 300)")


def sync_command(args, refresh):
    if args.interval < 1:
        raise ValueError("Use an interval of at least one second.")
    if not args.once:
        status("Watching sources in the foreground. Changes stay local for review. Ctrl-C stops sync.")
    try:
        while True:
            try:
                staged = refresh(args.id)
            except (OSError, RuntimeError) as error:
                if args.once:
                    raise
                status(f"Refresh failed ({type(error).__name__}). Retrying in {args.interval} seconds.")
            else:
                if staged:
                    args.id = staged
                    status(f"New local snapshot ready for review: {staged}")
                elif args.once:
                    status("Sources are unchanged.")
            if args.once:
                return
            time.sleep(args.interval)
    except KeyboardInterrupt:
        status("Stopped source sync.")
