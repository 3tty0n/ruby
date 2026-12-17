from __future__ import absolute_import

from rpyyarv.rlib import LONG_BIT, intmask, move_to_end, r_uint

_MUL_A = r_uint(0x9E3779B97F4A7C15)
_MUL_B = r_uint(0xC2B2AE3D27D4EB4F)
_STRIDE = 4
_WAYS = 4


class MissCensus(object):
    def __init__(self, size):
        self.size = size
        self.seen = {}
        self.recent = {}
        self.cold = 0
        self.conflict = 0
        self.capacity = 0
        self.evictions = 0
        self.live = 0
        self.peak_live = 0
        self.peak_keys = 0

    def hit(self, a, b):
        key = (a, b)
        if key in self.recent:
            move_to_end(self.recent, key)

    def miss(self, a, b):
        key = (a, b)
        if key not in self.seen:
            self.cold += 1
        elif key in self.recent:
            self.conflict += 1
        else:
            self.capacity += 1

    def claim(self, a, b, evicted, was_live):
        if evicted:
            self.evictions += 1
        elif not was_live:
            self.live += 1
            if self.live > self.peak_live:
                self.peak_live = self.live
        key = (a, b)
        self.seen[key] = True
        if len(self.seen) > self.peak_keys:
            self.peak_keys = len(self.seen)
        if key in self.recent:
            move_to_end(self.recent, key)
            return
        self.recent[key] = True
        while len(self.recent) > self.size:
            for oldest in self.recent:
                del self.recent[oldest]
                break

    def flush(self):
        self.seen.clear()
        self.recent.clear()
        self.live = 0

    def counts(self):
        return [self.cold, self.conflict, self.capacity, self.evictions,
                self.live, self.peak_live, self.peak_keys]


def make_memo(min_bits, max_bits, with_refs=True):
    assert 1 <= min_bits <= max_bits <= 24
    ways = _WAYS

    class Memo(object):
        def __init__(self):
            self.epoch = 1
            self.probes = 0
            self.fills = 0
            self.flushes = 0
            self.grows = 0
            self.census = None
            self._allocate(min_bits)

        def _allocate(self, bits):
            self.bits = bits
            self.shift = LONG_BIT - bits
            n = (1 << bits) * ways
            self.words = [0] * (n * _STRIDE)
            if with_refs:
                self.refs = [None] * n
            self.victims = [0] * (1 << bits)
            self.live = 0
            self.evictions = 0
            self.since = 0
            self.due = False

        def capacity(self):
            return (1 << self.bits) * ways

        def keep_census(self):
            self.census = MissCensus(self.capacity())

        def _first(self, a, b):
            h = r_uint(r_uint(a) * _MUL_A + r_uint(b) * _MUL_B)
            return intmask(h >> self.shift) * ways

        def find(self, a, b, bit):
            self.probes += 1
            self.since += 1
            words = self.words
            first = self._first(a, b)
            w = 0
            while w < ways:
                at = (first + w) * _STRIDE
                if words[at] == a and words[at + 1] == b and \
                        words[at + 2] >> 2 == self.epoch:
                    if words[at + 2] & bit:
                        if self.census is not None:
                            self.census.hit(a, b)
                        return first + w
                    if self.census is not None:
                        self.census.cold += 1
                    return -1
                w += 1
            if self.census is not None:
                self.census.miss(a, b)
            return -1

        def int_at(self, e):
            return self.words[e * _STRIDE + 3]

        def ref_at(self, e):
            return self.refs[e]

        def _place(self, a, b):
            words = self.words
            first = self._first(a, b)
            free = -1
            w = 0
            while w < ways:
                at = (first + w) * _STRIDE
                if words[at + 2] >> 2 == self.epoch:
                    if words[at] == a and words[at + 1] == b:
                        return first + w, 0
                elif free < 0:
                    free = first + w
                w += 1
            if free >= 0:
                return free, 1
            s = first // ways
            victim = self.victims[s]
            self.victims[s] = (victim + 1) & (ways - 1)
            return first + victim, 2

        def _claim(self, a, b):
            e, how = self._place(a, b)
            self.fills += 1
            if how == 0:
                if self.census is not None:
                    self.census.claim(a, b, False, True)
                return e
            if how == 1:
                self.live += 1
            else:
                self.evictions += 1
                if self.bits < max_bits and \
                        self.evictions * 2 >= self.capacity() and \
                        self.evictions * 16 >= self.since:
                    self.due = True
            if self.census is not None:
                self.census.claim(a, b, how == 2, how == 2)
            at = e * _STRIDE
            self.words[at] = a
            self.words[at + 1] = b
            self.words[at + 2] = self.epoch << 2
            self.words[at + 3] = 0
            if with_refs:
                self.refs[e] = None
            return e

        def keep_int(self, a, b, bit, v):
            e = self._claim(a, b)
            at = e * _STRIDE
            self.words[at + 3] = v
            self.words[at + 2] |= bit

        def keep_ref(self, a, b, bit, r):
            e = self._claim(a, b)
            self.refs[e] = r
            self.words[e * _STRIDE + 2] |= bit

        def settle(self):
            if not self.due:
                return
            words = self.words
            n = self.capacity()
            if with_refs:
                refs = self.refs
            self._allocate(self.bits + 1)
            self.grows += 1
            if self.census is not None:
                self.census.size = self.capacity()
            i = 0
            while i < n:
                at = i * _STRIDE
                tag = words[at + 2]
                if tag >> 2 == self.epoch:
                    e, how = self._place(words[at], words[at + 1])
                    if how == 1:
                        self.live += 1
                    to = e * _STRIDE
                    self.words[to] = words[at]
                    self.words[to + 1] = words[at + 1]
                    self.words[to + 2] = tag
                    self.words[to + 3] = words[at + 3]
                    if with_refs:
                        self.refs[e] = refs[i]
                i += 1

        def forget_all(self):
            self.epoch += 1
            self.live = 0
            self.flushes += 1
            if self.census is not None:
                self.census.flush()

        def stats(self):
            return self.probes, self.fills, self.flushes

        def shape(self):
            return self.capacity(), self.grows

        def census_counts(self):
            if self.census is None:
                return []
            return self.census.counts()

    return Memo
