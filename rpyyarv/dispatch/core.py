"""Version counters and the method table: define, undefine, lookup."""
from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import gcroots
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import UnsupportedOperation
from rpyyarv.rlib import (elidable, dont_look_inside, isconstant, promote,
                          we_are_jitted)


# Cycle guard: a superclass chain longer than this is a corrupt map.
MAX_ANCESTORS = 64


class Version(object):
    pass


# One quasi-immutable per bucket of method names. A def of one name then
# invalidates only the traces that looked a name in its bucket up, instead
# of every trace in the process.
# ponytail: buckets, not one cell per name, because an immutable-length
# list is what folds the read away; widen if collisions ever show up.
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
    """The version a lookup of mid depends on; folds, mid being green."""
    return names.cells[mid & (NAME_BUCKETS - 1)].version


def bump_name(mid):
    names.cells[mid & (NAME_BUCKETS - 1)].version = Version()


# The same, bucketed by receiver class: an include under one class then
# invalidates only the traces that dispatched on a class in its bucket.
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
    # Object slots are 40 bytes apart, so one shift alone barely spreads.
    return ((klass >> 3) ^ (klass >> 13)) & (CLASS_BUCKETS - 1)


class _SingletonCells(object):
    def __init__(self):
        self.tab = {}       # singleton class VALUE -> its own _ClassCell


singleton_cells = _SingletonCells()


@elidable
def _is_weak(klass):
    # The flag first: most classes are not singletons, and it needs no call.
    return value.is_class(klass, True) and boot.weak_class_p(klass)


# Its own cell, not a bucket: its death then kills only its own traces.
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
    """The version a lookup on klass depends on; folds, klass being green.
    A trace with a red klass (a send site past BY_CLASS) reads it through a
    residual call. A quasi-immutable read through a variable cell records
    no dependency, and the optimizer may reuse it after the cell changes
    (an include or extend bumps the class cell alone)."""
    if we_are_jitted() and not isconstant(klass):
        return _class_version_opaque(klass)
    return class_cell(klass).version


@dont_look_inside
def _class_version_opaque(klass):
    return class_cell(klass).version


def bump_class(klass):
    class_cell(klass).version = Version()


def bump_singleton(klass):
    """A weak class no trace has asked about has no cell to bump."""
    cell = singleton_cells.tab.get(klass, None)
    if cell is not None:
        cell.version = Version()


KIND_ISEQ = 0
KIND_ATTR_READER = 1
KIND_ATTR_WRITER = 2
KIND_BMETHOD = 3
# undef_method's poison: blocks the ancestor lookup a delete lets through.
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
        # For an accessor kind, the rpyyarv symbol id of the `@name` it reads.
        self.ivar = ivar
        # Constants resolve here, not owner: def self.x is on the singleton.
        self.cref = cref
        # The interp.Cref chain the def was written in, for lexical constants.
        self.lexical = lexical
        # Toplevel defs land on Object as private: only an fcall may reach one.
        self.private = private
        # protected: an explicit receiver is fine while the caller is kin.
        self.prot = prot
        # invokesuper resumes the lookup above (owner, mid).
        self.owner = owner
        self.mid = mid
        # KIND_BMETHOD only: the define_method block run as the method body.
        self.w_block = w_block
        # A prelude method for the block arm alone: a send without a block
        # skips this entry, so CRuby's own method answers it. BLOCK_EACH_ONLY
        # also leaves a receiver whose #each is CRuby's to CRuby's method,
        # which beats this one's trip through a host block per element.
        self.block_only = block_only


BLOCK_ONLY = 1
BLOCK_EACH_ONLY = 2
EACH_MID = symbols.intern('each')

# Never reaches a caller of lookup: the owner table has no answer yet.
OWNER_PENDING = MethodEntry(None, False)


class _Definitions(object):
    """Host definition identity survives aliasing and method copies.

    Keep the hot callback path out of the dictionary. Only this table
    writes the mapping, including when a swept address becomes reusable.
    """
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
    # Quasi-immutable: reads fold into the trace and definemethod invalidates.
    _immutable_fields_ = ['version?', 'module_owned?']

    def __init__(self):
        self.methods = {}       # klass VALUE -> {mid: MethodEntry}
        self.defs = _Definitions()          # CRuby method-def address -> MethodEntry
        self.supers = {}        # klass VALUE -> superclass VALUE
        # Modules RPyYARV defined; never in supers, which holds only classes.
        self.modules = {}
        self.version = Version()
        # Set when a module is defined; else _lookup skips the owner detour.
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
    # An alias keeps its source's mid and owner, so super resumes as CRuby's.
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
    """`private :name` on a method klass owns: only the flags change, so no
    CRuby entry is reinstalled and method_added stays fired exactly once.
    CRuby's own visibility change dropped the entry, so put it back."""
    entry.private = private
    entry.prot = prot
    _table_for(klass)[mid] = entry
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))


def define_attr(klass, mid, ivar, kind, private=False, prot=False):
    """No trampoline: CRuby's own attr entry still answers a call from C."""
    _table_for(klass)[mid] = MethodEntry(None, private, klass, mid, 0, kind,
                                         ivar, None, None, prot)
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))


def define_bmethod(klass, mid, w_block, private, prot=False):
    """No trampoline: CRuby's send already installed a bmethod for mid."""
    _table_for(klass)[mid] = MethodEntry(None, private, klass, mid, 0,
                                         KIND_BMETHOD, 0, None, w_block, prot)
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))
    gcroots.register_bmethod(w_block)


@dont_look_inside
def define_singleton(obj, mid, w_iseq, cref=0, lexical=None):
    """definesmethod targets the singleton, public (vm_insnhelper.c:6034)."""
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define(klass, mid, w_iseq, False, cref, lexical)


@dont_look_inside
def define_singleton_bmethod(obj, mid, w_block):
    """As define_singleton for KIND_BMETHOD; module_function needs both."""
    klass = boot.singleton_class(obj)
    if klass == 0 or value.is_immediate(klass):
        raise UnsupportedOperation(
            "'%s' cannot be given a singleton method" % value.repr_of(obj))
    if klass not in registry.supers:
        _record_ancestry(klass)
    define_bmethod(klass, mid, w_block, False)


def undefine(klass, mid):
    """Drops the registry entry, so a later lookup falls through to CRuby's."""
    table = registry.methods.get(klass, None)
    if table is None or mid not in table:
        return False
    del table[mid]
    flush_trampoline_cache()
    invalidate_for(mid, heirless(klass))
    return True


def undef_method(klass, mid):
    """Module#undef_method leaves a poison entry, so ancestors are blocked."""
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
    flush_trampoline_cache()
    gcroots.register_class(klass)


@elidable
def _is_known_class(klass, version, cversion):
    return klass in registry.supers


def is_known_class(klass):
    """Elidable on the method version, so a promoted klass folds it away."""
    return _is_known_class(klass, registry.version, class_version(klass))


@elidable
def _is_known_module(mod, version):
    return mod in registry.modules


def is_known_module(mod):
    """A module RPyYARV made; is_known_class cannot: modules have no super."""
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
                # Poison blocks the ancestors too, as CRuby's undef does.
                return None if entry.kind == KIND_UNDEF else entry
        k = supers.get(k, 0)
        n += 1
    # Toplevel defs live on Object; reachable from any receiver, as in Ruby.
    table = methods.get(value.core_class(value.C_OBJECT), None)
    if table is not None:
        entry = table.get(mid, None)
        return None if entry is not None and entry.kind == KIND_UNDEF else entry
    return None


def _module_lookup(klass, mid):
    """supers skips iclasses, so an RPyYARV module is invisible to _walk."""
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
    """Walk and owner check in one elidable: one call_pure, not two."""
    entry = _walk(klass, mid)
    if entry is None:
        if not registry.module_owned:
            return None
        return _module_lookup(klass, mid)
    owner = owners.tab.get((klass, mid), OWNER_UNKNOWN)
    if owner == OWNER_UNKNOWN:
        return OWNER_PENDING
    if owner != entry.owner and owner != value.Q_NIL:
        # A module included behind supers' back shadows the walk's find.
        table = registry.methods.get(owner, None)
        if table is None:
            return None
        return table.get(mid, None)
    return entry


def lookup(klass, mid):
    """supers skips iclasses, so CRuby is asked who owns mid."""
    # Off-trace only: resolved() answers PENDING until the fill runs, so its
    # answer changes for one version and a trace must not memoize it.
    jitted = we_are_jitted()
    if jitted and not (isconstant(klass) and isconstant(mid)):
        return lookup_opaque(klass, mid)
    if not jitted:
        got = resolved(klass, mid, registry.version, name_version(mid))
        if got is not LOOKUP_PENDING:
            return None if got is LOOKUP_MISS else got
    entry = _lookup(klass, mid, registry.version, name_version(mid),
                    class_version(klass))
    if entry is OWNER_PENDING:
        # Keys are constant on a trace, so the re-ask runs at trace time.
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
    """A red key cannot fold the elidable walk; the cache answers instead."""
    return lookup(klass, mid)


@elidable
def _own_lookup(klass, mid, version, nversion, cversion):
    table = registry.methods.get(klass, None)
    if table is None:
        return None
    return table.get(mid, None)


def lookup_owned(klass, mid):
    """own_lookup, but elidable on the method version."""
    return _own_lookup(klass, mid, registry.version, name_version(mid),
                       class_version(klass))


@elidable
def _lookup_core(klass, mid, version, nversion, cversion):
    """No Object fallback, so a toplevel `def +` is no Integer#+ redefine."""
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
    """Every core operator asks this first, so off-trace it answers from a
    cache: the walk it replaces is a dozen table reads per arithmetic op."""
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
    """A block-only entry that leaves this send to CRuby's own method."""
    if entry.block_only == 0:
        return False
    if not has_block:
        return True
    if entry.block_only != BLOCK_EACH_ONLY:
        return False
    # A send path two receiver classes share leaves klass unpromoted; the
    # guard lets the #each lookup fold instead of staying a residual call.
    each = lookup(promote(klass), EACH_MID)
    # CRuby's own #each, or the prelude's Hash#each: that one walks a
    # snapshot, where CRuby's Enumerable methods see the live table under
    # its iteration lock ("can't add a new key", updates of later values).
    return each is None or each.owner == value.core_class(value.C_HASH)


def owns_identity(klass, mid):
    """True when klass resolves mid to BasicObject's, a pointer compare."""
    return owner_of(klass, mid) == value.core_class(value.C_BASIC_OBJECT)


# Imported at the bottom: caches imports core, so this edge can only be
# bound once core's own definitions exist.
from rpyyarv.dispatch.caches import (LOOKUP_MISS, LOOKUP_PENDING, keep_resolved,
                                     resolved, core_resolved, keep_core,
                                     invalidate_for, heirless, invalidate_owners, owner_of, owners,
                                     _fill_owner, _fill_untraced, OWNER_UNKNOWN)
from rpyyarv.dispatch.trampoline import (flush_trampoline_cache,
                                         _install_trampoline, _record_ancestry)
