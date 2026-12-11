"""Shortest Path Blitz solver (Merisa).

Reads the single case in /input/<id>.in, writes answers to /output/<id>.out.
Format: "N M Q", M directed edges "u v w" (0 <= w <= 10^12), Q queries
"s t"; one exact distance (or -1) per query, in input order.

Speed design, shaped by the live leaderboard's top entries:
- Input is parsed in 16 KiB newline-aligned chunks with the C scanner from
  _json (spaces/newlines translated to commas), so no json module import and
  no giant int list is ever materialised; adjacency is built while each
  chunk is still cache-hot.
- Adjacency is a list of (v, w) tuple lists; queries are grouped by source
  so each distinct source runs one Dijkstra that stops as soon as every
  target asked from it is settled.
- Dijkstra uses a deferred heappushpop: the smallest pending candidate is
  held out of the heap and merged with one pushpop per settled node.
- When every weight is <= 128 (the many-ties shape), a Dial bucket queue
  keyed by exact distance replaces the binary heap.
- With many distinct sources (small components), distances live in a dict
  instead of a fresh length-N list per source.
- Output is written with os.write and the process leaves via os._exit,
  skipping interpreter shutdown and garbage collection of the graph.
Exact integer arithmetic throughout (answers can pass 2^53).
"""
from os import listdir, _exit
from gc import disable as gc_disable
from _json import make_scanner
from _heapq import heappush, heappop, heappushpop

INF = 1 << 62
TR = {32: 44, 10: 44}  # space, LF -> comma, for the _json scanner


class _Dec:
    # Minimal stand-in for json.JSONDecoder; make_scanner reads these attrs.
    strict = True
    object_hook = None
    object_pairs_hook = None
    parse_float = float
    parse_int = int
    parse_constant = None
    memo = {}


scan = make_scanner(_Dec())


def parse_ints(seg):
    """All ints in a bytes segment of space/LF separated decimals."""
    tail = '0]' if seg[-1:] == b'\n' else ',0]'
    a = scan('[' + seg.decode('latin1').translate(TR) + tail, 0)[0]
    a.pop()  # sentinel
    return a


def solve(data):
    gc_disable()
    hp, ho, hpp = heappush, heappop, heappushpop
    inf = INF
    nl = data.index(b'\n')
    n, m, q = map(int, data[:nl].split())
    if not m:
        qints = parse_ints(data[nl + 1:])
        return [0 if s == t else -1
                for s, t in zip(qints[0:2 * q:2], qints[1:2 * q:2])]
    adj = [[] for _ in range(n)]
    qints = []
    maxw = 0
    pos = nl + 1
    edges_left = m
    carry = []
    end_all = len(data)
    while pos < end_all:
        end = pos + 16384
        if end >= end_all:
            end = end_all
        else:
            end = data.rindex(b'\n', pos, end) + 1
        a = parse_ints(data[pos:end])
        pos = end
        if carry:
            a = carry + a
            carry = []
        if edges_left:
            take = edges_left * 3
            if take > len(a):
                take = len(a) // 3 * 3
            if take:
                if maxw <= 128:
                    wmax = max(a[2:take:3])
                    if wmax > maxw:
                        maxw = wmax
                it = iter(a[:take])
                for u, v, w in zip(it, it, it):
                    adj[u].append((v, w))
                edges_left -= take // 3
            if take < len(a):
                if edges_left:
                    carry = a[take:]
                else:
                    qints += a[take:]
        else:
            qints += a
    if carry:
        qints += carry
    ss = qints[0:2 * q:2]
    ts = qints[1:2 * q:2]
    # Repeated-pair shape (50k queries over a handful of pairs): dedupe
    # before grouping, answer distinct pairs once, fan out with a C map.
    fanout = None
    uniq = None
    if q >= 20000:
        pairs = list(zip(ss, ts))
        uniq = dict.fromkeys(pairs)
        if len(uniq) * 2 < q:
            fanout = pairs
        else:
            uniq = None
    groups = {}
    for s, t in (uniq if uniq is not None else zip(ss, ts)):
        e = groups.get(s)
        if e is None:
            groups[s] = [t]
        else:
            e.append(t)
    many_sources = len(groups) > 16
    dial = maxw <= 128 and not many_sources
    answers = {}
    for s, targets in groups.items():
        need = set(targets)
        if len(need) == 1 and s in need:
            answers[s] = {s: 0}
            continue
        if not adj[s]:
            answers[s] = {t: (0 if t == s else -1) for t in need}
            continue
        if dial:
            dist = [inf] * n
            dist[s] = 0
            buckets = {0: [s]}
            heap = [0]
            while heap:
                d = ho(heap)
                b = buckets.pop(d, None)
                if b is None:
                    continue
                for u in b:
                    if dist[u] != d:
                        continue
                    if u in need:
                        need.discard(u)
                        if not need:
                            break
                    for v, w in adj[u]:
                        nd = d + w
                        if nd < dist[v]:
                            dist[v] = nd
                            if nd == d:
                                b.append(v)
                            else:
                                e = buckets.get(nd)
                                if e is None:
                                    buckets[nd] = [v]
                                    hp(heap, nd)
                                else:
                                    e.append(v)
                if not need:
                    break
            answers[s] = {t: (dist[t] if dist[t] < inf else -1)
                          for t in set(targets)}
        elif many_sources:
            dist = {s: 0}
            get = dist.get
            heap = []
            pend = (0, s)
            while True:
                if heap:
                    if pend is None:
                        d, u = ho(heap)
                    else:
                        d, u = hpp(heap, pend)
                        pend = None
                elif pend is not None:
                    d, u = pend
                    pend = None
                else:
                    break
                if d != get(u):
                    continue
                if u in need:
                    need.discard(u)
                    if not need:
                        break
                for v, w in adj[u]:
                    nd = d + w
                    if nd < get(v, inf):
                        dist[v] = nd
                        e = (nd, v)
                        if pend is None:
                            pend = e
                        elif e < pend:
                            hp(heap, pend)
                            pend = e
                        else:
                            hp(heap, e)
            answers[s] = {t: get(t, -1) for t in set(targets)}
        else:
            dist = [inf] * n
            dist[s] = 0
            heap = []
            pend = (0, s)
            while True:
                if heap:
                    if pend is None:
                        d, u = ho(heap)
                    else:
                        d, u = hpp(heap, pend)
                        pend = None
                elif pend is not None:
                    d, u = pend
                    pend = None
                else:
                    break
                if d != dist[u]:
                    continue
                if u in need:
                    need.discard(u)
                    if not need:
                        break
                for v, w in adj[u]:
                    nd = d + w
                    if nd < dist[v]:
                        dist[v] = nd
                        e = (nd, v)
                        if pend is None:
                            pend = e
                        elif e < pend:
                            hp(heap, pend)
                            pend = e
                        else:
                            hp(heap, e)
            answers[s] = {t: (dist[t] if dist[t] < inf else -1)
                          for t in set(targets)}
    globals()['_keep'] = (adj, qints, groups)  # freed by _exit, not decref
    if fanout is not None:
        amap = {(s, t): answers[s][t] for s, t in uniq}
        return list(map(amap.get, fanout))
    return [answers[s][t] for s, t in zip(ss, ts)]


def main():
    try:
        names = [x for x in listdir('/input') if x.endswith('.in')]
    except OSError:
        names = []
    if names:
        name = names[0]
        with open('/input/' + name, 'rb') as f:
            data = f.read()
        out = ('\n'.join(map(str, solve(data))) + '\n').encode()
        stem = name[:-3] if name.endswith('.in') else name
        try:
            fd = open('/output/' + stem + '.out', 'wb')
        except OSError:
            from os import makedirs
            makedirs('/output', exist_ok=True)
            fd = open('/output/' + stem + '.out', 'wb')
        with fd:
            fd.write(out)
    else:
        # Local fallback only; grading always mounts /input and /output.
        import sys
        data = sys.stdin.buffer.read()
        if data:
            sys.stdout.write('\n'.join(map(str, solve(data))) + '\n')
            sys.stdout.flush()
    _exit(0)


if __name__ == '__main__':
    main()
