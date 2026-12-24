from __future__ import absolute_import

from rpyyarv.rlib import (always_inline, dont_look_inside, elidable,
                          isconstant, we_are_jitted)

_WAYS = 4


def make_key_memo(min_bits, max_bits, with_refs=True):
    assert 1 <= min_bits <= max_bits <= 16

    class KeyMemo(object):
        def __init__(self):
            self.fills = 0
            self.flushes = 0
            self.grows = 0
            self._allocate(min_bits)

        def _allocate(self, bits):
            self.bits = bits
            self.mask = (1 << bits) - 1
            n = (1 << bits) * _WAYS
            self.keys = [0] * n
            if with_refs:
                self.vals = [None] * n
            else:
                self.ivals = [0] * n
            self.live = 0
            self.evictions = 0
            self.flip = 0

        def capacity(self):
            return (1 << self.bits) * _WAYS

        @always_inline
        def _bucket(self, key):
            return ((key >> 4) ^ (key >> 12)) & self.mask

        @always_inline
        def probe(self, key):
            if key == 0:
                return -1
            keys = self.keys
            base = self._bucket(key) << 2
            m0 = int(keys[base] == key)
            m1 = int(keys[base + 1] == key)
            m2 = int(keys[base + 2] == key)
            m3 = int(keys[base + 3] == key)
            if m0 | m1 | m2 | m3:
                return base + m1 + (m2 << 1) + (m3 * 3)
            return -1

        @always_inline
        def ref_at(self, slot):
            return self.vals[slot]

        @always_inline
        def int_at(self, slot):
            return self.ivals[slot]

        def _place(self, key):
            keys = self.keys
            base = self._bucket(key) << 2
            free = -1
            w = 0
            while w < _WAYS:
                at = base + w
                k = keys[at]
                if k == key:
                    return at, 0
                if k == 0 and free < 0:
                    free = at
                w += 1
            if free >= 0:
                return free, 1
            victim = self.flip
            self.flip = (victim + 1) & (_WAYS - 1)
            return base + victim, 2

        def _grow(self):
            old_keys = self.keys
            if with_refs:
                old_vals = self.vals
            else:
                old_ivals = self.ivals
            n = len(old_keys)
            self._allocate(self.bits + 1)
            self.grows += 1
            i = 0
            while i < n:
                k = old_keys[i]
                if k != 0:
                    e, how = self._place(k)
                    self.keys[e] = k
                    if with_refs:
                        self.vals[e] = old_vals[i]
                    else:
                        self.ivals[e] = old_ivals[i]
                    if how == 1:
                        self.live += 1
                i += 1

        def _claim(self, key):
            assert key != 0
            e, how = self._place(key)
            if how == 2:
                self.evictions += 1
                cap = len(self.keys)
                if self.bits < max_bits and (self.live * 2 >= cap or self.evictions >= 4):
                    self._grow()
                    e, how = self._place(key)
            self.fills += 1
            if how == 1:
                self.live += 1
            self.keys[e] = key
            return e

        def keep_int(self, key, v):
            e = self._claim(key)
            self.ivals[e] = v

        def keep_ref(self, key, r):
            e = self._claim(key)
            self.vals[e] = r

        def forget(self, key):
            if key == 0 or self.live == 0:
                return False
            keys = self.keys
            base = self._bucket(key) << 2
            w = 0
            while w < _WAYS:
                at = base + w
                if keys[at] == key:
                    keys[at] = 0
                    if with_refs:
                        self.vals[at] = None
                    else:
                        self.ivals[at] = 0
                    self.live -= 1
                    return True
                w += 1
            return False

        def forget_all(self):
            if self.live == 0:
                return
            keys = self.keys
            n = len(keys)
            i = 0
            while i < n:
                keys[i] = 0
                if with_refs:
                    self.vals[i] = None
                else:
                    self.ivals[i] = 0
                i += 1
            self.live = 0
            self.evictions = 0
            self.flushes += 1

        def stats(self):
            return 0, self.fills, self.flushes

        def shape(self):
            return self.capacity(), self.grows

    return KeyMemo


def make_partitioned_memo(min_bits, max_bits, with_refs=True):
    KeyMemo = make_key_memo(min_bits, max_bits, with_refs)

    class PartitionedMemo(object):
        def __init__(self):
            self.tables = {}
            self.active = []
            self.flushes = 0

        @elidable
        def for_key(self, part):
            memo = self.tables.get(part, None)
            if memo is None:
                memo = KeyMemo()
                self.tables[part] = memo
                self.active.append(memo)
            return memo

        def forget_part(self, part, only=0):
            memo = self.tables.get(part, None)
            if memo is None:
                return
            if only != 0:
                memo.forget(only)
            else:
                memo.forget_all()

        def forget_all(self):
            if len(self.active) == 0:
                return
            self.flushes += 1
            for memo in self.active:
                memo.forget_all()

        def stats(self):
            fills = 0
            flushes = self.flushes
            for memo in self.active:
                fills += memo.fills
                flushes += memo.flushes
            return 0, fills, flushes

        def shape(self):
            total = 0
            grows = 0
            for memo in self.active:
                total += memo.capacity()
                grows += memo.grows
            return total, grows

    return PartitionedMemo


def with_memo(memos, table, with_refs):
    @dont_look_inside
    def miss(memo, key, part):
        entry = table.entry(key, part)
        if key != 0 and entry.lasts():
            if with_refs:
                memo.keep_ref(key, entry.answer)
            else:
                memo.keep_int(key, entry.answer)
        return entry.answer

    @dont_look_inside
    def probe(memo, key, part):
        slot = memo.probe(key)
        if slot >= 0:
            if with_refs:
                return memo.ref_at(slot)
            return memo.int_at(slot)
        return miss(memo, key, part)

    @always_inline
    def lookup(key, part):
        if we_are_jitted() and isconstant(part) and not isconstant(key):
            return probe(memos.for_key(part), key, part)
        return table.find(key, part)

    return lookup
