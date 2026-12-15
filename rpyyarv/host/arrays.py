"""RArray allocation and mutation. Callers supply a rooted Array VALUE."""
from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import value
from rpyyarv.host import objects
from rpyyarv.rlib import dont_look_inside, unroll_safe


def check_array_layout():
    """Array fast paths read RArray by hand; refuse a CRuby they misread."""
    got = boot.array_layout()
    want = [value.ARY_EMBED_FLAG, value.ARY_EMBED_LEN_SHIFT,
            value.ARY_EMBED_LEN_MASK, value.ARY_HEAP_LEN_WORD,
            value.ARY_HEAP_PTR_WORD, value.ARY_EMBED_WORD,
            value.ARY_SHARED_FLAG, value.ARY_SHARED_ROOT_FLAG,
            value.ARY_HEAP_CAPA_WORD, value.T_ARRAY]
    return got == want


@dont_look_inside
def resurrect(ary):
    return boot.ary_resurrect(ary)


@dont_look_inside
def _store_slow(ary, idx, val):
    # A call, not a raw store: rb_ary_store runs the write barrier.
    boot.ary_store(ary, idx, val)


def new(values):
    n = len(values)
    if n <= 3:
        return boot.ary_new_short(n, values[0] if n > 0 else 0,
                                  values[1] if n > 1 else 0,
                                  values[2] if n > 2 else 0)
    return _ary_new_many(values)


@dont_look_inside
def _ary_new_many(values):
    return boot.ary_new(values)


@dont_look_inside
def store_fresh(ary, idx, val):
    # rb_ary_store still, for the write barrier; only rb_protect is dropped.
    boot.ary_store_fresh(ary, idx, val)


@dont_look_inside
def new_capa(capa):
    return boot.ary_new_capa_fast(capa)


@dont_look_inside
def new_filled(n, val):
    return boot.ary_new_filled_fast(n, val)


def store(ary, index, v):
    """Use CRuby for growth, shared storage, frozen arrays and exotic GCs."""
    if objects.can_store(v):
        n = value.ary_len(ary)
        i = index + n if index < 0 else index
        if 0 <= i < n and value.ary_writable(ary):
            value.ary_set(ary, i, v)
            objects.written(ary, v)
            return
    _store_slow(ary, index, v)


def append(ary, v):
    if objects.can_store(v) and value.ary_try_append(ary, v):
        objects.written(ary, v)
        return
    _store_slow(ary, value.ary_len(ary), v)


def reverse_range(recv, lo, hi):
    """Permutes what the array already holds, so no write barrier is due."""
    hi -= 1
    while lo < hi:
        a = value.ary_at(recv, lo)
        value.ary_set(recv, lo, value.ary_at(recv, hi))
        value.ary_set(recv, hi, a)
        lo += 1
        hi -= 1


def copy_into(recv, i, src, n):
    """Disjoint, writable, in-bounds ranges. Bail before the first write."""
    if not objects.can_store_any():
        j = 0
        while j < n:
            if not objects.can_store(value.ary_at(src, j)):
                return False
            j += 1
    j = 0
    while j < n:
        v = value.ary_at(src, j)
        value.ary_set(recv, i + j, v)
        objects.written(recv, v)
        j += 1
    return True


class ArrayProxy(object):
    """A single-use literal, virtual in a trace. Never store it in a VALUE.

    Either the source frame still roots the items or the ISeq owns the
    template. No reference to this proxy survives the consuming operation.
    """
    _immutable_fields_ = ['items', 'template']

    def __init__(self, items, template):
        self.items = items
        self.template = template

    def length(self):
        if self.items is None:
            return value.ary_len(self.template)
        return len(self.items)

    @unroll_safe
    def entry(self, index):
        n = self.length()
        if index < 0:
            index += n
        if index < 0 or index >= n:
            return value.Q_NIL
        if self.items is None:
            return value.ary_at(self.template, index)
        # A dynamic list index forces a virtual list. Keep each read static.
        i = 0
        while i < n:
            if i == index:
                return self.items[i]
            i += 1
        return value.Q_NIL

    def materialize(self):
        if self.items is None:
            return resurrect(self.template)
        return new(self.items)
