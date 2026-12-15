"""Inline disclosure list for scorecard comparisons."""
import os
import select
import shutil
import sys
import textwrap

from .terminal import MINT, MUTED, PURPLE, RED, enabled, paint

VERDICTS = {"amp":"Multi wins", "vanilla":"Without Multi wins", "tie":"No difference"}


SHORT = {"amp":"Multi","vanilla":"No Multi","tie":"Tie"}
TONES = {"amp":MINT,"vanilla":RED}


def case_rows(cases, selected, expanded, width):
    rows = []
    focus = 0
    for index, case in enumerate(cases):
        active = index == selected
        if active:
            focus = len(rows)
        opened = active and expanded
        title = " ".join(case.get("title","").split()) or "Untitled case"
        winner = case.get("winner")
        verdict = SHORT.get(winner, "Skipped" if case.get("verdict") == "skipped" else "Pending")
        prefix = f"{'▾' if opened else '▸'} {index+1}  "
        space = max(2, width - len(prefix) - 9)
        short = title if len(title) <= space else title[:space-1].rstrip()+"…"
        line = prefix + short.ljust(space)
        tone = TONES.get(winner,MUTED)
        rows.append((paint(line, PURPLE) if active else line) + "  " + paint(verdict.rjust(7),tone))
        if opened:
            fields = []
            if short != title:
                fields.append(("Prompt",title))
            if case.get("reason"):
                fields.append(("Why",case["reason"]))
            elif not fields:
                fields.append(("Result",VERDICTS.get(winner,verdict)))
            for label, value in fields:
                wrapped = textwrap.wrap(value,width-12)
                for n,part in enumerate(wrapped):
                    rows.append("    "+paint(f"{label if n==0 else '':8}",MUTED)+part)
            rows.append("")
    return rows,focus


def read_key(fd):
    key = os.read(fd,1)
    if key == b"\x1b":
        while len(key)<6 and select.select([fd],[],[],.05)[0]:
            key += os.read(fd,1)
            if key[-1:] in (b"A",b"B",b"~"):
                break
    return key


def show_cases(cases):
    if not cases:
        return
    cols, height = shutil.get_terminal_size()
    if not (os.name=="posix" and enabled() and sys.stdin.isatty() and sys.stdout.isatty()
            and cols >= 36 and height >= 9):
        for i,case in enumerate(cases,1):
            print(f"\n{i}  {case.get('title','')}")
            print("   "+VERDICTS.get(case.get("winner"),"Pending"))
            if case.get("reason"):
                print("   "+case["reason"])
        return

    import termios
    import tty

    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd)
    selected = scroll = previous = 0
    expanded = False
    try:
        tty.setcbreak(fd)
        print("\033[?25l",end="")
        while True:
            cols,height = shutil.get_terminal_size()
            if cols < 36 or height < 9:
                break
            rows,focus = case_rows(cases,selected,expanded,cols-1)
            limit = max(5,height-11)
            start = min(max(0,len(rows)-limit),max(0,focus-1)+scroll)
            visible = rows[start:start+limit]
            hint = "↑↓ select   Enter toggle   q continue"
            if len(rows)>limit:
                hint += "   PgUp/Dn scroll"
            if len(hint)>=cols:
                hint = "↑↓ move  ↵ toggle  q next"
            block = ["",*visible,"",paint(hint,PURPLE)]
            if previous:
                print(f"\033[{previous}A\r\033[J",end="")
            print("\n".join(block),flush=True)
            previous = len(block)
            key = read_key(fd)
            if key in (b"q",b"Q",b"\x1b",b"\x04",b""):
                break
            if key in (b"\r",b"\n",b" "):
                expanded = not expanded
            elif key in (b"j",b"k",b"\x1b[A",b"\x1b[B",b"\x1bOA",b"\x1bOB"):
                selected = (selected + (1 if key==b"j" or key.endswith(b"B") else -1)) % len(cases)
            elif key in (b"\x1b[5~",b"\x1b[6~"):
                delta = limit-1 if key.endswith(b"6~") else 1-limit
                scroll = max(0,min(len(rows)-limit,start+delta)-max(0,focus-1))
                continue
            scroll = 0
    finally:
        termios.tcsetattr(fd,termios.TCSADRAIN,original)
        if previous:
            print("\033[1A\r\033[K",end="")
        print("\033[?25h",end="",flush=True)
