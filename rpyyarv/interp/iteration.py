from __future__ import absolute_import

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import debug
from rpyyarv import insns
from rpyyarv import optable
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.continuation import GENERIC, KeyTable, make_key_selector
from rpyyarv.cursor_iteration import make_cursor_iterator
from rpyyarv.interp import joins
from rpyyarv.interp.stackops import _drop
from rpyyarv.rlib import always_inline, promote, we_are_jitted

BOUND = 64

HOT_ITERATIONS = 128

_lookup, _admit = make_key_selector(BOUND)

_BRANCHES = [insns.JUMP, insns.BRANCHIF, insns.BRANCHUNLESS, insns.BRANCHNIL]


def _scan(code):
    yields = False
    loops = False
    pc = 0
    while pc < len(code):
        op = code[pc]
        if op == insns.INVOKEBLOCK:
            yields = True
        elif op in _BRANCHES and code[pc + 1] <= pc:
            loops = True
        pc += 1 + optable.NUM_OPERANDS[op]
    return yields, loops


PACKED_COUNT = 'argc'


def _packs_values(w_iseq):
    return (w_iseq.rest_start == 0 and w_iseq.nparams == 0
            and len(w_iseq.opt_table) == 0 and w_iseq.post_num == 0
            and len(w_iseq.kw_table) == 0 and w_iseq.kwrest < 0
            and w_iseq.block_start < 0 and len(w_iseq.local_names) >= 2
            and w_iseq.local_names[1] == PACKED_COUNT)


def mark_owned(w_iseq):
    if _packs_values(w_iseq):
        w_iseq.packs_values = True
    yields, loops = _scan(w_iseq.code)
    if yields:
        w_iseq.forwards = True
        if loops:
            w_iseq.iterates = True
            w_iseq.key_table = KeyTable()
    joins.prepare(w_iseq)
    for w in w_iseq.iseqs:
        if w is not None:
            mark_owned(w)
    for entry in w_iseq.catches:
        if entry.w_iseq is not None:
            mark_owned(entry.w_iseq)


def _pair(w_block):
    if w_block is None or w_block.kind != block_mod.KIND_ISEQ:
        return None, None
    b = promote(w_block.w_iseq)
    u = None
    if b.forwards:
        outer = w_block.outer
        if outer is not None and outer.kind == block_mod.KIND_ISEQ:
            u = promote(outer.w_iseq)
    return b, u


def key_of(iseq, frame):
    if not iseq.iterates:
        return GENERIC
    b, u = _pair(frame.block)
    if b is None:
        return GENERIC
    if we_are_jitted():
        return _admit(iseq.key_table, b, u)
    return _lookup(iseq.key_table, b, u)


def at_backedge(iseq, frame, key):
    if we_are_jitted() or key != GENERIC or not iseq.iterates:
        return key
    b, u = _pair(frame.block)
    if b is None:
        return GENERIC
    table = iseq.key_table
    if len(table.primary) >= BOUND:
        return _lookup(table, b, u)
    ident = b if u is None else u
    ident.iter_hits += 1
    if ident.iter_hits < HOT_ITERATIONS:
        return _lookup(table, b, u)
    return _admit(table, b, u)


def _fail(hash_v, code):
    boot.hash_iter_fail(hash_v, code)


def _remove_slow(hash_v, cursor):
    boot.hash_iter_remove_slow(hash_v, cursor)


def _unlock_slow(hash_v):
    boot.hash_iter_unlock_slow(hash_v)


def _verify(hash_v, cursor):
    boot.hash_iter_verify(hash_v, cursor)


hash_begin, hash_next, hash_delete, hash_end = make_cursor_iterator(
    boot.hash_iter_lock, boot.hash_iter_lock_slow, boot.hash_iter_step,
    _verify, boot.hash_iter_advance, _fail, boot.hash_iter_unlock,
    _unlock_slow, boot.hash_iter_remove, _remove_slow)

HASH_BEGIN = symbols.intern('__rpyyarv_hash_begin__')
HASH_NEXT = symbols.intern('__rpyyarv_hash_next__')
HASH_KEY = symbols.intern('__rpyyarv_hash_key__')
HASH_VALUE = symbols.intern('__rpyyarv_hash_value__')
HASH_DELETE = symbols.intern('__rpyyarv_hash_delete__')
HASH_END = symbols.intern('__rpyyarv_hash_end__')
HASH_DUP = symbols.intern('__rpyyarv_hash_dup__')
HASH_COMPACT = symbols.intern('__rpyyarv_hash_compact__')
HASH_MODIFY = symbols.intern('__rpyyarv_hash_modify__')
HASH_SIZE = symbols.intern('__rpyyarv_hash_size__')
HASH_HAS_KEY = symbols.intern('__rpyyarv_hash_has_key__')
HASH_REMOVE = symbols.intern('__rpyyarv_hash_remove__')
HASH_STORE = symbols.intern('__rpyyarv_hash_store__')


@always_inline
def is_cursor_mid(mid):
    return (mid == HASH_BEGIN or mid == HASH_NEXT or mid == HASH_KEY
            or mid == HASH_VALUE or mid == HASH_DELETE or mid == HASH_END
            or mid == HASH_DUP or mid == HASH_COMPACT or mid == HASH_MODIFY
            or mid == HASH_SIZE or mid == HASH_HAS_KEY or mid == HASH_REMOVE
            or mid == HASH_STORE)


def _fix(frame, at):
    v = frame.slots[at]
    if not value.is_fixnum(v):
        return False, 0
    return True, value.fix2int(v)


@always_inline
def cursor_send(frame, recv_at, mid, argc):
    if argc < 1:
        return value.Q_UNDEF
    h = frame.slots[recv_at + 1]
    if not value.is_hash(h):
        return value.Q_UNDEF
    if mid == HASH_HAS_KEY or mid == HASH_REMOVE or mid == HASH_STORE:
        return _keyed_send(frame, recv_at, h, mid, argc)
    if argc == 1:
        if mid == HASH_BEGIN:
            v = value.int2fix(hash_begin(h))
        elif mid == HASH_DUP:
            v = boot.hash_dup_plain(h)
        elif mid == HASH_COMPACT:
            if not value.hash_ar_table(h):
                boot.hash_compact(h)
            v = value.Q_NIL
        elif mid == HASH_MODIFY:
            if value.heap_frozen(h):
                boot.hash_check_frozen(h)
            v = value.Q_NIL
        elif mid == HASH_SIZE:
            v = value.int2fix(boot.hash_size(h))
        else:
            return value.Q_UNDEF
    elif argc == 2:
        ok, n = _fix(frame, recv_at + 2)
        if not ok:
            return value.Q_UNDEF
        if mid == HASH_KEY:
            v = boot.hash_iter_key(h, n)
        elif mid == HASH_VALUE:
            v = boot.hash_iter_value(h, n)
        elif mid == HASH_END:
            hash_end(h, n)
            v = value.Q_NIL
        else:
            return value.Q_UNDEF
    elif argc == 3:
        ok, t = _fix(frame, recv_at + 2)
        ok2, i = _fix(frame, recv_at + 3)
        if not ok or not ok2:
            return value.Q_UNDEF
        if mid == HASH_NEXT:
            v = value.int2fix(hash_next(h, t, i))
        elif mid == HASH_DELETE:
            hash_delete(h, t, i)
            v = value.Q_NIL
        else:
            return value.Q_UNDEF
    else:
        return value.Q_UNDEF
    _drop(frame, recv_at)
    debug.count_native()
    return v


def _keyed_send(frame, recv_at, h, mid, argc):
    if mid == HASH_HAS_KEY and argc == 2:
        key = frame.slots[recv_at + 2]
        if value.is_immediate(key) or value.is_plain_string(key):
            found = boot.hash_lookup_fast(h, key)
        else:
            found = boot.hash_lookup(h, key)
        v = value.newbool(found != value.Q_UNDEF)
    elif mid == HASH_REMOVE and argc == 2:
        boot.hash_delete(h, frame.slots[recv_at + 2])
        v = value.Q_NIL
    elif mid == HASH_STORE and argc == 3:
        key = frame.slots[recv_at + 2]
        val = frame.slots[recv_at + 3]
        if (value.is_immediate(key) or value.is_plain_string(key)) \
                and value.hash_writable(h):
            boot.hash_aset_fast(h, key, val)
        else:
            boot.hash_aset(h, key, val)
        v = value.Q_NIL
    else:
        return value.Q_UNDEF
    _drop(frame, recv_at)
    debug.count_native()
    return v
