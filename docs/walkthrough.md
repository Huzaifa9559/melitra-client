# CLI walkthrough

## Getting started

Try one decision with your coding assistant: four developers have stalled during onboarding. Before you spend a day building a setup wizard, ask ChiefTechnicalMulti what evidence would justify it. Then ask your assistant to look for that evidence in your project.

### Install the CLI and get ChiefTechnicalMulti

Install Python 3.10 or later. For the coding assistant examples, open your project and sign in to Claude Code or Codex. In VS Code, open the project and use **Terminal → New Terminal** to run the same commands. On Windows, use an Ubuntu WSL2 terminal. [Platform setup](../CLI.md#macos)

In Studio, open **Use a Multi**. On the ChiefTechnicalMulti card, click **CLI** and save the Python wheel in Downloads. The CLI includes the pre-built Multis, which run on your own credits. [Open Melitra Studio](https://melitra.com/studio/#use-multi)


In your project terminal, replace the wheel filename below with the one you downloaded.

Use your administrator-provisioned Melitra release verifier and public trust policy. See [Install and verify](../CLI.md#install-and-verify) for setup.

```sh
python3 -m venv ~/.melitra-env
source ~/.melitra-env/bin/activate
curl -fsS https://melitra.com/assets/melitra-cli.json -o "$HOME/Downloads/melitra-cli.json"
python /etc/melitra/release_verify.py "$HOME/Downloads/melitra-cli.json" "$HOME/Downloads/YOUR_DOWNLOADED_WHEEL.whl" --install
melitra --version
melitra login
melitra templates
```

`melitra templates` lists the pre-built Multis available to your account. For scripts, `melitra list --json` lists installed Multis only.

### Get your first answer

If you’re already in **Claude Code**, type this at its prompt. The full path works even if Claude started before you activated the Python environment.

```text
! ~/.melitra-env/bin/melitra templates ChiefTechnicalMulti "Four developers created an API key and stalled. What should we check first?"
```

From a **project terminal**, run the same question with the activated CLI.

```sh
melitra templates ChiefTechnicalMulti "Four developers created an API key and stalled. What should we check first?"
```

The answer prints in the same session. The CLI reuses your sign-in for later questions. Each question uses one of your own credits.

### Connect and start your assistant

To invite an installed Multi into your assistant’s conversations, install it first (see [Use a Multi](#use-a-multi)), then run the commands for your assistant in a project terminal. The connect command asks permission to install a user-wide hook. Qualifying prompts, including pasted text, go to the selected hosted Multi and use the creator’s credits. If you have several Multis, run `melitra settings multi ReleaseReview --project` to select one for this project.

**Claude Code**

```sh
melitra connect claude
claude
```

**Codex**

```sh
melitra connect codex
codex
```

In Codex, open `/hooks`, review and trust the Melitra hook, then start a fresh session.

**VS Code** — Use either sequence above in the integrated terminal. Enter the question below in the Claude Code or Codex session running there. The CLI supplies hooks for those two assistants.

### Ask a question together

Paste this into **your coding assistant’s chat**:

> Ask Melitra: Four of six developers created an API key but never sent a successful request. We have one engineer for one day. Should we build a setup wizard? Tell me what the Multi would check first, then suggest where in this project we could check it.

On this turn, Melitra sends the question to the selected Multi. In Claude Code, explicitly asking Melitra displays its full answer in the hook message. The assistant can inspect the project with its own tools and attribute the Multi’s advice in its reply. The Multi sees the submitted prompt; the assistant supplies any repository findings.

For example, the Multi might suggest distinguishing “couldn’t find the example” from “tried it and got a 401.” Your assistant could then point to the quickstart and the code that reports authentication errors. The useful result is a specific check you can make before committing to the wizard. The wording and findings depend on the project.

Continue in the **same chat**. Give the Multi the new evidence you want it to consider:

> Ask Melitra: All four developers found the example and got a 401. What would you test first? Then inspect our example request and show me the smallest change that would test that idea.

### Choose when the Multi participates

Choose one setting in a **shell in your project**. It applies to Claude Code and Codex in that project. Omit `--project` to set your personal default. Project settings take precedence.

| If you want the Multi to… | Command | What happens on your next prompt |
| --- | --- | --- |
| Chime in automatically (default) | `melitra settings participation always --project` | “Should we build a setup wizard?” qualifies as a decision. Routine prompts such as “Run the tests” are skipped. |
| Wait until invited | `melitra settings participation manual --project` | Ask your assistant normally. Include “Ask Melitra” or “@Melitra” on a turn where you want its advice. |
| Stay out of the session | `melitra settings participation off --project` | The hook skips all prompts, including explicit invitations. Direct terminal sessions remain available. |

Automatic participation is checked when you submit a prompt. To skip just one turn, include “skip Melitra” in that prompt. Run `melitra configs` in the project shell to check the active Multi and effective mode. If another Multi is selected, run `melitra settings multi ReleaseReview --project`. In a new terminal, reactivate the environment with `source ~/.melitra-env/bin/activate`.

## Use a Multi

To ask a pre-built Multi, run `melitra templates ChiefTechnicalMulti "Question"`; it uses your own credits. To work with a Multi someone shared, use the session and one-shot examples below.

### Start, save and resume a session with a shared Multi

If a teammate shared a plugin ZIP, import it once. Use the name or ID printed by `melitra list` in place of `ReleaseReview`.

```sh
melitra use access --plugin ReleaseReview.zip
melitra list
melitra session --multi ReleaseReview
```

At the **session prompt**, try the following sequence. The first two lines are questions for the Multi. The slash commands save the conversation locally and return you to your shell.

```text
What is the smallest change that would test our onboarding hypothesis?
Which signal would tell us it worked?
/save
/end
```

Back in your **shell**, list saved sessions. Replace `ID` with the ID of the conversation you want to continue.

```sh
melitra history list
melitra session --resume ID
```

Use `/clear` for a fresh conversation, `/invite NAME` to bring another installed Multi into the discussion, and `/participants` to see who will receive your next question. Invited Multis can receive earlier turns. Saved sessions are stored locally in plaintext.

### Ask one question or review a file

Use `ask` for a single reply. This example previews a decision note locally. Run it in a scratch directory.

```sh
printf '%s\n' 'Four of six developers created a key but never sent a request.' > pilot.txt
melitra ask --multi ReleaseReview --file pilot.txt --preview-only "What should we test first?"
```

The preview shows the question, the attached text and the suggested response length. Once you have reviewed it, send it to the selected Multi. Add `--json` when another program will consume the reply.

```sh
melitra ask --multi ReleaseReview --file pilot.txt --json "What should we test first?"
```

## Build a Multi

### Build an onboarding review from a decision note

Suppose you want a Multi to help teammates on stalled developer pilots. Give it a decision you made, the evidence you used and what would have changed your mind. Here is a small source file you can create in a scratch directory.

```sh
cat > onboarding.md <<'NOTE'
When a developer creates an API key but never sends a first request,
watch one attempt before proposing a wizard. If the example is hard to
find, put a working request next to the key. If the request returns 401,
test the authentication instructions first. Measure successful requests.
NOTE
melitra build
```

Complete browser sign-in, choose Melitra compute and create a workspace named `OnboardingReview`. At **Sources**, supply `onboarding.md`. In the **Interview**, review the suggested answers and edit any that misrepresent your reasoning. Progress is saved to Studio. Run `melitra build` again to resume.


### Test the Multi and share it

After the interview, try a case that distinguishes two different recommendations. The example below gives the scripted vibe check a budget of one credit.

```sh
melitra build vibe OnboardingReview --prompt "All six developers found the example. Four got a 401. Would you change discovery or authentication first, and why?" --max-credits 1 --json
```

Check whether the reply uses the 401 evidence to recommend an authentication test. To evaluate more cases, run the interactive evaluation step and review the comparisons on the scorecard. Hosted build and evaluation steps use Builder credits.

```sh
melitra build evals OnboardingReview
melitra build scorecard OnboardingReview
melitra build install-share OnboardingReview
```

Follow the Studio link to set the lifetime request limit and download the evaluated trial Multi. Share the ZIP privately. A teammate can now import it with `melitra use access --plugin PATH_TO_ZIP` and start a session. Requests from all copies count toward the same limit.

## CLI options

| Task | Command or option | When to use it |
| --- | --- | --- |
| Select a Multi | `melitra session --multi NAME` | Start a multi-turn conversation. An installed ID also works. |
| Resume a saved conversation | `melitra session --resume ID` | Continue a snapshot saved with `/save`. Find its ID with `melitra history list`. |
| Attach context | `melitra ask --file PATH "Question"` | Include a UTF-8 file. Repeat `--file` for more files, or use `--diff` for tracked changes. |
| Inspect a request locally | `melitra ask --diff --preview-only "Review this change"` | Inspect the assembled prompt before spending credits. |
| Script a request | `melitra ask --json "Question"` | Read one JSON result on stdout. Use `--events` for progress on stderr. |
| Check build progress | `melitra build status OnboardingReview --json` | See the saved state before deciding which step to run next. |
| Limit scripted build costs | `--max-credits N` | Set a per-invocation budget for a scripted build step. The default is zero. |
| Explore commands | `melitra help session`, `melitra help build` | See the installed CLI’s options and examples. |

For repository inputs, multiplayer sessions, automation and build stages, see the [full CLI guide](../CLI.md).
