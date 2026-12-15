#!/bin/sh
# Run with sh interactive.sh from a terminal with Melitra installed.
set -eu

echo "1  Build your own Engineering Review"
echo "2  Ask {{SPONSORED_NAME}} about Friday’s pilot"
printf 'Choose [2] > '
read -r choice
case "$choice" in
    1)
        cat <<'GUIDE'

Create or select the Engineering Review workspace.
At Add sources, enter :text and paste this sample decision note.

  Our last pilot stalled after signup. We planned a guided tour until
  we watched two developers hunt for the API endpoint. We put a working
  curl example beside the key and watched the next group try it.
  I judge onboarding by the first successful request. If the example
  adds confusion, we can remove it in minutes.

In the interview, check that the Multi asks what customers actually did.
For the vibe check, try “A customer asked for a wizard. We have one day
before the pilot. What would you do first?”

GUIDE
        exec melitra build
        ;;
    2|"")
        echo 'Sign in to Melitra to use {{SPONSORED_NAME}}.'
        echo 'One request uses one of your own credits.'
        melitra examples pilot
        printf 'Send this question to {{SPONSORED_NAME}}? [y/N] '
        read -r send
        case "$send" in
            y|Y|yes) ;;
            *) exit 0 ;;
        esac
        melitra login
        melitra examples pilot | melitra templates {{SPONSORED_NAME}} -
        ;;
    *)
        echo 'Choose 1 or 2.' >&2
        exit 2
        ;;
esac
