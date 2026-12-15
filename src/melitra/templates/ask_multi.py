"""Save access once with melitra use access < multi.token.
For a pre-built Multi such as {{SPONSORED_NAME}}, use {{TEMPLATE_COMMAND}} instead.
Each request draws from the creator's credits.
"""
import argparse
import json
import sys

from melitra import run


def progress(event):
    # Replace this with a job tracker or a progress callback.
    print(json.dumps(event), file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="Defaults to piped text")
    parser.add_argument("--multi", "--amp", dest="multi", help="Saved ID from melitra use list")
    args = parser.parse_args()

    question = args.question
    if question is None and not sys.stdin.isatty():
        question = sys.stdin.read()
    if not question or not question.strip() or question == "-":
        parser.error("Pass a question or pipe text into this script.")

    identifier = args.multi
    if not identifier:
        ids = run("use", "list")["ids"]
        if not ids:
            parser.error("Save access first with melitra use access < multi.token")
        if len(ids) > 1:
            parser.error("Choose an ID from melitra use list and pass --multi ID.")
        identifier = ids[0]

    result = run("use", "request", identifier, prompt=question, on_event=progress)
    print(result["response"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        progress({"event": "error", "message": str(error)})
        raise SystemExit(1)
