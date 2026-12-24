from __future__ import absolute_import

from rpyyarv.rlib import (always_inline, dont_look_inside, elidable,
                          isconstant, not_in_trace, unrolling_iterable,
                          we_are_jitted)


class Epoch(object):
    pass


class Signal(object):
    _immutable_fields_ = ['epoch?']

    def __init__(self):
        self.epoch = Epoch()

    def fire(self):
        self.epoch = Epoch()


def _spread(word):
    return word ^ (word >> 3) ^ (word >> 13)


class Signals(object):
    _immutable_fields_ = ['cells[*]']

    def __init__(self, size):
        assert size & (size - 1) == 0
        self.cells = [Signal() for _ in range(size)]

    def of(self, word):
        return self.cells[_spread(word) & (len(self.cells) - 1)]

    def fire_all(self):
        for cell in self.cells:
            cell.fire()


class AnswerTable(object):
    def forget_words(self, dead):
        raise NotImplementedError

    def drop_stale(self):
        raise NotImplementedError

    def size(self):
        raise NotImplementedError


class AnswerDomain(object):
    _immutable_fields_ = ['checking?']

    def __init__(self, hold):
        self.hold = hold
        self.tables = []
        self.checking = False
        self.stale = []

    def forget_words(self, dead):
        for table in self.tables:
            table.forget_words(dead)

    def drop_stale(self):
        for table in self.tables:
            table.drop_stale()

    def table(self, name, ask, signals, words, same=None, release=None,
              arm=None, reenters=False):
        table = make_table(self, name, ask, signals, words, same, release,
                           arm, reenters)
        self.tables.append(table)
        return table


RECENT = 1024


def make_table(domain, name, ask, signals, words, same, release, arm,
               reenters):
    hold = domain.hold
    nkeys = ask.__code__.co_argcount
    nsignals = len(signals(*([1] * nkeys)))
    each_key = unrolling_iterable(range(nkeys))
    each_word = unrolling_iterable(words)
    each_signal = unrolling_iterable(range(nsignals))

    class Entry(object):
        _immutable_fields_ = ['key', 'answer', 'signals', 'epochs']

        def __init__(self, key, answer, signals, epochs):
            self.key = key
            self.answer = answer
            self.signals = signals
            self.epochs = epochs

        def is_stale(self):
            for i in each_signal:
                if self.signals[i].epoch is not self.epochs[i]:
                    return True
            return False

    class Table(AnswerTable):
        def __init__(self):
            self.entries = {}
            self.recent = [None] * RECENT

        @always_inline
        def find(self, *key):
            if not we_are_jitted():
                entry = self._look(*key)
            elif not _all_constant(key):
                entry = self.peek(*key)
            else:
                epochs = _epochs(signals(*key))
                entry = self._read(*(key + epochs))
                if entry is None and not reenters:
                    self._fill_untraced(*key)
                    entry = self._read(*(key + epochs))
            if entry is None:
                entry = self._fill(*key)
            elif domain.checking and not we_are_jitted():
                self._check(entry)
            return entry.answer

        @elidable
        def _read(self, *args):
            return self._look(*args[:nkeys])

        @dont_look_inside
        def peek(self, *key):
            return self._look(*key)

        def _look(self, *key):
            place = _place(key)
            entry = self.recent[place]
            if entry is None or not _same_key(entry.key, key):
                entry = self.entries.get(key, None)
                if entry is None:
                    return None
                self.recent[place] = entry
            return None if entry.is_stale() else entry

        @dont_look_inside
        def _fill(self, *key):
            entry = self._look(*key)
            if entry is None:
                for i in each_word:
                    hold(key[i])
                fired = signals(*key)
                epochs = _epochs(fired)
                lasting = arm is None or arm(*key)
                entry = Entry(key, ask(*key), fired, epochs)
                if lasting:
                    self._drop(key)
                    self.entries[key] = entry
                    self.recent[_place(key)] = entry
            return entry

        @not_in_trace
        def _fill_untraced(self, *key):
            self._fill(*key)

        def _drop(self, key):
            if key in self.entries:
                if release is not None:
                    release(self.entries[key].answer)
                del self.entries[key]
                self.recent[_place(key)] = None

        @dont_look_inside
        def _check(self, entry):
            answer = ask(*entry.key)
            if entry.is_stale():
                return
            if same is not None:
                ok = same(entry.answer, answer)
            else:
                ok = entry.answer == answer
            if not ok:
                where = name
                for i in each_key:
                    where += ' %d' % entry.key[i]
                domain.stale.append(where)

        def forget_words(self, dead):
            gone = []
            for key in self.entries:
                for i in each_word:
                    if key[i] in dead:
                        gone.append(key)
                        break
            for key in gone:
                self._drop(key)

        def drop_stale(self):
            gone = []
            for key, entry in self.entries.items():
                if entry.is_stale():
                    gone.append(key)
            for key in gone:
                self._drop(key)

        def size(self):
            return len(self.entries)

    @always_inline
    def _place(key):
        at = 0
        for i in each_key:
            at = at * 5 + _spread(key[i])
        return at & (RECENT - 1)

    @always_inline
    def _same_key(a, b):
        for i in each_key:
            if a[i] != b[i]:
                return False
        return True

    @always_inline
    def _epochs(fired):
        epochs = ()
        for i in each_signal:
            epochs += (fired[i].epoch,)
        return epochs

    @always_inline
    def _all_constant(key):
        for i in each_key:
            if not isconstant(key[i]):
                return False
        return True

    return Table()
