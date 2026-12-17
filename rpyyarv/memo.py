from __future__ import absolute_import

from rpyyarv.rlib import intmask, move_to_end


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
        if len(self.recent) > self.size:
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


def make_memo(bits):
    assert 1 <= bits <= 24
    size = 1 << bits
    mask = size - 1

    class Slot(object):
        def __init__(self):
            self.a = 0
            self.b = 0
            self.epoch = 0
            self.have = 0
            self.i = 0
            self.r = None

    class Memo(object):
        _immutable_fields_ = ['slots[*]']
        SIZE = size

        def __init__(self):
            self.slots = [Slot() for _ in range(size)]
            self.epoch = 1
            self.probes = 0
            self.fills = 0
            self.flushes = 0
            self.census = None

        def keep_census(self):
            self.census = MissCensus(size)

        def _slot(self, a, b):
            h = intmask((a >> 3) ^ (a >> 13) ^ (b * 0x2545F491))
            return self.slots[(h ^ (h >> 15)) & mask]

        def find(self, a, b, bit):
            self.probes += 1
            s = self._slot(a, b)
            if (s.epoch == self.epoch and s.a == a and s.b == b and
                    s.have & bit):
                if self.census is not None:
                    self.census.hit(a, b)
                return s
            if self.census is not None:
                if s.epoch == self.epoch and s.a == a and s.b == b:
                    self.census.cold += 1
                else:
                    self.census.miss(a, b)
            return None

        def _claim(self, a, b):
            s = self._slot(a, b)
            if s.epoch != self.epoch or s.a != a or s.b != b:
                if self.census is not None:
                    live = s.epoch == self.epoch and s.have != 0
                    self.census.claim(a, b, live, live)
                s.a = a
                s.b = b
                s.epoch = self.epoch
                s.have = 0
                s.i = 0
                s.r = None
            elif self.census is not None:
                self.census.claim(a, b, False, True)
            self.fills += 1
            return s

        def keep_int(self, a, b, bit, v):
            s = self._claim(a, b)
            s.i = v
            s.have |= bit

        def keep_ref(self, a, b, bit, r):
            s = self._claim(a, b)
            s.r = r
            s.have |= bit

        def forget_all(self):
            self.epoch += 1
            self.flushes += 1
            if self.census is not None:
                self.census.flush()

        def stats(self):
            return self.probes, self.fills, self.flushes

        def census_counts(self):
            if self.census is None:
                return []
            return self.census.counts()

    return Memo
