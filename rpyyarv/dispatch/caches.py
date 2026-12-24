from __future__ import absolute_import

from rpython.rlib import rgc
from rpython.rlib.hostanswers import Signal, Signals

from rpyyarv import boot
from rpyyarv.boot import native
from rpyyarv import debug
from rpyyarv import host_effects
from rpyyarv import gcroots
from rpyyarv.host_callee import Callee, make_host_entry
from rpyyarv.memo import make_memo, make_partitioned_memo, with_memo
from rpyyarv.residency import make_residency
from rpyyarv.specialization import make_ladder
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv import rubycall
from rpyyarv import threading
from rpyyarv import visibility
from rpyyarv.rlib import (always_inline, dont_look_inside, elidable,
                          isconstant, promote, specialize,
                          we_are_jitted)
from rpyyarv.dispatch.refine import note_refined_name, bump_refinements
from rpyyarv.dispatch.core import (lookup, entries, own_lookup, registry, MethodEntry,
                                   names, name_version,
                                   bump_singleton, class_cell, answers,
                                   class_signals, method_signals,
                                   singleton_cells, _put_row)


class _InvalidationScope(object):
    _immutable_fields_ = ['method_global?', 'class_global?']

    def __init__(self):
        self.method_global = False
        self.class_global = False


invalidation_scope = _InvalidationScope()


class _Invalidations(object):
    def __init__(self):
        self.count = 0
        self.skipped = 0
        self.hook = None


invalidations = _Invalidations()


def set_invalidation_hook(hook):
    invalidations.hook = hook


class Install(object):
    _immutable_fields_ = ['klass', 'rid', 'replaced']

    def __init__(self, klass, rid, replaced):
        self.klass = klass
        self.rid = rid
        self.replaced = replaced

    def announces(self, rid):
        return rid == self.rid and \
            boot.method_def(self.klass, rid) == self.replaced


class _OwnInstall(object):
    def __init__(self):
        self.now = None


own_install = _OwnInstall()


def method_state_changed(klass, rid):
    host_effects.witness.note(host_effects.INVALIDATIONS)
    own_rid = boot.as_signed(rid)
    own_klass = boot.as_signed(klass)
    if own_klass != 0 and own_rid != 0 and boot.is_refinement(own_klass):
        _refinement_changed(own_rid)
    install = own_install.now
    if install is not None and install.announces(own_rid):
        invalidations.skipped += 1
        return
    debug.count_invalidation(own_klass, own_rid)
    mid = rubycall.mid_of_rid(own_rid) if own_rid != 0 else rubycall.NO_MID
    if mid != rubycall.NO_MID:
        _put_row(own_klass, mid, None)
    elif own_klass != 0:
        invalidate_class(own_klass)
    else:
        invalidate_owners()


def _refinement_changed(rid):
    mid = rubycall.intern_rid(rid)
    if mid != rubycall.NO_MID:
        note_refined_name(mid)
    bump_refinements()


OWNER_UNKNOWN = -1
LOOKUP_PENDING = MethodEntry(None)


_HAVE_ENTRY = 1
_HAVE_OWNER = 2
_HAVE_ANSWER = 1
memo_names = {}
target_memo = make_memo(6, 14)()
known_memo = make_memo(8, 10, False)()
name_memo = make_memo(8, 10, False)()
entry_memos = make_partitioned_memo(3, 7, True)()
answer_memos = make_partitioned_memo(3, 7, False)()
site_memos = make_partitioned_memo(3, 7, True)()
attr_memos = make_partitioned_memo(3, 7, False)()


def memo_stats():
    return [('target', target_memo.stats()),
            ('known', known_memo.stats()), ('name', name_memo.stats()),
            ('entry', entry_memos.stats()), ('owner', answer_memos.stats()),
            ('site', site_memos.stats()), ('attr', attr_memos.stats())]


def keep_memo_census():
    target_memo.keep_census()
    known_memo.keep_census()
    name_memo.keep_census()


def memo_shapes():
    return [('target', target_memo.shape()),
            ('known', known_memo.shape()), ('name', name_memo.shape()),
            ('entry', entry_memos.shape()), ('owner', answer_memos.shape()),
            ('site', site_memos.shape()), ('attr', attr_memos.shape())]


def settle_memos():
    target_memo.settle()
    known_memo.settle()
    name_memo.settle()


def memo_census():
    return [('target', target_memo.census_counts()),
            ('known', known_memo.census_counts()),
            ('name', name_memo.census_counts())]


def forget_memos():
    target_memo.forget_all()
    known_memo.forget_all()
    name_memo.forget_all()
    entry_memos.forget_all()
    answer_memos.forget_all()
    site_memos.forget_all()
    attr_memos.forget_all()


find_entry = with_memo(entry_memos, entries.find, True)


@dont_look_inside
def memo_lookup(klass, mid):
    if target_memo.due:
        return LOOKUP_PENDING
    e = target_memo.find(klass, mid, _HAVE_ENTRY)
    if e >= 0:
        return target_memo.ref_at(e)
    kept = entries.peek(klass, mid)
    if kept is None:
        return LOOKUP_PENDING
    memo_names[mid] = None
    target_memo.keep_ref(klass, mid, _HAVE_ENTRY, kept.answer)
    return kept.answer


class _Receiver(object):
    def __init__(self, klass, entry):
        self.update(klass, entry)

    def update(self, klass, entry):
        self.klass = klass
        self.entry = entry
        self.cell = class_cell(klass)
        self.version = self.cell.epoch


_RECEIVERS = 8


@always_inline
def _receiver(table, klass):
    slot = table[((klass >> 3) ^ (klass >> 13)) & (_RECEIVERS - 1)]
    if slot is not None and slot.klass == klass and slot.version is slot.cell.epoch:
        return slot.entry
    return LOOKUP_PENDING


def _remember(table, klass, entry):
    index = ((klass >> 3) ^ (klass >> 13)) & (_RECEIVERS - 1)
    slot = table[index]
    if slot is None:
        table[index] = _Receiver(klass, entry)
    else:
        slot.update(klass, entry)


class _SharedTarget(object):
    _immutable_fields_ = ['left', 'right']

    def __init__(self, left, right):
        self.left = left
        self.right = right

    def match(self, klass, mid):
        entry = lookup(self.left, mid)
        if entry is not None and entry is lookup(self.right, mid):
            if (klass == self.left) | (klass == self.right):
                return entry
        return None


_BY_CLASS = _SharedTarget(0, 0)


@elidable
def _specialization(site):
    if site.shared_target is None:
        choice = _BY_CLASS
        table = site.ic_more
        if (table is not None and site.ic_entry is not None and
                site.ic_version is registry.recorded.epoch and
                site.ic_name is name_version(site.mid) and
                site.ic_cls is site.ic_cell.epoch and
                not boot.weak_class_p(site.ic_klass)):
            other = None
            for slot in table:
                if slot is None or slot.version is not slot.cell.epoch:
                    continue
                if other is not None or slot.entry is not site.ic_entry:
                    other = None
                    break
                other = slot
            if other is not None and not boot.weak_class_p(other.klass):
                choice = _SharedTarget(site.ic_klass, other.klass)
        site.shared_target = choice
    return site.shared_target


BY_CLASS = 0
BY_TARGET = 1
SITE_CLASSES = 32
send_ladder = make_ladder([SITE_CLASSES])


@always_inline
def site_class(site, klass):
    if we_are_jitted():
        if send_ladder.level(site) == BY_CLASS:
            return send_ladder.key_int(site, BY_CLASS, klass)
        return klass
    send_ladder.observe(site, BY_CLASS, klass)
    return klass


@always_inline
def site_declines_class(site):
    return we_are_jitted() and send_ladder.level(site) != BY_CLASS


@always_inline
def site_lookup(site, klass, mid):
    if we_are_jitted():
        at = send_ladder.level(site)
        if at == BY_CLASS:
            if isconstant(site) and mid == site.mid and \
                    not isconstant(klass):
                pair = _specialization(site)
                if pair is not _BY_CLASS:
                    entry = pair.match(klass, mid)
                    if entry is not None:
                        return entry
            return lookup(send_ladder.key_int(site, BY_CLASS, klass), mid)
        entry = lookup(klass, mid)
        return send_ladder.key_ref(site, BY_TARGET, entry)
    send_ladder.observe(site, BY_CLASS, klass)
    if mid != site.mid:
        return lookup(klass, mid)
    return _cached_lookup(site, klass, mid)


@always_inline
def _cached_lookup(site, klass, mid):
    if site.ic_version is registry.recorded.epoch and site.ic_name is name_version(mid):
        if site.ic_klass != klass:
            return _other_receiver(site, klass)
        if site.ic_cls is site.ic_cell.epoch:
            return site.ic_entry

    return _fill_site(site, klass)


def _fill_site(site, klass):
    mid = site.mid
    entry = lookup(klass, mid)
    site.ic_more = None
    site.ic_entry = entry
    site.ic_klass = klass
    site.ic_version = registry.recorded.epoch
    site.ic_name = name_version(mid)
    site.ic_cell = class_cell(klass)
    site.ic_cls = site.ic_cell.epoch
    return entry


def _other_receiver(site, klass):
    table = site.ic_more
    if table is None:
        table = [None] * _RECEIVERS
        site.ic_more = table
    entry = _receiver(table, klass)
    if entry is LOOKUP_PENDING:
        entry = lookup(klass, site.mid)
        _remember(table, klass, entry)
    return entry


def invalidate_for(mid, only=0):
    if invalidation_scope.method_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    invalidations.skipped += 1
    entry_memos.forget_part(mid, only)
    answer_memos.forget_part(mid, only)
    site_memos.forget_part(mid, only)
    attr_memos.forget_part(mid, only)
    if mid in memo_names:
        target_memo.forget_all()
        memo_names.clear()
    if only != 0:
        bump_singleton(only)
    else:
        names.of(mid).fire()
        _responds_changed(mid)
    flush_trampoline_cache()


def heirless(klass):
    return klass if klass != 0 and boot.weak_class_p(klass) else 0


def invalidate_class(klass):
    if invalidation_scope.class_global:
        flush_trampoline_cache()
        invalidate_owners()
        return
    if not gcroots.seen_class(klass):
        invalidations.skipped += 1
        return
    class_cell(klass).fire()
    forget_memos()
    invalidations.count += 1
    if invalidations.hook is not None:
        invalidations.hook()
    flush_trampoline_cache()


def invalidate_owners():
    forget_memos()
    invalidations.count += 1
    debug.note_invalidation(invalidations.count)
    if invalidations.hook is not None:
        invalidations.hook()
    registry.everything.fire()
    registry.recorded.fire()
    flush_trampoline_cache()


def _ask_answer(klass, mid):
    rid = rubycall.rid(mid)
    owner = boot.method_owner(klass, rid)
    shown = visibility.PUBLIC
    if owner != value.Q_NIL:
        shown = boot.method_visibility(klass, rid)
    gcroots.register_class(owner)
    entry = own_lookup(owner, mid)
    if entry is not None and entry.visibility != shown:
        entry.visibility = shown
    return visibility.answer(owner, shown)


method_answers = answers.table('method answer', _ask_answer, method_signals,
                               [0])


@dont_look_inside
def _settled_answer(klass, mid):
    settle_memos()
    return method_answers.find(klass, mid)


def shown_as(entry, shown, owner):
    return MethodEntry(
        entry.w_iseq, shown, entry.owner, entry.mid, entry.cref,
        entry.kind, entry.ivar, entry.lexical, entry.w_block,
        entry.block_only, owner)


@dont_look_inside
def alias_source(klass, mid):
    entry = lookup(klass, mid)
    if entry is None or entry.shown_by == entry.owner:
        return entry
    return shown_as(entry, boot.innermost_visibility(klass, rubycall.rid(mid)),
                    entry.owner)


def _ask_core_intact(klass, mid):
    return boot.basic_method_p(klass, rubycall.rid(mid))


core_intact = answers.table('core intact', _ask_core_intact, method_signals,
                            [0]).find


@dont_look_inside
def _memo_answer(klass, mid):
    if target_memo.due:
        return OWNER_UNKNOWN
    e = target_memo.find(klass, mid, _HAVE_OWNER)
    if e >= 0:
        return target_memo.int_at(e)
    kept = method_answers.peek(klass, mid)
    if kept is None:
        return OWNER_UNKNOWN
    memo_names[mid] = None
    target_memo.keep_int(klass, mid, _HAVE_OWNER, kept.answer)
    return kept.answer


_find_answer = with_memo(answer_memos, method_answers.find, False)


def answer_of(klass, mid):
    if we_are_jitted() and not isconstant(mid):
        got = _memo_answer(klass, mid)
        return got if got != OWNER_UNKNOWN else _settled_answer(klass, mid)
    return _find_answer(klass, mid)


def owner_of(klass, mid):
    return visibility.owner_in(answer_of(klass, mid))


RESPONDS_MISSING = 2
RESPOND_PROTOCOL = [symbols.intern('respond_to?'),
                    symbols.intern('respond_to_missing?')]


respond_protocol = Signal()
respond_names = Signals(1024)


def _responds_changed(mid):
    respond_names.of(rubycall.sym_value(mid)).fire()
    if mid in RESPOND_PROTOCOL:
        respond_protocol.fire()


def _respond_signals(klass, sym):
    return class_signals(klass) + (respond_names.of(sym), respond_protocol)


def _ask_responds(klass, sym):
    if (sym & value.SYMBOL_MASK) == value.SYMBOL_FLAG:
        rubycall.mid_of_name(sym)
    return boot.responds(klass, sym)


responds = answers.table('responds', _ask_responds, _respond_signals,
                         [0, 1]).find


def _ask_sym_name(sym):
    v = boot.sym_name(sym)
    gcroots.pin_forever(v)
    return v


def _sym_name_signals(sym):
    return ()


sym_names = answers.table('symbol name', _ask_sym_name, _sym_name_signals, [0])


@dont_look_inside
def _settled_sym_name(sym):
    settle_memos()
    return sym_names.find(sym)


@dont_look_inside
def _memo_sym_name(sym):
    if name_memo.due:
        return 0
    e = name_memo.find(sym, 0, _HAVE_ANSWER)
    if e >= 0:
        return name_memo.int_at(e)
    entry = sym_names.peek(sym)
    if entry is None:
        return 0
    name_memo.keep_int(sym, 0, _HAVE_ANSWER, entry.answer)
    return entry.answer


def sym_name(sym):
    if we_are_jitted() and not isconstant(sym):
        got = _memo_sym_name(sym)
        return got if got != 0 else _settled_sym_name(sym)
    return sym_names.find(sym)


def _kind_signals(klass, target):
    return class_signals(klass)


kind_of = answers.table('kind of', boot.class_le, _kind_signals, [0, 1]).find


@dont_look_inside
def memo_known(klass):
    e = known_memo.find(klass, 0, _HAVE_ANSWER)
    if e >= 0:
        return known_memo.int_at(e) != 0
    got = klass in registry.supers
    known_memo.keep_int(klass, 0, _HAVE_ANSWER, 1 if got else 0)
    return got


@always_inline
def _is_kin(caller, owner):
    return kind_of(promote(value.class_of(caller)), owner) == 1


refusal = visibility.make_refusal(_is_kin)


def _ask_struct_index(klass, mid):
    return boot.struct_accessor(klass, rubycall.rid(mid))


struct_member_index = answers.table('struct index', _ask_struct_index,
                                    method_signals, [0]).find


def is_struct(v, klass):
    if we_are_jitted() and isconstant(klass) and \
            kind_of(klass, value.core_class(value.C_STRUCT)) != 1:
        return False
    return value.heap_type(v) == value.T_STRUCT


ATTR_NONE = -1
NATIVE_BASE = -3


def _ask_attr(klass, mid):
    writer = symbols.name_of(mid).endswith('=')
    r = boot.attr_ivar(klass, rubycall.rid(mid), 1 if writer else 0)
    if r != 0:
        ivar = rubycall.intern_rid(r)
        if ivar == rubycall.NO_MID:
            return ATTR_NONE
        return ivar * 2 + (1 if writer else 0)
    n = native.index(klass, rubycall.rid(mid))
    return NATIVE_BASE - (n - 1) if n != 0 else ATTR_NONE


cruby_attr = with_memo(attr_memos,
                       answers.table('host attribute', _ask_attr,
                                     method_signals, [0]).find, False)


class _PinnedEntries(object):
    def __init__(self):
        self.tab = {}


pinned_entries = _PinnedEntries()


SEND_ENTRY = 0
SUPER_ENTRY = 1


def _callee(kind, klass, mid, cme):
    if cme == 0:
        return None
    if cme not in pinned_entries.tab:
        pinned_entries.tab[cme] = None
        gcroots.pin_forever(cme)
    return Callee(klass, mid, cme, _reside(kind, klass, mid, cme),
                  boot.callee_code(cme))


def _same_callee(a, b):
    if a is None or b is None:
        return a is b
    return a.handle == b.handle and a.resident is b.resident


def _ask_send_entry(klass, mid):
    cme = boot.send_entry(klass, rubycall.rid(mid))
    if cme == 0:
        debug.note_host_why(klass, mid)
    elif debug.coverage.enabled:
        debug.note_host_iseq(klass, mid, boot.entry_iseq_kind(cme))
    return _callee(SEND_ENTRY, klass, mid, cme)


def _ask_super_entry(klass, owner, mid):
    return _callee(SUPER_ENTRY, klass, mid,
                   boot.super_entry(klass, owner, rubycall.rid(mid)))


def _guest_of(kind, key, name, handle, token):
    rid = boot.entry_original_id(handle)
    if rid != rubycall.rid(name):
        debug.note_round_trip(key, name, kind, 'renamed')
        return None
    found, entry = trampoline_entry(rid, boot.entry_owner(handle), token, key)
    if found != name or entry is None:
        debug.note_round_trip(key, name, kind, 'no guest entry')
        return None
    debug.note_round_trip(key, name, kind, 'resident')
    return entry


_reside, residency = make_residency(boot.entry_guest_def, _guest_of)
callees = make_host_entry(rubycall.call_entry_words,
                          rubycall.call_entry_vector,
                          rubycall.call_entry_code)
host_callee = with_memo(site_memos,
                        answers.table('send entry', _ask_send_entry,
                                      method_signals, [0],
                                      _same_callee).find, True)


def super_signals(klass, owner, mid):
    return method_signals(klass, mid)


super_callee = answers.table('super entry', _ask_super_entry, super_signals,
                             [0, 1], _same_callee).find


@always_inline
def resident_entry(klass, mid, has_block):
    if not guest_named(mid) or rubycall.has_send_policy(mid):
        return None
    entry = residency.resident(host_callee(klass, mid))
    if entry is not None and skips_send(entry, klass, has_block):
        return None
    if entry is not None:
        debug.count_resident(mid)
    return entry


@always_inline
def resident_super(klass, owner, mid, has_block):
    if not guest_named(mid):
        return None
    entry = residency.resident(super_callee(klass, owner, mid))
    if entry is not None and skips_send(entry, klass, has_block):
        return None
    if entry is not None:
        debug.count_resident(mid)
    return entry


cvar_signal = Signal()


def _cvar_signals(base, mid):
    return cvar_signal, class_cell(base)


def _ask_cvar_holder(base, mid):
    holder = boot.cvar_holder(base, rubycall.rid(mid))
    gcroots.register_class(holder)
    return holder


cvar_holder = answers.table('class variable holder', _ask_cvar_holder,
                            _cvar_signals, [0]).find


def cvar_state_changed():
    host_effects.witness.note(host_effects.INVALIDATIONS)
    cvar_signal.fire()


def _ask_super_owner(klass, owner, mid):
    found = boot.super_owner(klass, owner, rubycall.rid(mid))
    gcroots.register_class(found)
    return found


super_owner = answers.table('super owner', _ask_super_owner, super_signals,
                            [0, 1]).find


def _ask_super_method(klass, owner, mid):
    m = boot.super_method(klass, owner, rubycall.rid(mid))
    gcroots.pin_forever(m)
    return m


def _made_anew(a, b):
    return True


super_method = answers.table('super method', _ask_super_method,
                             super_signals, [0, 1], _made_anew).find


struct_arity = answers.table('struct arity', boot.struct_arity, class_signals,
                             [0]).find


@dont_look_inside
def classes_gone(n):
    acquired = threading.enter_callback()
    try:
        if rubycall.stress.purge:
            rgc.collect(0)
        _forget_classes(n)
    finally:
        threading.leave_callback(acquired)


@specialize.call_location()
def _drop_pairs(tab, dead):
    keys = []
    for key in tab:
        if key[0] in dead or key[1] in dead:
            keys.append(key)
    for key in keys:
        del tab[key]


def _forget_classes(n):
    forget_memos()
    dead = {}
    dropped = {}
    i = 0
    while i < n:
        k = boot.gone_class(i)
        dead[k] = None
        gcroots.forget_class(k)
        cell = singleton_cells.tab.get(k, None)
        if cell is not None:
            del singleton_cells.tab[k]
            cell.fire()
        table = registry.methods.get(k, None)
        if table is not None:
            del registry.methods[k]
            for entry in table.values():
                dropped[entry] = None
        if k in registry.supers:
            del registry.supers[k]
        forget_const_base(k)
        i += 1
    if len(dropped) > 0:
        registry.defs.discard(dropped)
    _drop_pairs(_bmethod_idents, dead)
    answers.forget_words(dead)
    i = 0
    while i < _TC_SIZE:
        if _tc_klasses[i] in dead:
            _tc_klasses[i] = 0
        i += 1


from rpyyarv.dispatch.trampoline import (flush_trampoline_cache, _TC_SIZE,
                                         _tc_klasses, _bmethod_idents,
                                         trampoline_entry,
                                         guest_named)
from rpyyarv.dispatch.core import skips_send
from rpyyarv.dispatch.consts import forget_const_base
