from __future__ import absolute_import

from rpython.rlib.hostanswers import Signal

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import rubycall
from rpyyarv.rlib import dont_look_inside, elidable, promote
from rpyyarv.dispatch.core import (answers, method_signals, own_lookup,
                                   registry)


class W_Refinements(object):
    _immutable_fields_ = ['hash']

    def __init__(self, hash):
        self.hash = hash


class RefinedTarget(object):
    _immutable_fields_ = ['entry']

    def __init__(self, entry):
        self.entry = entry


def _ask_refined(klass, mid, hash):
    rid = rubycall.rid(mid)
    d = boot.refined_def(klass, rid, hash)
    if d == 0:
        return None
    owner = boot.refined_owner(klass, rid, hash)
    entry = registry.defs.get(d, None)
    if entry is None or entry.owner != owner:
        entry = own_lookup(owner, mid)
    gcroots.register_class(owner)
    return RefinedTarget(entry)


class _RefinedNames(object):
    _immutable_fields_ = ['active?', 'added']

    def __init__(self):
        self.active = False
        self.added = Signal()
        self.tab = {}


refined_names = _RefinedNames()
refinements_signal = Signal()


def _refined_signals(klass, mid, hash):
    return method_signals(klass, mid) + (refinements_signal,)


def _same_refined(a, b):
    if a is None or b is None:
        return a is b
    return a.entry is b.entry


refined_methods = answers.table('refined method', _ask_refined,
                                _refined_signals, [0], _same_refined)


def bump_refinements():
    refinements_signal.fire()


def note_refined_name(mid):
    if mid not in refined_names.tab:
        refined_names.tab[mid] = None
        refined_names.added.fire()
        refined_names.active = True


@elidable
def _is_refined(mid, epoch):
    return mid in refined_names.tab


def refined_name(mid):
    return refined_names.active and _is_refined(mid, refined_names.added.epoch)


@dont_look_inside
def note_refinement_names(refs):
    names = boot.refinement_names(refs.hash)
    n = boot.ary_len(names)
    i = 0
    while i < n:
        sym = boot.ary_entry(names, i)
        note_refined_name(rubycall.mid_of_name(sym))
        i += 1


def new_scope(hash):
    gcroots.pin_forever(hash)
    return W_Refinements(hash)


_by_hash = {}


@dont_look_inside
def refine_scope(hash):
    refs = _by_hash.get(hash, None)
    if refs is None:
        refs = new_scope(hash)
        _by_hash[hash] = refs
    return refs


def refined_lookup(klass, mid, refs):
    return refined_methods.find(promote(klass), mid, promote(refs).hash)
