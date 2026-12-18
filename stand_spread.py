"""Plan prepared paper spreads for already printed music, using known rests."""

import argparse
from collections import Counter
from dataclasses import dataclass
from itertools import accumulate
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


def baseline_spreads(blocks, swaps):
    """Use exactly the supplied rest boundaries; never optimize the baseline."""
    if len(swaps) != len(set(swaps)):
        raise ValueError("duplicate visit number in --baseline-swaps")
    ends = list(accumulate(map(len, blocks)))
    invalid = sorted(set(swaps).difference(ends[:-1]))
    if invalid:
        raise ValueError(f"--baseline-swaps must use marked rests; invalid visits: {invalid}")
    visits = [page for block in blocks for page in block]
    boundaries = [0, *sorted(swaps), ends[-1]]
    return [Spread(a, b, tuple(dict.fromkeys(visits[a:b])))
            for a, b in zip(boundaries, boundaries[1:])]


def print_baseline(baseline, slots):
    blocked = [spread for spread in baseline if len(spread.pages) > slots]
    chosen = ", ".join(str(spread.end) for spread in baseline[:-1]) or "none"
    print(f"Supplied baseline | swaps after visits: {chosen}.")
    if blocked:
        print(f"  Does not fit the stand's {slots} visible positions:")
        for spread in blocked:
            print(f"  Visits {spread.start + 1}-{spread.end} "
                  f"need {len(spread.pages)} visible pages.")
    else:
        swaps = len(baseline) - 1
        sheets = sum(len(spread.pages) for spread in baseline)
        print(f"  Fits: {swaps} swap{'s' if swaps != 1 else ''}, "
              f"{sheets} paper sheet{'s' if sheets != 1 else ''}.")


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
    parser.add_argument("--baseline-swaps", nargs="*", type=int, action="append", metavar="VISIT",
                        help="compare a supplied swap list with the recommended plan")
    args = parser.parse_args()
    try:
        if not 1 <= args.slots <= 4:
            raise ValueError("--slots must be 1 to 4")
        blocks, cues = read_visits(args.visits)
        baseline = None
        if args.baseline_swaps is not None:
            if len(args.baseline_swaps) != 1:
                raise ValueError("provide --baseline-swaps only once")
            baseline = baseline_spreads(blocks, args.baseline_swaps[0])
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
        if baseline is not None:
            print_baseline(baseline, args.slots)
        return 1
    print_plan(blocks, plan(blocks, args.slots), cues)
    if baseline is not None:
        print_baseline(baseline, args.slots)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
