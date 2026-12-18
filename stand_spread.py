"""Plan prepared paper spreads for already printed music, using known rests."""

import argparse
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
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


def single_copy_blocks(blocks):
    """Merge across rests that would force a page into two prepared spreads."""
    first, last = {}, {}
    visits = (page for block in blocks for page in block)
    for index, page in enumerate(visits, 1):
        first.setdefault(page, index)
        last[page] = index

    # A swap after visit N is legal exactly when no page occurs on both sides.
    locked = {}
    combined, pending, end = [], [], 0
    for block in blocks:
        pending.extend(block)
        end += len(block)
        repeats = {page for page in first if first[page] <= end < last[page]}
        if repeats:
            locked[end] = repeats
        else:
            combined.append(tuple(pending))
            pending = []
    return combined, locked


def plan(blocks, slots, max_sheets=None):
    """Minimize spreads, then sheets within budget; tie: longest first spread."""
    boundaries = [0, *accumulate(map(len, blocks))]
    size = len(blocks)

    @lru_cache(maxsize=None)
    def edges(start):
        available, choices = {}, []
        for end in range(start + 1, size + 1):
            available.update(dict.fromkeys(blocks[end - 1]))
            if len(available) > slots:
                break
            choices.append((end, tuple(available)))
        return choices

    @lru_cache(maxsize=None)
    def best(start, remaining):
        if start == size:
            return (0, 0), None
        choice = None
        for end, pages in edges(start):
            used = len(pages)
            if remaining is not None and used > remaining:
                continue
            rest = best(end, None if remaining is None else remaining - used)
            if rest is None:
                continue
            (spreads, sheets), _ = rest
            score = (1 + spreads, used + sheets)
            rank = (*score, -end)
            if choice is None or rank < choice[0]:
                choice = rank, (end, pages)
        if choice is None:
            return None
        rank, spread = choice
        return rank[:2], spread

    # Even using one spread per visit cannot consume more paper than visits.
    remaining = None if max_sheets is None or max_sheets >= boundaries[-1] else max_sheets
    if best(0, remaining) is None:
        return None
    result, start = [], 0
    while start < size:
        _, (end, pages) = best(start, remaining)
        result.append(Spread(boundaries[start], boundaries[end], pages))
        if remaining is not None:
            remaining -= len(pages)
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


def print_baseline(baseline, slots, max_sheets=None, one_copy=False):
    blocked = [spread for spread in baseline if len(spread.pages) > slots]
    chosen = ", ".join(str(spread.end) for spread in baseline[:-1]) or "none"
    print(f"Supplied baseline | swaps after visits: {chosen}.")
    counts = Counter(page for spread in baseline for page in spread.pages) if one_copy else {}
    extra = [f"p{page} x{n}" for page, n in sorted(counts.items()) if n > 1]
    if blocked:
        print(f"  Does not fit the stand's {slots} visible positions:")
        for spread in blocked:
            print(f"  Visits {spread.start + 1}-{spread.end} "
                  f"need {len(spread.pages)} visible pages.")
    else:
        swaps = len(baseline) - 1
        sheets = sum(len(spread.pages) for spread in baseline)
        print(f"  {'Fits the stand' if extra else 'Fits'}: {swaps} swap{'s' if swaps != 1 else ''}, "
              f"{sheets} paper sheet{'s' if sheets != 1 else ''}.")
        if max_sheets is not None and sheets > max_sheets:
            print(f"  The supplied baseline fits the stand, but exceeds the {max_sheets}-sheet limit.")
    if extra:
        print("  Needs extra copies: " + ", ".join(extra) + ".")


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
    parser.add_argument("--max-sheets", type=int, action="append", metavar="COUNT",
                        help="total paper allowed across all prepared spreads")
    parser.add_argument("--one-copy-per-page", action="store_true",
                        help="use each page on at most one separately prepared spread")
    args = parser.parse_args()
    try:
        if not 1 <= args.slots <= 4:
            raise ValueError("--slots must be 1 to 4")
        max_sheets = None
        if args.max_sheets is not None:
            if len(args.max_sheets) != 1 or args.max_sheets[0] < 0:
                raise ValueError("--max-sheets requires one nonnegative count")
            max_sheets = args.max_sheets[0]
        blocks, cues = read_visits(args.visits)
        baseline = None
        if args.baseline_swaps is not None:
            if len(args.baseline_swaps) != 1:
                raise ValueError("provide --baseline-swaps only once")
            baseline = baseline_spreads(blocks, args.baseline_swaps[0])
    except (OSError, ValueError) as exc:
        parser.exit(2, f"stand-spread: {exc}\n")
    one_copy = args.one_copy_per_page
    planning_blocks, locked = single_copy_blocks(blocks) if one_copy else (blocks, {})
    blocked = blocked_sections(planning_blocks, args.slots)
    if blocked:
        if one_copy:
            print(f"BLOCKED | one copy per page on a {args.slots}-position stand")
        else:
            print(f"BLOCKED | the stand has {args.slots} page positions")
        for section in blocked:
            pages = ", ".join(f"p{p}" for p in section.pages)
            print(f"  Visits {section.start + 1}-{section.end} can't be split; "
                  f"need {len(section.pages)} visible pages ({pages}).")
            repeats = sorted({p for end, crossing in locked.items()
                              if section.start < end < section.end for p in crossing})
            if repeats:
                labels = ", ".join(f"p{p}" for p in repeats)
                print(f"    Repeated pages crossing a marked rest in this section: {labels}.")
        reason = "with one copy per page" if one_copy else "without another rest"
        print(f"At least {max(len(s.pages) for s in blocked)} positions are needed {reason}.")
        if baseline is not None:
            print_baseline(baseline, args.slots, max_sheets, one_copy)
        return 1
    spreads = plan(planning_blocks, args.slots, max_sheets)
    if spreads is None:
        constraint = "with one copy per page" if one_copy else "at the marked rests"
        print(f"BLOCKED | no plan fits the {max_sheets}-sheet limit {constraint}")
    else:
        print_plan(blocks, spreads, cues)
    if baseline is not None:
        print_baseline(baseline, args.slots, max_sheets, one_copy)
    return 1 if spreads is None else 0


if __name__ == "__main__":
    raise SystemExit(main())
