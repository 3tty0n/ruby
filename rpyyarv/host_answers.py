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


class Signals(object):
    _immutable_fields_ = ['cells[*]']

    def __init__(self, size):
        assert size & (size - 1) == 0
        self.cells = [Signal() for _ in range(size)]

    def of(self, word):
        return self.cells[(word ^ (word >> 3) ^ (word >> 13))
                          & (len(self.cells) - 1)]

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


def make_table(domain, name, ask, signals, words, same, release, arm,
               reenters):
    hold = domain.hold
    nkeys = ask.__code__.co_argcount
    nsignals = len(signals(*([1] * nkeys)))
    each_key = unrolling_iterable(range(nkeys))
    each_word = unrolling_iterable(words)
    each_signal = unrolling_iterable(range(nsignals))

    class Entry(object):
        _immutable_fields_ = ['answer', 'epochs']

        def __init__(self, answer, epochs):
            self.answer = answer
            self.epochs = epochs

    class Table(AnswerTable):
        def __init__(self):
            self.entries = {}

        @always_inline
        def find(self, *key):
            if we_are_jitted() and not _all_constant(key):
                entry = self.peek(*key)
            else:
                epochs = _epochs(key)
                entry = self._read(*(key + epochs))
                if entry is None and not reenters and we_are_jitted():
                    self._fill_untraced(*key)
                    entry = self._read(*(key + epochs))
            if entry is None:
                entry = self._fill(*key)
            elif domain.checking:
                self._check(entry, *key)
            return entry.answer

        @elidable
        def _read(self, *args):
            entry = self.entries.get(args[:nkeys], None)
            if entry is not None:
                for i in each_signal:
                    if entry.epochs[i] is not args[nkeys + i]:
                        return None
            return entry

        @dont_look_inside
        def peek(self, *key):
            return self._read(*(key + _epochs(key)))

        @dont_look_inside
        def _fill(self, *key):
            entry = self._read(*(key + _epochs(key)))
            if entry is None:
                for i in each_word:
                    hold(key[i])
                epochs = _epochs(key)
                lasting = arm is None or arm(*key)
                entry = Entry(ask(*key), epochs)
                if lasting:
                    self._drop(key)
                    self.entries[key] = entry
            return entry

        @not_in_trace
        def _fill_untraced(self, *key):
            self._fill(*key)

        def _drop(self, key):
            if key in self.entries:
                if release is not None:
                    release(self.entries[key].answer)
                del self.entries[key]

        @dont_look_inside
        def _check(self, entry, *key):
            epochs = _epochs(key)
            answer = ask(*key)
            for i in each_signal:
                if entry.epochs[i] is not epochs[i]:
                    return
            if same is not None:
                ok = same(entry.answer, answer)
            else:
                ok = entry.answer == answer
            if not ok:
                where = name
                for i in each_key:
                    where += ' %d' % key[i]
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
                epochs = _epochs(key)
                for i in each_signal:
                    if entry.epochs[i] is not epochs[i]:
                        gone.append(key)
                        break
            for key in gone:
                self._drop(key)

        def size(self):
            return len(self.entries)

    @always_inline
    def _epochs(key):
        fired = signals(*key)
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
