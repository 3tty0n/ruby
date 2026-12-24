from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv import visibility
from rpyyarv import rubycall
from rpyyarv.entry_portal import EntryTarget
from rpyyarv.error import UnsupportedOperation
from rpyyarv.host_answers import AnswerDomain, Signal, Signals
from rpyyarv.rlib import (always_inline, elidable, dont_look_inside, isconstant,
                          promote, we_are_jitted)


MAX_ANCESTORS = 64


names = Signals(4096)


def name_version(mid):
    return names.of(mid).epoch


klasses = Signals(4096)


class _SingletonCells(object):
    def __init__(self):
        self.tab = {}


singleton_cells = _SingletonCells()


@elidable
def _is_weak(klass):
    return value.is_class(klass, True) and boot.weak_class_p(klass)


@elidable
def _singleton_cell(klass):
    cell = singleton_cells.tab.get(klass, None)
    if cell is None:
        cell = Signal()
        singleton_cells.tab[klass] = cell
        gcroots.register_class(klass)
    return cell


def class_cell(klass):
    if _is_weak(klass):
        return _singleton_cell(klass)
    return klasses.of(klass)


def class_version(klass):
    if we_are_jitted() and not isconstant(klass):
        return _class_version_opaque(klass)
    return class_cell(klass).epoch


@dont_look_inside
def _class_version_opaque(klass):
    return class_cell(klass).epoch


def bump_singleton(klass):
    cell = singleton_cells.tab.get(klass, None)
    if cell is not None:
        cell.fire()


KIND_ISEQ = 0
KIND_ATTR_READER = 1
KIND_ATTR_WRITER = 2
KIND_BMETHOD = 3


class MethodEntry(EntryTarget):
    _immutable_fields_ = ['w_iseq', 'visibility?', 'owner', 'mid',
                          'cref', 'kind', 'ivar', 'lexical', 'w_block',
                          'block_only', 'shown_by']

    def __init__(self, w_iseq, visibility=visibility.PUBLIC, owner=0, mid=0,
                 cref=0, kind=KIND_ISEQ, ivar=0, lexical=None, w_block=None,
                 block_only=0, shown_by=0):
        self.w_iseq = w_iseq
        self.kind = kind
        self.ivar = ivar
        self.cref = cref
        self.lexical = lexical
        self.visibility = visibility
        self.owner = owner
        self.mid = mid
        self.w_block = w_block
        self.block_only = block_only
        self.shown_by = shown_by if shown_by != 0 else owner

    @always_inline
    def answer(self):
        return visibility.answer(self.shown_by, self.visibility)


BLOCK_ONLY = 1
BLOCK_EACH_ONLY = 2
EACH_MID = symbols.intern('each')


class _Definitions(object):
    SIZE = 1024

    def __init__(self):
        self.entries = {}
        self.keys = [0] * self.SIZE
        self.hot = [None] * self.SIZE

    def _slot(self, key):
        return ((key >> 4) ^ (key >> 14)) & (self.SIZE - 1)

    def lookup(self, key):
        i = self._slot(key)
        if self.keys[i] == key:
            return self.hot[i]
        entry = self.entries.get(key, None)
        self.keys[i] = key
        self.hot[i] = entry
        return entry

    def install(self, key, entry):
        self.entries[key] = entry
        i = self._slot(key)
        self.keys[i] = key
        self.hot[i] = entry

    def discard(self, dropped):
        for key, entry in self.entries.items():
            if entry in dropped:
                del self.entries[key]
                i = self._slot(key)
                if self.keys[i] == key:
                    self.hot[i] = None


class Registry(object):
    _immutable_fields_ = ['recorded', 'everything']

    def __init__(self):
        self.methods = {}
        self.defs = _Definitions()
        self.supers = {}
        self.modules = {}
        self.recorded = Signal()
        self.everything = Signal()


registry = Registry()
answers = AnswerDomain(gcroots.register_class)


@always_inline
def class_signals(klass):
    return registry.everything, class_cell(klass)


@always_inline
def method_signals(klass, mid):
    return registry.everything, names.of(mid), class_cell(klass)


def _table_for(klass):
    table = registry.methods.get(klass, None)
    if table is None:
        table = {}
        registry.methods[klass] = table
    return table


@dont_look_inside
def _put_row(klass, mid, entry):
    rubycall.rid(mid)
    if entry is not None:
        _table_for(klass)[mid] = entry
    else:
        table = registry.methods.get(klass, None)
        if table is not None and mid in table:
            del table[mid]
    invalidate_for(mid, heirless(klass))


def define(klass, mid, w_iseq, visibility, cref=0, lexical=None,
           orig_mid=0, orig_owner=0, block_only=0):
    entry = MethodEntry(w_iseq, visibility,
                        orig_owner if orig_owner != 0 else klass,
                        orig_mid if orig_mid != 0 else mid,
                        cref, KIND_ISEQ, 0, lexical, None, block_only)
    before = own_lookup(klass, mid)
    _put_row(klass, mid, entry)
    _install_trampoline(klass, mid, visibility, entry, before)


def set_visibility(klass, mid, entry, visibility):
    entry.visibility = visibility
    _put_row(klass, mid, entry)


def define_attr(klass, mid, ivar, kind, visibility):
    _put_row(klass, mid, MethodEntry(None, visibility, klass, mid, 0, kind,
                                     ivar))


def define_bmethod(klass, mid, w_block, visibility, orig_mid=0, orig_owner=0):
    _put_row(klass, mid, MethodEntry(None, visibility,
                                     orig_owner if orig_owner != 0 else klass,
                                     orig_mid if orig_mid != 0 else mid, 0,
                                     KIND_BMETHOD, 0, None, w_block))
    gcroots.register_bmethod(w_block)


@dont_look_inside
def define_singleton(obj, mid, w_iseq, cref=0, lexical=None):
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define(klass, mid, w_iseq, visibility.PUBLIC, cref, lexical)


@dont_look_inside
def define_singleton_bmethod(obj, mid, w_block):
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define_bmethod(klass, mid, w_block, visibility.PUBLIC)


def own_lookup(klass, mid):
    table = registry.methods.get(klass, None)
    if table is None:
        return None
    return table.get(mid, None)


def record_class(klass, superklass):
    registry.supers[klass] = superklass
    registry.recorded.fire()
    forget_memos()
    flush_trampoline_cache()
    gcroots.register_class(klass)


@elidable
def _is_known_class(klass, version, cversion):
    return klass in registry.supers


def is_known_class(klass):
    if we_are_jitted() and not isconstant(klass):
        return memo_known(klass)
    return _is_known_class(klass, registry.recorded.epoch, class_version(klass))


@elidable
def _is_known_module(mod, version):
    return mod in registry.modules


def is_known_module(mod):
    return _is_known_module(mod, registry.recorded.epoch)


def _shown_entry(klass, mid, answer):
    entry = own_lookup(boot.body_owner(klass, rubycall.rid(mid)), mid)
    if entry is None:
        return None
    return shown_as(entry, visibility.shown_in(answer),
                    visibility.owner_in(answer))


def _ask_entry(klass, mid):
    answer = answer_of(klass, mid)
    entry = own_lookup(visibility.owner_in(answer), mid)
    return _shown_entry(klass, mid, answer) if entry is None else entry


def _same_entry(a, b):
    if a is None or b is None:
        return a is b
    return a is b or (a.w_iseq is b.w_iseq and a.w_block is b.w_block
                      and a.answer() == b.answer())


entries = answers.table('method entry', _ask_entry, method_signals, [0],
                        _same_entry)


def lookup(klass, mid):
    if we_are_jitted() and not (isconstant(klass) and isconstant(mid)):
        if isconstant(mid):
            return entry_memo_lookup(klass, mid)
        entry = memo_lookup(klass, mid)
        if entry is LOOKUP_PENDING:
            entry = lookup_opaque(klass, mid)
        return entry
    return entries.find(klass, mid)


@dont_look_inside
def lookup_opaque(klass, mid):
    settle_memos()
    return lookup(klass, mid)


@elidable
def _own_lookup(klass, mid, version, nversion, cversion):
    table = registry.methods.get(klass, None)
    if table is None:
        return None
    return table.get(mid, None)


def lookup_owned(klass, mid):
    return _own_lookup(klass, mid, registry.recorded.epoch, name_version(mid),
                       class_version(klass))


def _ask_core_stands(klass, mid):
    return lookup(klass, mid) is None and \
        boot.basic_method_p(klass, rubycall.rid(mid))


core_stands = answers.table('core stands', _ask_core_stands, method_signals,
                            [0]).find


def skips_send(entry, klass, has_block):
    if entry.block_only == 0:
        return False
    if not has_block:
        return True
    if entry.block_only != BLOCK_EACH_ONLY:
        return False
    return lookup(promote(klass), EACH_MID) is None


def publicly(klass, mid, owner):
    return answer_of(klass, mid) == visibility.answer(owner, visibility.PUBLIC)


def owns_identity(klass, mid):
    return publicly(klass, mid, value.core_class(value.C_BASIC_OBJECT))


from rpyyarv.dispatch.caches import (LOOKUP_PENDING, invalidate_for, heirless,
                                     answer_of, shown_as, memo_lookup,
                                     entry_memo_lookup, memo_known,
                                     forget_memos, settle_memos)
from rpyyarv.dispatch.trampoline import (flush_trampoline_cache,
                                         _install_trampoline, _record_ancestry)
