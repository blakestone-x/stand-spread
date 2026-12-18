# Stand Spread

Make a paper plan for a music stand before rehearsal. Write down the pages
you'll visit, including repeats, and mark the rests where you can change
the paper. Stand Spread tells you which pages to set out together.
It does not alter the score or turn pages for you.

## First run

With Python 3.10 or newer, from the project folder:

```sh
python3 stand_spread.py examples/reprise.visits --slots 3
```

```text
READY | 2 spreads, 1 swap, 4 paper sheets
Paper to prepare: p1 x1, p2 x1, p3 x1, p4 x1
Before starting:
  Spread 1, left to right: p3
  Read: p3
After visit 1 (page 3), at your marked rest:
  Spread 2, left to right: p1 | p4 | p2
  Read: p1 -> p4 -> p2 -> p1 -> p2
```

The invented plan changes paper at the first allowed rest. Holding the first
spread open for one more page also takes only one swap, but needs a second
copy of page 1. Keeping pages 1, 4 and 2 visible together means the performer
can glance back to pages 1 and 2 without changing sheets.

## Put the rehearsal cue on the plan

For a part with repeats, a visit number is easier to find if it names
the exact bar or rehearsal mark. Add an optional cue after a rest marker:
`|` still means you can swap there, and `|[Rehearsal B, long rest]` gives
that same rest a name.

```sh
python3 stand_spread.py examples/reprise-cues.visits --slots 3
```

The layout and sheet counts stay the same as the first example. The swap
instruction now reads:

```text
After visit 1 (page 3), at this cue: Rehearsal B, long rest
```

Copy the cue onto the outgoing paper spread before rehearsal. Only the
rests chosen for a swap appear in the plan; labels don't affect the
optimization. Use up to 72 printable ASCII characters per cue, without
square brackets or `|`.

## Compare the plan you're already using

Pass the visit numbers where your current setup swaps its entire spread:

```sh
python3 stand_spread.py examples/reprise.visits --slots 3 --baseline-swaps 2
```

The recommendation still uses one swap and four sheets. Your supplied plan
also uses one swap, but at visit 2 it needs five sheets. The comparison
counts the specified swaps exactly; it won't move them to make the baseline
fit. Pass `--baseline-swaps` with no visit numbers for a no-swap baseline.
Use the flag once, after the visit file, with distinct visit numbers at
marked rests. These are visit numbers, not page numbers.

If a supplied baseline doesn't fit, the report identifies its oversized
spreads. The exit code still describes the recommended plan; an infeasible
baseline does not make an otherwise valid recommendation infeasible.

## Plan within the paper you have

Use `--max-sheets COUNT` for the most paper you can prepare in total. Each
separately prepared spread takes one sheet per distinct page it contains;
a page on two spreads uses two sheets. There is no paper reuse across
prepared spreads. The planner still minimizes swaps, then paper, among
plans within the limit. A valid but infeasible limit exits 1 without a plan.

For a three-position stand and visits `1 | 2 | 4 | 3 | 2 | 1`, the normal
one-swap plan uses six sheets. With `--max-sheets 5`, the plan uses two
swaps and five sheets instead. A supplied baseline that fits the stand
but exceeds the paper limit is identified separately.

## Use an existing single copy of each page

If you have only one physical copy of each page, a total sheet limit is
not enough: a plan could still request two copies of one page. Ask for
`--one-copy-per-page` instead, or combine the two limits:

```sh
python3 stand_spread.py examples/one-copy.visits --slots 2 --one-copy-per-page
```

Without the flag, two positions suffice by putting repeated pages on
multiple prepared spreads. With the flag, pages 1 and 2 both return after
marked rests. Their overlapping repeat ranges mean visits 2-6 cannot be
split into separate spreads. The report names both pages and shows that
this section needs three visible positions. Change `--slots 2` to
`--slots 3` for a plan that uses one copy of each page and keeps the named
cues at the two usable swaps.

This mode keeps every occurrence of a page on the same spread. It doesn't
plan moving a physical sheet from one prepared spread to the next. Add
`--baseline-swaps` to see which extra copies your supplied plan would need;
that comparison still uses your original marked rests.

## Make your own plan

1. Number your existing single-sided pages. In a plain UTF-8 text file,
   type the page numbers in performance order, with spaces between them.
   If you revisit a page, list it again. Example: `3 | 1 | 4 2 | 1 2`.
2. Add a `|` **between** visits only where you have enough time to replace an
   entire prepared spread. The planner can skip an allowed rest, but cannot
   add one. Split a visit into two visits to the same page if you want to
   mark a rest in the middle of that page.
3. Run the command with your file and the number of sheets the stand can
   **show at once**. Prepare each spread separately using the copy counts.
   Repeated visits within a spread use the same sheet. A page needed in
   two separate preassembled spreads requires two sheets.

The algorithm minimizes full spread swaps, then total paper sheets. If
both are tied, it keeps the first spread open as long as possible and
applies the same preference to later spreads. Pages go left to right in
first-use order; there is no assumption that every visit proceeds rightward.

Limits: 1-4 visible sheet positions and at most 200 visits. Use page numbers
from 1 to 99,999 with no leading zeroes. The tool does not require PDFs or
notation files, and does not read, infer, scan or print scores. Confirm
legibility and swap time with the actual stand before playing. The model
doesn't move one sheet independently while keeping others in place.

| Exit | Meaning |
| --- | --- |
| 0 | Plan fits the supplied stand and allowed rests. |
| 1 | No plan fits the supplied rests, stand positions, or paper constraints. |
| 2 | Invalid, unreadable, or out-of-scope input; no feasibility decision. |

## Tests

```sh
python3 -m unittest -v
```

All examples are fictional. MIT licensed.
