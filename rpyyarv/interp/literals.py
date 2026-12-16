"""Literal instructions and their materialization boundaries.

The interpreter supplies a frame and the first operand PC. A successful
trace-local consumer commits the stack effect and advances past the consumer.
A miss produces a fresh VALUE and leaves the consumer PC unchanged.
"""
from __future__ import absolute_import

from rpyyarv import boot, debug, dispatch, gcroots, helpers, insns, optable
from rpyyarv import rubycall, translation, value
from rpyyarv.error import UnsupportedOperation
from rpyyarv.host import arrays
from rpyyarv.virtual import make_virtual_sequence, make_template_consumer, make_read_executor
from rpyyarv.rlib import ovfcheck, unroll_safe, we_are_jitted
from rpyyarv.interp.consts_ids import BUFFER, FIRST, LAST
from rpyyarv.interp.stackops import _drop
from rpyyarv.interp.sends import _opt_send, send_owners

ArrayProxy = make_virtual_sequence(arrays, arrays.new_short)
# Bound the number of guards emitted for a dynamic index into frame slots.
MAX_VIRTUAL_ITEMS = 8


def _can_fuse():
    return translation.VIRTUAL_LITERALS and we_are_jitted() and not debug.state.enabled


def _plan_at(iseq, pc):
    if iseq.code[pc] == insns.SETLOCAL:
        slot = iseq.code[pc + 1]
        if slot < len(iseq.read_plans):
            plan = iseq.read_plans[slot]
            if plan is not None and plan.start == pc:
                return plan
    return None


def _measure_mid(op):
    if op == insns.OPT_LENGTH:
        return helpers.LENGTH
    if op == insns.OPT_SIZE:
        return helpers.SIZE
    if op == insns.OPT_EMPTY_P:
        return helpers.EMPTY_P
    return -1


def _restore_hash(template, mode):
    if template == 0:
        return rubycall.hash_new(0)
    return rubycall.hash_resurrect(template)


def _scalar(iseq, pc, a, b):
    """Evaluate only pure, non-allocating instructions before commit."""
    op = iseq.code[pc]
    if op == insns.PUTOBJECT:
        return iseq.consts[iseq.code[pc + 1]]
    # Unlike normal arithmetic, promotion to a heap number must be
    # deferred until the original bytecode runs with the frame restored.
    if op == insns.OPT_PLUS and helpers._fix2(a, b, helpers.B_INT_PLUS):
        n = value.fix2int(a) + value.fix2int(b)
    elif op == insns.OPT_MINUS and helpers._fix2(a, b, helpers.B_INT_MINUS):
        n = value.fix2int(a) - value.fix2int(b)
    elif op == insns.OPT_MULT and helpers._fix2(a, b, helpers.B_INT_MULT):
        try:
            n = ovfcheck(value.fix2int(a) * value.fix2int(b))
        except OverflowError:
            return value.Q_UNDEF
    else:
        return value.Q_UNDEF
    return value.int2fix(n) if value.fixable(n) else value.Q_UNDEF


def _template_reader(measure, restore):
    consume = make_template_consumer(measure, restore, value.Q_UNDEF)

    def project(frame, iseq, pc, source):
        return measure(source, _measure_mid(iseq.code[pc]))

    execute = make_read_executor(project, value.Q_UNDEF, value.Q_NIL, _scalar)

    def read(frame, iseq, pc, template, mode):
        plan = _plan_at(iseq, pc)
        if plan is not None and execute(plan, frame, iseq, template, frame.sp):
            return plan.end
        result, consumed = consume(template, mode, _measure_mid(iseq.code[pc]))
        frame.push(result)
        return pc + int(consumed)

    return read


_read_hash = _template_reader(helpers.hash_measure, _restore_hash)
_read_string = _template_reader(helpers.string_measure, boot.str_resurrect)


def put_hash(frame, iseq, pc, template):
    if _can_fuse():
        return _read_hash(frame, iseq, pc, template, 0)
    frame.push(_restore_hash(template, 0))
    return pc


def put_string(frame, iseq, pc, opcode):
    literal = iseq.consts[iseq.code[pc]]
    pc += 1
    chilled = int(opcode == insns.PUTCHILLEDSTRING)
    if _can_fuse():
        if _borrow_string(frame, iseq.code[pc], literal):
            return pc + 1
        return _read_string(frame, iseq, pc, literal, chilled)
    frame.push(boot.str_resurrect(literal, chilled))
    return pc


def _borrow_string(frame, op, literal):
    if op != insns.OPT_EQ and op != insns.OPT_LTLT:
        return False
    top = frame.sp - 1
    if top < 0:
        return False
    recv = frame.slots[top]
    if not value.is_plain_string(recv):
        return False
    if op == insns.OPT_EQ:
        if not helpers._str_eq_op():
            return False
        result = boot.str_eq(recv, literal)
    else:
        if not helpers._core_op(value.C_STRING, helpers.B_STR_LTLT, helpers.LTLT):
            return False
        # Frozen receivers and encoding negotiation decline before mutation.
        result = boot.str_append(recv, literal)
    if result == value.Q_UNDEF:
        return False
    frame.slots[top] = result
    return True


def new_array(frame, iseq, pc):
    n = iseq.code[pc]
    at = frame.sp - n
    if at < 0 or n < 0:
        raise UnsupportedOperation('newarray %d underflows the stack' % n)
    if _can_fuse() and n <= MAX_VIRTUAL_ITEMS:
        return _consume_array(frame, iseq, pc + 1, ArrayProxy.from_stack(at, n))
    result = ArrayProxy.allocate(frame, at, n)
    _drop(frame, at)
    frame.push(result)
    return pc + 1


def dup_array(frame, iseq, pc):
    template = iseq.consts[iseq.code[pc]]
    if _can_fuse():
        return _consume_array(frame, iseq, pc + 1, ArrayProxy.from_template(template))
    frame.push(arrays.resurrect(template))
    return pc + 1


def _consume_array(frame, iseq, pc, proxy):
    plan = _plan_at(iseq, pc)
    start = proxy.start if proxy.start >= 0 else frame.sp
    if plan is not None and _read_array(plan, frame, iseq, proxy, start):
        return plan.end
    result, next_pc = _try_array_read(frame, iseq, pc, proxy)
    if result == value.Q_UNDEF:
        result = proxy.materialize(frame)
    _drop(frame, start)
    frame.push(result)
    return next_pc


def _project_array(frame, iseq, pc, proxy):
    return _try_array_read(frame, iseq, pc, proxy)[0]


_read_array = make_read_executor(_project_array, value.Q_UNDEF, value.Q_NIL, _scalar)


def _try_array_read(frame, iseq, pc, proxy):
    code = iseq.code
    op = code[pc]
    if op == insns.OPT_LENGTH and helpers._ary_op(helpers.B_ARY_LENGTH):
        return value.int2fix(proxy.count), pc + 1
    if op == insns.OPT_SIZE and helpers._ary_op(helpers.B_ARY_SIZE):
        return value.int2fix(proxy.count), pc + 1
    if op == insns.OPT_EMPTY_P and helpers._ary_op(helpers.B_ARY_EMPTY_P):
        return value.newbool(proxy.count == 0), pc + 1
    if op == insns.OPT_SEND_WITHOUT_BLOCK:
        ci = iseq.callinfos[code[pc + 1]]
        if ci.simple and not ci.blockarg and ci.argc == 0 and (ci.mid == FIRST or ci.mid == LAST):
            bit = boot.ARRAY_FIRST if ci.mid == FIRST else boot.ARRAY_LAST
            if helpers.projection_allowed(value.C_ARRAY, bit, ci.mid):
                if proxy.count == 0:
                    return value.Q_NIL, pc + 2
                index = 0 if ci.mid == FIRST else proxy.count - 1
                return proxy.at(frame, index), pc + 2
    if (op == insns.PUTOBJECT or op == insns.GETLOCAL) and pc + 2 < len(code) \
            and code[pc + 2] == insns.OPT_AREF:
        operand = code[pc + 1]
        index = value.Q_UNDEF
        if op == insns.PUTOBJECT:
            index = iseq.consts[operand]
        elif operand == (operand & optable.LOCAL_SLOT_MASK):
            assert operand >= 0
            index = frame.local_get(operand)
        if value.is_fixnum(index) and helpers._ary_op(helpers.B_ARY_AREF):
            i = value.fix2int(index)
            if i < 0:
                i += proxy.count
            if 0 <= i < proxy.count:
                return proxy.at(frame, i), pc + 3
            return value.Q_NIL, pc + 3
    return value.Q_UNDEF, pc


# vm_opt_newarray_send_type (vm_core.h), indexed by method-1.
NEWARRAY_SEND_MID = [helpers.MAX, helpers.MIN, helpers.HASH, helpers.PACK,
                     helpers.PACK, helpers.INCLUDE_P]


def _compare_pair(frame, a, b, mid):
    # The callee can overwrite its arguments and trigger GC.
    gcroots.hold(a)
    gcroots.hold(b)
    try:
        cmp = _opt_send(frame, helpers.SPACESHIP, 1)
        if not value.is_fixnum(cmp):
            cmp = boot.cmp_sign(cmp, b, a)
        sign = value.fix2int(cmp)
        take_b = sign > 0 if mid == helpers.MAX else sign < 0
        return b if take_b else a
    finally:
        gcroots.release(b)
        gcroots.release(a)


@unroll_safe
def _minmax_sending(frame, at, count, mid):
    """vm_opt_newarray_max/min where some pair needs <=>: item <=> best,
    through rb_funcallv as OPTIMIZED_CMP calls it, and a tie keeps best.
    Every operand stays in its slot, rooted, until the answer is known;
    best is kept as a slot index so a moving collection cannot stale it."""
    best = at
    i = 1
    while i < count:
        j = at + i
        assert j >= 0
        r = helpers.pair_minmax(frame.slots[best], frame.slots[j], mid)
        if r == value.Q_UNDEF:
            cmp = rubycall.call1(frame.slots[j], helpers.SPACESHIP,
                                 frame.slots[best])
            if not value.is_fixnum(cmp):
                cmp = boot.cmp_sign(cmp, frame.slots[j], frame.slots[best])
            sign = value.fix2int(cmp)
            if sign > 0 if mid == helpers.MAX else sign < 0:
                best = j
        elif r != frame.slots[best]:
            best = j
        i += 1
    return frame.slots[best]


def dup_array_send(frame, template, mid):
    # The argument must remain rooted while the receiver is allocated.
    recv = arrays.resurrect(template)
    return rubycall.call1(recv, mid, frame.pop())


def new_array_send(frame, n, meth):
    """CRuby already fused this send. Retain all inputs until allocation."""
    argc = optable.NEWARRAY_SEND_ARGC[meth - 1]
    at = frame.sp - n
    count = n - argc
    if at < 0 or count < 0:
        raise UnsupportedOperation('opt_newarray_send %d underflows the stack' % n)
    mid = NEWARRAY_SEND_MID[meth - 1]
    if count == 2 and (mid == helpers.MAX or mid == helpers.MIN):
        bit = helpers.B_ARY_MAX if mid == helpers.MAX else helpers.B_ARY_MIN
        if helpers._core_op(value.C_ARRAY, bit, mid):
            a = frame.slots[at]
            b = frame.slots[at + 1]
            result = helpers.pair_minmax(a, b, mid)
            if result == value.Q_UNDEF:
                frame.slots[at] = b
                frame.slots[at + 1] = a
                return _compare_pair(frame, a, b, mid)
            _drop(frame, at)
            debug.count_native()
            return result
    if (mid == helpers.MAX or mid == helpers.MIN) and count != 2 \
            and count <= MAX_VIRTUAL_ITEMS:
        # vm_opt_newarray_max/min: no Array while the method is the core
        # one. The fold is pure; on a miss (a pair pair_minmax cannot order
        # without a send) nothing has run, and the sending walk starts over
        # with CRuby's operand order. Neither makes an Array.
        bit = helpers.B_ARY_MAX if mid == helpers.MAX else helpers.B_ARY_MIN
        if helpers._core_op(value.C_ARRAY, bit, mid):
            if count == 0:
                _drop(frame, at)
                return value.Q_NIL
            result = ArrayProxy.from_stack(at, count).fold(
                frame, helpers.pair_minmax, mid, value.Q_UNDEF)
            if result == value.Q_UNDEF:
                result = _minmax_sending(frame, at, count, mid)
            else:
                debug.count_native()
            _drop(frame, at)
            return result

    recv = ArrayProxy.allocate(frame, at, count)
    if argc == 2:
        result = _pack_buffer(recv, frame.slots[at + count],
                              frame.slots[at + count + 1])
        _drop(frame, at)
        return result
    arg = 0
    if argc == 1:
        arg = frame.slots[at + count]
    _drop(frame, at)
    frame.push(recv)
    if argc == 1:
        frame.push(arg)
    return _opt_send(frame, mid, argc)


def _pack_buffer(recv, fmt, buffer):
    # fmt and buffer stay in the frame. The newly created array has no slot.
    gcroots.hold(recv)
    try:
        if send_owners.array_pack != 0 \
                and dispatch.owner_of(value.class_of(recv), helpers.PACK) \
                == send_owners.array_pack:
            result = boot.pack_double_into(recv, fmt, buffer)
            if result != value.Q_UNDEF:
                debug.count_native()
                return result
        key = rubycall.sym_value(BUFFER)
        kwargs = boot.hash_new(1)
        gcroots.hold(kwargs)
        try:
            boot.hash_aset(kwargs, key, buffer)
            return rubycall.call_kw(recv, helpers.PACK, [fmt, kwargs])
        finally:
            gcroots.release(kwargs)
    finally:
        gcroots.release(recv)
