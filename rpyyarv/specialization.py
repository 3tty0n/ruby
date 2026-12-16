from __future__ import absolute_import

from rpyyarv.rlib import (always_inline, compute_identity_hash,
                          dont_look_inside, elidable, isconstant, promote)


class Rung(object):
    _immutable_fields_ = ['level?']

    def __init__(self):
        self.level = 0
        self.last = 0
        self.seen = None
        self.reports = 0
        self.misses = 0


def make_ladder(limits, budgets=None):
    limits = list(limits)
    assert len(limits) >= 1
    for n in limits:
        assert n >= 1
    top = len(limits)
    if budgets is None:
        budgets = [0] * top
    budgets = list(budgets)
    assert len(budgets) == top

    class _Ladder(object):
        def __init__(self):
            self.keep = False
            self.sites = []
            self.rungs = 0
            self.reports = 0
            self.climbs = 0

    ladder = _Ladder()

    @elidable
    def _rung(site):
        r = site.rung
        if r is None:
            r = Rung()
            site.rung = r
            ladder.rungs += 1
            if ladder.keep:
                ladder.sites.append(site)
        return r

    def _limit(at):
        for i in range(top):
            if i == at:
                return limits[i]
        return 0

    def _budget(at):
        for i in range(top):
            if i == at:
                return budgets[i]
        return 0

    @dont_look_inside
    def _observe(site, at, ident):
        r = site.rung
        if r is None or r.level != at or at >= top:
            return
        ladder.reports += 1
        r.reports += 1
        r.last = ident
        seen = r.seen
        if seen is None:
            seen = []
            r.seen = seen
            r.misses = 0
        r.misses += 1
        budget = _budget(at)
        if budget == 0 or r.misses <= budget:
            if ident in seen:
                return
            if len(seen) < _limit(at):
                seen.append(ident)
                return
        r.seen = None
        r.last = 0
        ladder.climbs += 1
        r.level = at + 1

    @always_inline
    def _offtrace(site, at, ident):
        r = site.rung
        if r is not None and r.level == at and r.last != ident:
            _observe(site, at, ident)

    def _ident(obj):
        return 0 if obj is None else compute_identity_hash(obj)

    class Ladder(object):
        LEVELS = top + 1
        LIMITS = limits
        BUDGETS = budgets

        @staticmethod
        def level(site):
            return _rung(site).level

        @staticmethod
        @always_inline
        def current(site):
            r = site.rung
            return -1 if r is None else r.level

        @staticmethod
        @always_inline
        def observe(site, at, key):
            _offtrace(site, at, key)

        @staticmethod
        @always_inline
        def observe_ref(site, at, obj):
            r = site.rung
            if r is not None and r.level == at:
                _offtrace(site, at, _ident(obj))

        @staticmethod
        @always_inline
        def key_int(site, at, key):
            key = promote(key)
            if not isconstant(key):
                _observe(site, at, key)
            return key

        @staticmethod
        @always_inline
        def key_ref(site, at, obj):
            obj = promote(obj)
            if not isconstant(obj):
                _observe(site, at, _ident(obj))
            return obj

        @staticmethod
        def keep_sites():
            ladder.keep = True

        @staticmethod
        def stats():
            return ladder.reports, ladder.climbs, ladder.rungs

        @staticmethod
        def census():
            out = [0] * (top + 1)
            for site in ladder.sites:
                r = site.rung
                assert r is not None
                out[r.level] += 1
            return out

        @staticmethod
        def busiest(n):
            out = []
            for site in ladder.sites:
                r = site.rung
                assert r is not None
                at = len(out)
                while at > 0 and out[at - 1][2] < r.reports:
                    at -= 1
                assert at >= 0
                if at < n:
                    out.insert(at, (site, r.level, r.reports,
                                    0 if r.seen is None else len(r.seen)))
                    if len(out) > n:
                        out.pop()
            return out

    return Ladder
