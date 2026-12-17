"""Plan prepared paper spreads for already printed music, using known rests."""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re


MAX_VISITS = 200


@dataclass(frozen=True)
class Spread:
    start: int
    end: int
    pages: tuple[int, ...]


def read_visits(path):
    """Return consecutive visit blocks and optional cues keyed by visit boundary."""
    blocks, cues = [], {}
    count = 0
    for index, block in enumerate(path.read_text(encoding="utf-8").split("|"), 1):
        block = block.lstrip()
        if block.startswith("["):
            if index == 1:
                raise ValueError("a swap cue must follow a | between visits")
            raw, close, block = block[1:].partition("]")
            if not close:
                raise ValueError(f"section {index}: missing ] after swap cue")
            cue = raw.strip(" ")
            if not re.fullmatch(r"[ -~]{1,72}", cue) or "[" in cue:
                raise ValueError(f"section {index}: swap cue needs 1 to 72 printable ASCII characters")
            cues[count] = cue
        words = block.split()
        if not words:
            raise ValueError(f"section {index}: a swap must be between page visits")
        if any(not re.fullmatch(r"[1-9][0-9]{0,4}", word) for word in words):
            raise ValueError(f"section {index}: pages must be whole numbers 1 to 99,999")
        count += len(words)
        if count > MAX_VISITS:
            raise ValueError(f"maximum {MAX_VISITS} page visits")
        blocks.append(tuple(map(int, words)))
    return blocks, cues


def blocked_sections(blocks, slots):
    """Each indivisible section that itself needs more visible pages."""
    count = 0
    blocked = []
    for block in blocks:
        unique = tuple(dict.fromkeys(block))
        if len(unique) > slots:
            blocked.append(Spread(count, count + len(block), unique))
        count += len(block)
    return blocked


def plan(blocks, slots):
    """Minimize spread count, then paper count; tie: longest first spread."""
    boundaries = [0]
    for block in blocks:
        boundaries.append(boundaries[-1] + len(block))
    size = len(blocks)
    costs = {size: (0, 0)}
    next_spread = {}
    for start in range(size - 1, -1, -1):
        available = {}
        best = None
        for end in range(start + 1, size + 1):
            available.update(dict.fromkeys(blocks[end - 1]))
            if len(available) > slots:
                break
            if end not in costs:
                continue
            count, sheets = costs[end]
            scored = (1 + count, len(available) + sheets, -end)
            if best is None or scored < best:
                best = scored
                next_spread[start] = (end, tuple(available))
        if best is not None:
            costs[start] = best[:2]
    if 0 not in costs:
        return None
    result, start = [], 0
    while start != size:
        end, pages = next_spread[start]
        result.append(Spread(boundaries[start], boundaries[end], pages))
        start = end
    return result


def print_plan(blocks, spreads, cues):
    counts = Counter(page for spread in spreads for page in spread.pages)
    swaps = len(spreads) - 1
    print(f"READY | {len(spreads)} spread{'s' if len(spreads) != 1 else ''}, "
          f"{swaps} swap{'s' if swaps != 1 else ''}, {sum(counts.values())} paper sheets")
    print("Paper to prepare: " + ", ".join(f"p{p} x{counts[p]}" for p in sorted(counts)))
    visits = [page for block in blocks for page in block]
    for index, spread in enumerate(spreads, 1):
        if index == 1:
            print("Before starting:")
        else:
            context = f"After visit {spread.start} (page {visits[spread.start - 1]})"
            cue = cues.get(spread.start)
            if cue:
                print(f"{context}, at this cue: {cue}")
            else:
                print(f"{context}, at your marked rest:")
        layout = " | ".join(f"p{page}" for page in spread.pages)
        reach = " -> ".join(f"p{page}" for page in visits[spread.start:spread.end])
        print(f"  Spread {index}, left to right: {layout}")
        print(f"  Read: {reach}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("visits", type=Path, help="file with page numbers and | at usable rests (optional: |[cue])")
    parser.add_argument("--slots", type=int, required=True, help="simultaneously visible page positions (1-4)")
    args = parser.parse_args()
    try:
        if not 1 <= args.slots <= 4:
            raise ValueError("--slots must be 1 to 4")
        blocks, cues = read_visits(args.visits)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"stand-spread: {exc}\n")
    blocked = blocked_sections(blocks, args.slots)
    if blocked:
        print(f"BLOCKED | the stand has {args.slots} page positions")
        for section in blocked:
            pages = ", ".join(f"p{p}" for p in section.pages)
            print(f"  Visits {section.start + 1}-{section.end} can't be split; "
                  f"need {len(section.pages)} visible pages ({pages}).")
        print(f"At least {max(len(s.pages) for s in blocked)} positions are needed without another rest.")
        return 1
    print_plan(blocks, plan(blocks, args.slots), cues)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
