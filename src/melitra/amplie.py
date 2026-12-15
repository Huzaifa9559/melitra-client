"""Compact line-art animation of Studio's Amplie."""
import math

BODY = (
    "  ●╮     ╭●  ",
    " ╭─┴─────┴─╮ ",
    "╭╯ ╭─────╮ ╰╮",
    "┤  │ ^ ^ │  ├",
    "┤  ╰─────╯  ├",
    "╰╮    ○    ╭╯",
    " ╰─────────╯ ",
)

# Every wing closes against the same two rows of the body.
WINGS = (
    ("    ", " ╭─╮", " ╰╮╰", "  ╰─"),
    ("    ", "╭──╮", "╰╮ ╰", " ╰──"),
    ("    ", "╭─╮ ", "╰╮╰─", " ╰──"),
    ("╭─╮ ", "│ ╰╮", "╰╮ ╰", " ╰──"),
    (" ╭╮ ", " │╰╮", " ╰╮╰", "  ╰─"),
)
MIRROR = str.maketrans("╭╮╰╯", "╮╭╯╰")


def sprite(wing):
    rows = []
    for index, body in enumerate(BODY):
        side = wing[index-1] if 1 <= index <= 4 else "    "
        rows.append(side + body + side[::-1].translate(MIRROR))
    return rows


FRAMES = tuple(sprite(wing) for wing in WINGS)
WIDTH = len(FRAMES[0][0])


def flight(tick, width):
    phase = round(2 - 2 * math.cos(math.pi * tick / 5))
    travel = min(44, max(0, width - WIDTH))
    left = (width-WIDTH-travel)//2 + round(travel * (1-math.cos(math.pi*tick/40))/2)
    top = int(math.cos(math.pi*tick/10) > 0)
    rows = [""] * (len(BODY)+1)
    for index, line in enumerate(FRAMES[phase]):
        rows[top+index] = (" " * left + line).rstrip()
    return rows
