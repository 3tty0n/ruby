from __future__ import absolute_import


def make_handle_table(pop_dead, released=None):
    class HandleTable(object):
        def __init__(self):
            self.table = []
            self.words = []
            self.free = []

        def take(self, obj, word=0):
            h = pop_dead()
            while h >= 0:
                self.release(h)
                h = pop_dead()
            if len(self.free) > 0:
                h = self.free.pop()
                self.table[h] = obj
                self.words[h] = word
                return h
            self.table.append(obj)
            self.words.append(word)
            return len(self.table) - 1

        def get(self, h):
            if h < 0 or h >= len(self.table):
                return None
            return self.table[h]

        def word(self, h):
            return self.words[h]

        def release(self, h):
            obj = self.table[h]
            if obj is not None:
                if released is not None:
                    released(h, obj)
                self.table[h] = None
                self.words[h] = 0
                self.free.append(h)
            return obj

        def size(self):
            return len(self.table)

        def live(self):
            return len(self.table) - len(self.free)

    return HandleTable()
