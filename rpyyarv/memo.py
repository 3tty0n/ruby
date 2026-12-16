from __future__ import absolute_import

from rpyyarv.rlib import intmask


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

        def _slot(self, a, b):
            h = intmask((a >> 3) ^ (a >> 13) ^ (b * 0x2545F491))
            return self.slots[(h ^ (h >> 15)) & mask]

        def find(self, a, b, bit):
            self.probes += 1
            s = self._slot(a, b)
            if (s.epoch == self.epoch and s.a == a and s.b == b and
                    s.have & bit):
                return s
            return None

        def _claim(self, a, b):
            s = self._slot(a, b)
            if s.epoch != self.epoch or s.a != a or s.b != b:
                s.a = a
                s.b = b
                s.epoch = self.epoch
                s.have = 0
                s.i = 0
                s.r = None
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

        def stats(self):
            return self.probes, self.fills, self.flushes

    return Memo
