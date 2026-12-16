"""Specialization cost control: a site promotes a key only while that pays.

A site climbs a fixed ladder of levels. Each level but the last promotes
one key of the guest's choosing (the guest numbers the levels and says
what each promotes); the last promotes none. Guest-independent; imports
only rpyyarv.rlib. See specialization.org.

    observe    every off-trace run of a traced site reports the key it
               carried at the site's level: the interpreter through
               observe/observe_ref, the blackhole through key_int/key_ref
               when it passes the promotion. A trace reports nothing (the
               key is a constant there).
    validate   a site keeps level `at` while it has seen at most
               limits[at] distinct keys off trace at that level.
    specialize below the limit key_int/key_ref promote: one guard_value.
               The level is a quasi-immutable read, a trace constant.
    recover    one key past the limit the site climbs one level: a
               quasi-immutable write that invalidates the traces which
               folded the old level. Levels only increase, so a site
               invalidates its traces at most len(limits) times.

Contract:
- A site is a guest object with a mutable attribute `rung`, None until a
  trace first asks for the site's level. The ladder alone writes it.
- Reports read and write only the ladder: a report performs no
  guest-visible work, so it may sit anywhere before the site's lookup.
- A site the JIT never traced has no rung and costs the interpreter one
  field read per run.

The factory runs at translation time.
"""
from __future__ import absolute_import

from rpyyarv.rlib import (always_inline, compute_identity_hash,
                          dont_look_inside, elidable, isconstant, promote)


class Rung(object):
    """One site's level, and the keys seen off trace at that level."""
    _immutable_fields_ = ['level?']

    def __init__(self):
        self.level = 0
        self.last = 0           # the last key reported: repeats are free
        self.seen = None        # distinct keys at this level, <= the limit
        self.reports = 0        # reports taken, all levels (diagnostic)


def make_ladder(limits):
    """A ladder of len(limits) + 1 levels; a site leaves level `at` after
    limits[at] + 1 distinct off-trace keys there."""
    limits = list(limits)
    assert len(limits) >= 1
    for n in limits:
        assert n >= 1
    top = len(limits)

    class _Ladder(object):
        def __init__(self):
            self.keep = False       # keep_sites() was called
            self.sites = []         # then: every site with a rung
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

    @dont_look_inside
    def _observe(site, at, ident):
        r = site.rung
        if r is None or r.level != at or at >= top:
            return              # never traced, or climbed already: stale
        ladder.reports += 1
        r.reports += 1
        r.last = ident
        seen = r.seen
        if seen is None:
            seen = []
            r.seen = seen
        if ident in seen:
            return
        if len(seen) < _limit(at):
            seen.append(ident)
            return
        r.seen = None
        r.last = 0
        ladder.climbs += 1
        r.level = at + 1        # invalidates the traces that folded `at`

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

        @staticmethod
        def level(site):
            """On a trace: the site's level, a constant. Gives the site
            its rung; the interpreter calls current() instead."""
            return _rung(site).level

        @staticmethod
        @always_inline
        def current(site):
            """Off trace: the site's level, or -1 if no trace asked yet."""
            r = site.rung
            return -1 if r is None else r.level

        @staticmethod
        @always_inline
        def observe(site, at, key):
            """The interpreter ran `site` at level `at` with integer key
            `key`. Free when the site is untraced or the key repeats."""
            _offtrace(site, at, key)

        @staticmethod
        @always_inline
        def observe_ref(site, at, obj):
            """observe for an object key (None allowed), by identity."""
            r = site.rung
            if r is not None and r.level == at:
                _offtrace(site, at, _ident(obj))

        @staticmethod
        @always_inline
        def key_int(site, at, key):
            """On a trace: promote an integer key for `site` at `at`."""
            key = promote(key)
            # Only the blackhole gets here with a variable key: in a trace
            # the key is now a constant.
            if not isconstant(key):
                _observe(site, at, key)
            return key

        @staticmethod
        @always_inline
        def key_ref(site, at, obj):
            """key_int for an object key (None allowed)."""
            obj = promote(obj)
            if not isconstant(obj):
                _observe(site, at, _ident(obj))
            return obj

        @staticmethod
        def keep_sites():
            """Diagnostic: remember every site given a rung from now on,
            for census() and busiest(). It keeps those sites alive."""
            ladder.keep = True

        @staticmethod
        def stats():
            """(reports taken, climbs, sites with a rung)."""
            return ladder.reports, ladder.climbs, ladder.rungs

        @staticmethod
        def census():
            """Kept sites at each level, bottom first (diagnostic)."""
            out = [0] * (top + 1)
            for site in ladder.sites:
                r = site.rung
                assert r is not None
                out[r.level] += 1
            return out

        @staticmethod
        def busiest(n):
            """Diagnostic: the n sites with the most reports, as
            (site, level, reports, keys seen at the level)."""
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
