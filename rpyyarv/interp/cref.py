"""Lexical scope chain (CREF)."""
from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import value
from rpyyarv.rlib import dont_look_inside

class Cref(object):
    """Lexical scope chained as CRuby's rb_cref_t; klass 0 is Object."""
    _immutable_fields_ = ['klass', 'outer', 'by_eval', 'const_base',
                          'singleton', 'refinements']

    def __init__(self, klass, outer, by_eval=False, singleton=False,
                 refinements=None):
        self.klass = klass
        self.outer = outer
        # The W_Refinements a send written here resolves under; a pushed
        # scope inherits its outer's (vm_cref_new0), a `using` replaces it.
        self.refinements = refinements
        # CREF_PUSHED_BY_EVAL: a def lands here, but const lookup steps over it.
        self.by_eval = by_eval
        # CREF_SINGLETON: klass is instance_eval's self, its singleton unmade.
        self.singleton = singleton
        self.native = 0
        # Resolved once: _const_base is on every constant read's hot path.
        if by_eval and outer is not None:
            self.const_base = outer.const_base
        else:
            self.const_base = klass
        # klass -> Cref: a re-run class body reuses the node const guards hold.
        self.inner = {}
        self.eval_inner = {}
        # W_Refinements -> the sibling a `using` here made, for a re-run.
        self.using_inner = {}


TOP_CREF = Cref(0, None)


def _push_cref(outer, klass, by_eval=False):
    table = outer.eval_inner if by_eval else outer.inner
    node = table.get(klass, None)
    if node is None:
        gcroots.register_class(klass)
        node = Cref(klass, outer, by_eval, False, outer.refinements)
        table[klass] = node
    return node


def _push_self_cref(outer, obj):
    """instance_eval's scope, uninterned: obj is held only by its frames."""
    return Cref(obj, outer, True, True, outer.refinements)


def _using_cref(node, refs):
    """node's scope seeing refs: what follows a `using` in it."""
    if node is None:
        node = TOP_CREF
    if node.refinements is refs:
        return node
    got = node.using_inner.get(refs, None)
    if got is None:
        got = Cref(node.klass, node.outer, node.by_eval, node.singleton, refs)
        node.using_inner[refs] = got
    return got


def _is_toplevel(node):
    """The file's own scope: none pushed, or the one a toplevel using made."""
    return node is None or (node.outer is None and node.klass == 0)


def _cref_class(node):
    """CREF_CLASS_FOR_DEFINITION: makes an instance_eval self's singleton."""
    if node.singleton:
        return boot.singleton_class(node.klass)
    return node.klass


@dont_look_inside
def _materialize(node):
    """The chain with every singleton made, as a method's lexical scope."""
    if node is None:
        return None
    outer = _materialize(node.outer)
    if node.singleton:
        made = _push_cref(outer, _cref_class(node), True)
    elif outer is node.outer:
        return node
    else:
        made = _push_cref(outer, node.klass, node.by_eval)
    if node.refinements is not None:
        made = _using_cref(made, node.refinements)
    return made


def _cref_of(frame):
    """Const-resolution scope chain; a method frame uses its entry's."""
    c = frame.cref
    if c is None:
        entry = frame.entry
        if entry is not None:
            c = entry.lexical
    if c is None:
        return TOP_CREF
    return c


def _cref_klass(cref):
    # const_base, not klass: an instance_eval scope names no constants.
    if cref.const_base == 0:
        return value.core_class(value.C_OBJECT)
    return cref.const_base
