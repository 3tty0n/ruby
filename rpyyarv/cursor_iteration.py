from __future__ import absolute_import

from rpyyarv.rlib import always_inline

DONE = -1
VERIFY = -2
SLOW = -3


def make_cursor_iterator(lock, lock_slow, step, verify, advance, fail,
                         unlock, unlock_slow, remove, remove_slow):
    @always_inline
    def begin(container):
        token = lock(container)
        if token == SLOW:
            token = lock_slow(container)
        return token

    @always_inline
    def next_entry(container, token, cursor):
        r = step(container, token, cursor)
        if r == VERIFY:
            verify(container, cursor)
            r = advance(container, token, cursor)
        if r < DONE:
            fail(container, r)
            return DONE
        return r

    @always_inline
    def delete(container, token, cursor):
        r = remove(container, token, cursor)
        if r == SLOW:
            remove_slow(container, cursor)
        elif r < DONE:
            fail(container, r)

    @always_inline
    def end(container, token):
        if unlock(container, token) == SLOW:
            unlock_slow(container)

    return begin, next_entry, delete, end
