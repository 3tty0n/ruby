from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import UnsupportedOperation
from rpyyarv.rlib import (elidable, dont_look_inside, isconstant, promote,
                          we_are_jitted)


MAX_ANCESTORS = 64


class Version(object):
    pass


NAME_BUCKETS = 4096


class _NameCell(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


class _NameVersions(object):
    _immutable_fields_ = ['cells[*]']

    def __init__(self):
        self.cells = [_NameCell() for _ in range(NAME_BUCKETS)]


names = _NameVersions()


def name_version(mid):
    return names.cells[mid & (NAME_BUCKETS - 1)].version


def bump_name(mid):
    names.cells[mid & (NAME_BUCKETS - 1)].version = Version()


CLASS_BUCKETS = 4096


class _ClassCell(object):
    _immutable_fields_ = ['version?']

    def __init__(self):
        self.version = Version()


class _ClassVersions(object):
    _immutable_fields_ = ['cells[*]']

    def __init__(self):
        self.cells = [_ClassCell() for _ in range(CLASS_BUCKETS)]


klasses = _ClassVersions()


def _class_bucket(klass):
    return ((klass >> 3) ^ (klass >> 13)) & (CLASS_BUCKETS - 1)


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
        cell = _ClassCell()
        singleton_cells.tab[klass] = cell
        gcroots.register_class(klass)
    return cell


def class_cell(klass):
    if _is_weak(klass):
        return _singleton_cell(klass)
    return klasses.cells[_class_bucket(klass)]


def class_version(klass):
    if we_are_jitted() and not isconstant(klass):
        return _class_version_opaque(klass)
    return class_cell(klass).version


@dont_look_inside
def _class_version_opaque(klass):
    return class_cell(klass).version


def bump_class(klass):
    class_cell(klass).version = Version()


def bump_singleton(klass):
    cell = singleton_cells.tab.get(klass, None)
    if cell is not None:
        cell.version = Version()


KIND_ISEQ = 0
KIND_ATTR_READER = 1
KIND_ATTR_WRITER = 2
KIND_BMETHOD = 3
KIND_UNDEF = 4


class MethodEntry(object):
    _immutable_fields_ = ['w_iseq', 'private?', 'prot?', 'owner', 'mid',
                          'cref', 'kind', 'ivar', 'lexical', 'w_block',
                          'block_only']

    def __init__(self, w_iseq, private, owner=0, mid=0, cref=0,
                 kind=KIND_ISEQ, ivar=0, lexical=None, w_block=None,
                 prot=False, block_only=0):
        self.w_iseq = w_iseq
        self.kind = kind
        self.ivar = ivar
        self.cref = cref
        self.lexical = lexical
        self.private = private
        self.prot = prot
        self.owner = owner
        self.mid = mid
        self.w_block = w_block
        self.block_only = block_only


BLOCK_ONLY = 1
BLOCK_EACH_ONLY = 2
EACH_MID = symbols.intern('each')

OWNER_PENDING = MethodEntry(None, False)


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
    _immutable_fields_ = ['version?', 'module_owned?']

    def __init__(self):
        self.methods = {}
        self.defs = _Definitions()
        self.supers = {}
        self.modules = {}
        self.version = Version()
        self.module_owned = False


registry = Registry()


def _table_for(klass):
    table = registry.methods.get(klass, None)
    if table is None:
        table = {}
        registry.methods[klass] = table
    return table


def define(klass, mid, w_iseq, private, cref=0, lexical=None,
           orig_mid=0, orig_owner=0, prot=False, block_only=0):
    entry = MethodEntry(w_iseq, private,
                        orig_owner if orig_owner != 0 else klass,
                        orig_mid if orig_mid != 0 else mid,
                        cref, KIND_ISEQ, 0, lexical, None, prot, block_only)
    _table_for(klass)[mid] = entry
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))
    _install_trampoline(klass, mid, 2 if prot else (1 if private else 0),
                        entry)


def set_visibility(klass, mid, entry, private, prot):
    entry.private = private
    entry.prot = prot
    _table_for(klass)[mid] = entry
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))


def define_attr(klass, mid, ivar, kind, private=False, prot=False):
    _table_for(klass)[mid] = MethodEntry(None, private, klass, mid, 0, kind,
                                         ivar, None, None, prot)
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))


def define_bmethod(klass, mid, w_block, private, prot=False):
    _table_for(klass)[mid] = MethodEntry(None, private, klass, mid, 0,
                                         KIND_BMETHOD, 0, None, w_block, prot)
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))
    gcroots.register_bmethod(w_block)


@dont_look_inside
def define_singleton(obj, mid, w_iseq, cref=0, lexical=None):
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define(klass, mid, w_iseq, False, cref, lexical)


@dont_look_inside
def define_singleton_bmethod(obj, mid, w_block):
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define_bmethod(klass, mid, w_block, False)


def undefine(klass, mid):
    table = registry.methods.get(klass, None)
    if table is None or mid not in table:
        return False
    del table[mid]
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))
    return True


def undef_method(klass, mid):
    _table_for(klass)[mid] = MethodEntry(None, False, klass, mid, 0, KIND_UNDEF)
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))


def own_lookup(klass, mid):
    table = registry.methods.get(klass, None)
    if table is None:
        return None
    return table.get(mid, None)


def record_class(klass, superklass):
    registry.supers[klass] = superklass
    registry.version = Version()
    forget_memos()
    flush_trampoline_cache()
    gcroots.register_class(klass)


@elidable
def _is_known_class(klass, version, cversion):
    return klass in registry.supers


def is_known_class(klass):
    if we_are_jitted() and not isconstant(klass):
        return memo_known(klass)
    return _is_known_class(klass, registry.version, class_version(klass))


@elidable
def _is_known_module(mod, version):
    return mod in registry.modules


def is_known_module(mod):
    return _is_known_module(mod, registry.version)


def _walk(klass, mid):
    methods = registry.methods
    supers = registry.supers
    k = klass
    n = 0
    while k != 0 and n < MAX_ANCESTORS:
        table = methods.get(k, None)
        if table is not None:
            entry = table.get(mid, None)
            if entry is not None:
                return None if entry.kind == KIND_UNDEF else entry
        k = supers.get(k, 0)
        n += 1
    table = methods.get(value.core_class(value.C_OBJECT), None)
    if table is not None:
        entry = table.get(mid, None)
        return None if entry is not None and entry.kind == KIND_UNDEF else entry
    return None


def _module_lookup(klass, mid):
    owner = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if owner == OWNER_UNKNOWN:
        return OWNER_PENDING
    if owner == value.Q_NIL:
        return None
    table = registry.methods.get(owner, None)
    if table is None:
        return None
    return table.get(mid, None)


@elidable
def _lookup(klass, mid, version, nversion, cversion):
    entry = _walk(klass, mid)
    if entry is None:
        if not registry.module_owned:
            return None
        return _module_lookup(klass, mid)
    owner = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if owner == OWNER_UNKNOWN:
        return OWNER_PENDING
    if owner != entry.owner and owner != value.Q_NIL:
        table = registry.methods.get(owner, None)
        if table is None:
            return None
        return table.get(mid, None)
    return entry


def lookup(klass, mid):
    jitted = we_are_jitted()
    if jitted and not (isconstant(klass) and isconstant(mid)):
        if isconstant(mid):
            return entry_memo_lookup(klass, mid)
        entry = memo_lookup(klass, mid)
        if entry is LOOKUP_PENDING:
            entry = lookup_opaque(klass, mid)
        return entry
    if not jitted:
        got = resolved(klass, mid, registry.version, name_version(mid))
        if got is not LOOKUP_PENDING:
            return None if got is LOOKUP_MISS else got
    entry = _lookup(klass, mid, registry.version, name_version(mid),
                    class_version(klass))
    if entry is OWNER_PENDING:
        _fill_untraced(klass, mid)
        entry = _lookup(klass, mid, registry.version, name_version(mid),
                        class_version(klass))
    if entry is OWNER_PENDING:
        _fill_owner(klass, mid)
        entry = _lookup(klass, mid, registry.version, name_version(mid),
                        class_version(klass))
        if entry is OWNER_PENDING:
            return None
    if not jitted:
        keep_resolved(klass, mid, entry)
    return entry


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
    return _own_lookup(klass, mid, registry.version, name_version(mid),
                       class_version(klass))


@elidable
def _lookup_core(klass, mid, version, nversion, cversion):
    methods = registry.methods
    supers = registry.supers
    k = klass
    n = 0
    while k != 0 and n < MAX_ANCESTORS:
        table = methods.get(k, None)
        if table is not None:
            entry = table.get(mid, None)
            if entry is not None:
                return None if entry.kind == KIND_UNDEF else entry
        k = supers.get(k, 0)
        n += 1
    return None


def lookup_core(klass, mid):
    if we_are_jitted():
        return _lookup_core(klass, mid, registry.version, name_version(mid),
                            class_version(klass))
    got = core_resolved(klass, mid)
    if got is not LOOKUP_PENDING:
        return got
    entry = _lookup_core(klass, mid, registry.version, name_version(mid),
                         class_version(klass))
    keep_core(klass, mid, entry)
    return entry


def skips_send(entry, klass, has_block):
    if entry.block_only == 0:
        return False
    if not has_block:
        return True
    if entry.block_only != BLOCK_EACH_ONLY:
        return False
    return lookup(promote(klass), EACH_MID) is None


def owns_identity(klass, mid):
    return owner_of(klass, mid) == value.core_class(value.C_BASIC_OBJECT)


from rpyyarv.dispatch.caches import (LOOKUP_MISS, LOOKUP_PENDING, keep_resolved,
                                     resolved, core_resolved, keep_core,
                                     invalidate_for, heirless, invalidate_owners, owner_of, owners,
                                     _fill_owner, _fill_untraced, OWNER_UNKNOWN,
                                     memo_lookup, entry_memo_lookup, memo_known, forget_memos,
                                     settle_memos)
from rpyyarv.dispatch.trampoline import (flush_trampoline_cache,
                                         _install_trampoline, _record_ancestry)
