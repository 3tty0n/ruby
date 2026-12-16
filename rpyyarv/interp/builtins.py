from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv.host import arrays
from rpyyarv import debug
from rpyyarv import gcroots
from rpyyarv import helpers
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.iseq import W_CallInfo
from rpyyarv.rlib import (dont_look_inside, rpython_gc_collect,
                          rpython_heap_bytes, unroll_safe)

from rpyyarv.interp.consts_ids import (ENC_FIND, HASH_MERGE_BANG_PTR,
                                       HASH_MERGE_PTR)

ARY_NEW_BLOCK_MAX = 64


ARY_NEW_FILL_MAX = 128


@dont_look_inside
def _array_new(size, fill, argc):
    if argc > 2:
        return value.Q_UNDEF
    if argc == 0:
        return arrays.new_capa(0)
    if not value.is_fixnum(size):
        return value.Q_UNDEF
    n = value.fix2int(size)
    if n < 0:
        return value.Q_UNDEF
    if argc == 2 and n > ARY_NEW_FILL_MAX:
        return value.Q_UNDEF
    return arrays.new_filled(n, fill)


@unroll_safe
def _array_new_block(frame, recv_at, argc, w_block):
    if argc != 1:
        return value.Q_UNDEF
    size = frame.slots[recv_at + 1]
    if not value.is_fixnum(size):
        return value.Q_UNDEF
    n = value.fix2int(size)
    if n < 0 or n > ARY_NEW_BLOCK_MAX:
        return value.Q_UNDEF
    ary = arrays.new_capa(n)
    frame.slots[recv_at] = ary
    i = 0
    while i < n:
        v = call_block(w_block, [value.int2fix(i)])
        arrays.store_fresh(ary, i, v)
        i += 1
    _drop(frame, recv_at)
    return ary


def _array_each_slice(ary, size, w_block):
    at = 0
    while at < value.ary_len(ary):
        remaining = value.ary_len(ary) - at
        count = size if size < remaining else remaining
        part = boot.ary_subseq(ary, at, count)
        call_block(w_block, [part])
        at += count
    return ary


P_REQ = symbols.intern('req')
P_OPT = symbols.intern('opt')
P_REST = symbols.intern('rest')
P_KEYREQ = symbols.intern('keyreq')
P_KEY = symbols.intern('key')
P_KEYREST = symbols.intern('keyrest')
P_BLOCK = symbols.intern('block')


def _local_name(w_iseq, slot):
    if slot < 0 or slot >= len(w_iseq.local_names):
        return ''
    return w_iseq.local_names[slot]


def _param(out, kind, name):
    if name == '':
        boot.ary_push1(out, arrays.new([rubycall.sym_value(kind)]))
    else:
        boot.ary_push1(out, arrays.new(
            [rubycall.sym_value(kind),
             rubycall.sym_value(symbols.intern(name))]))


def _iseq_parameters(w_iseq, is_proc):
    lead = P_OPT if is_proc else P_REQ
    out = arrays.new([])
    gcroots.hold(out)
    try:
        i = 0
        while i < w_iseq.nparams:
            _param(out, lead, _local_name(w_iseq, i))
            i += 1
        n_opt = len(w_iseq.opt_table) - 1 if len(w_iseq.opt_table) > 0 else 0
        i = 0
        while i < n_opt:
            _param(out, P_OPT, _local_name(w_iseq, w_iseq.nparams + i))
            i += 1
        if w_iseq.rest_start >= 0:
            _param(out, P_REST, _local_name(w_iseq, w_iseq.rest_start))
        i = 0
        while i < w_iseq.post_num:
            _param(out, lead, _local_name(w_iseq, w_iseq.post_start + i))
            i += 1
        i = 0
        while i < len(w_iseq.kw_table):
            kind = P_KEYREQ if i < w_iseq.kw_required else P_KEY
            _param(out, kind, symbols.name_of(w_iseq.kw_table[i]))
            i += 1
        if w_iseq.kwrest >= 0:
            _param(out, P_KEYREST, _local_name(w_iseq, w_iseq.kwrest))
        if w_iseq.block_start >= 0:
            _param(out, P_BLOCK, _local_name(w_iseq, w_iseq.block_start))
    finally:
        gcroots.release(out)
    return out


def _integer_step(recv, limit, step, w_block):
    i = value.fix2int(recv)
    stop = value.fix2int(limit)
    by = value.fix2int(step)
    if by > 0:
        while i <= stop:
            call_block(w_block, [value.int2fix(i)])
            i += by
    else:
        while i >= stop:
            call_block(w_block, [value.int2fix(i)])
            i += by
    return recv


def _array_each_with_index(ary, w_block):
    i = 0
    while i < value.ary_len(ary):
        call_block(w_block, [value.ary_at(ary, i), value.int2fix(i)])
        i += 1
    return ary


MAX_BACKTRACE = 4096


COMPILED_PATH = '<compiled>'


def _running_method(frame):
    f = frame
    n = 0
    while f is not None and n < MAX_SCOPES:
        entry = f.entry
        if entry is not None:
            return rubycall.sym_value(entry.mid)
        f = f.defining_frame
        n += 1
    return value.Q_NIL


@dont_look_inside
def _backtrace():
    ary = arrays.new([])
    gcroots.hold(ary)
    try:
        n = 0
        at = 0
        for f in gcroots.frames():
            if n >= MAX_BACKTRACE:
                break
            n += 1
            w_iseq = f.w_iseq
            path = w_iseq.path
            if path == COMPILED_PATH or path == '':
                continue
            arrays.store(ary, at, boot.str_new(path))
            arrays.store(ary, at + 1,
                         value.int2fix(w_iseq.line_for(f.pc)))
            arrays.store(ary, at + 2, boot.str_new(w_iseq.name))
            at += 3
    finally:
        gcroots.release(ary)
    return ary


@dont_look_inside
def _dir_of(frame):
    path = frame.w_iseq.path
    if path == '' or path.startswith('<'):
        return value.Q_UNDEF
    return boot.dir_of(boot.str_new(path))


@dont_look_inside
def _r1_stats():
    live_handles = 0
    i = 0
    while i < len(block_table.table):
        if block_table.table[i] is not None:
            live_handles += 1
        i += 1
    live_fibers = 0
    registry = gcroots.state.fibers
    if registry is not None:
        for st in registry.states.values():
            if not st.dead:
                live_fibers += 1
    ary = arrays.new([])
    gcroots.hold(ary)
    try:
        arrays.store(ary, 0, value.int2fix(live_handles))
        arrays.store(ary, 1, value.int2fix(len(block_table.table)))
        arrays.store(ary, 2, value.int2fix(boot.dead_handle_count()))
        arrays.store(ary, 3, value.int2fix(live_fibers))
        arrays.store(ary, 4, value.int2fix(rpython_heap_bytes()))
    finally:
        gcroots.release(ary)
    return ary


@dont_look_inside
def _r1_collect():
    rpython_gc_collect()
    return value.Q_NIL


class _Proxy(object):
    _immutable_fields_ = ['value?']

    def __init__(self):
        self.value = 0


class _FiberKill(object):
    _immutable_fields_ = ['value?']

    def __init__(self):
        self.value = 0


fiber_kill = _FiberKill()


proxy = _Proxy()


class _Encodings(object):
    _immutable_fields_ = ['value?']

    def __init__(self):
        self.value = 0


encodings = _Encodings()


class _RegexpClass(object):
    _immutable_fields_ = ['value?']

    def __init__(self):
        self.value = 0


regexp_class = _RegexpClass()


enc_cache = {}


SPACESHIP_CI = W_CallInfo(helpers.SPACESHIP, 1)


@unroll_safe
def _comparable_op(frame, mid, recv_at):
    recv = frame.slots[recv_at]
    arg = frame.slots[recv_at + 1]
    cmp = invoke(frame, SPACESHIP_CI)
    if value.is_fixnum(cmp):
        c = value.fix2int(cmp)
        if mid == helpers.LT:
            return value.newbool(c < 0)
        if mid == helpers.LE:
            return value.newbool(c <= 0)
        if mid == helpers.GT:
            return value.newbool(c > 0)
        return value.newbool(c >= 0)
    gcroots.hold(recv)
    gcroots.hold(arg)
    try:
        return rubycall.call(recv, mid, [arg])
    finally:
        gcroots.release(arg)
        gcroots.release(recv)


def _encoding_find(frame, recv, recv_at):
    name_v = frame.slots[recv_at + 1]
    if value.is_immediate(name_v) or not boot.is_string(name_v):
        return value.Q_UNDEF
    name = boot.str_of(name_v)
    if name in enc_cache:
        _drop(frame, recv_at)
        debug.count_native()
        return enc_cache[name]
    _drop(frame, recv_at)
    v = rubycall.call(recv, ENC_FIND, [name_v])
    gcroots.pin_forever(v)
    enc_cache[name] = v
    return v


class _VMCore(object):
    _immutable_fields_ = ['value?', 'merge_in_place?']

    def __init__(self):
        self.value = 0
        self.merge_in_place = 0


vm_core = _VMCore()


@dont_look_inside
def _vm_core():
    if vm_core.value == 0:
        v = boot.vm_core()
        boot.gc_register(v)
        vm_core.merge_in_place = HASH_MERGE_PTR \
            if boot.vmcore_merge_ptr_in_place() else HASH_MERGE_BANG_PTR
        vm_core.value = v
    return vm_core.value


from rpyyarv.interp.sends import invoke
from rpyyarv.interp.blocks import call_block, blocks as block_table
from rpyyarv.interp.throws import MAX_SCOPES
from rpyyarv.interp.stackops import _drop
