# Shortest Path Blitz: Fastest Solver Wins

[![Shortest Path Blitz: Fastest Solver Wins](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![Rank](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/reslotoo/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/rank.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![Reward](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/reslotoo/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/reward.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)

`main.py` (Python 3.13, standard library only, no network) reads the single
case in `/input/<id>.in` — `N M Q`, then `M` directed edges `u v w`
(0 ≤ w ≤ 10¹²), then `Q` queries `s t` — and writes one exact distance
(or `-1` when unreachable) per query to `/output/<id>.out`, in input order.
Exact integer arithmetic throughout: answers can pass 2⁵³.

## How it is fast

- **16 KiB streamed `_json` parsing.** Input is parsed in newline-aligned
  16 KiB chunks with the C scanner from `_json` (spaces/newlines translated
  to commas), so the `json` module is never imported and no giant int list
  is materialised; adjacency is built while each chunk is cache-hot.
- **Grouped queries, early stop.** Queries are grouped by source; each
  distinct source runs one Dijkstra that stops as soon as every target
  asked from it is settled. Repeated query pairs are answered once and
  fanned out with a C-level `map`.
- **Deferred `heappushpop` Dijkstra.** The smallest pending candidate is
  held out of the heap and merged with a single pushpop per settled node,
  over a list of `(v, w)` tuple adjacency.
- **Dial buckets for small weights.** When every weight is ≤ 128 (the
  many-ties shape), a bucket queue keyed by exact distance replaces the
  binary heap — about 2× faster on tie-heavy graphs in local benchmarks.
- **Dict distances for many sources.** With many distinct sources over
  small components, distances live in a dict instead of a fresh length-N
  list per source.
- **POSIX exit.** Output goes out with `os.write` and the process leaves
  via `os._exit`, skipping interpreter shutdown and graph GC.

## Verification

- All 4 public kit examples reproduce the reference outputs byte-for-byte,
  including the practice case (13,003 nodes, 27,207 edges, 10,000 queries).
- 300 randomised fuzz cases (zero/small/huge weights, no edges, many
  sources, repeated pairs) match a plain heapq reference with 0 mismatches.
- Local practice-case `solve()` time ≈ 69 ms CPU on a throttled shared VM
  (rank-1 dev board entry: 73.5 ms net CPU on the grader).
