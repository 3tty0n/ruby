from __future__ import absolute_import

from rpyyarv import boot, debug, dispatch, helpers, optable
from rpyyarv import rubycall, value
from rpyyarv.host import arrays
from rpyyarv.virtual import copy_slots
from rpyyarv.rlib import unroll_safe
from rpyyarv.visibility import ON_SELF
from rpyyarv.interp.consts_ids import BUFFER
from rpyyarv.interp.stackops import _drop
from rpyyarv.interp.sends import _opt_send, send_owners

MAX_UNROLLED = 8

NEWARRAY_SEND_MID = [helpers.MAX, helpers.MIN, helpers.HASH, helpers.PACK,
                     helpers.PACK, helpers.INCLUDE_P]


def _compare_pair(frame, a, b, mid):
    cmp = _opt_send(frame, helpers.SPACESHIP, 1, ON_SELF)
    if not value.is_fixnum(cmp):
        cmp = boot.cmp_sign(cmp, b, a)
    sign = value.fix2int(cmp)
    take_b = sign > 0 if mid == helpers.MAX else sign < 0
    return b if take_b else a


@unroll_safe
def _minmax(frame, at, count, mid):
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
    recv = arrays.resurrect(template)
    return rubycall.call1(recv, mid, frame.pop())


def new_array_send(frame, n, meth):
    argc = optable.NEWARRAY_SEND_ARGC[meth - 1]
    at = frame.below(n)
    count = n - argc
    assert count >= 0
    mid = NEWARRAY_SEND_MID[meth - 1]
    if count == 2 and (mid == helpers.MAX or mid == helpers.MIN):
        bit = helpers.B_ARY_MAX if mid == helpers.MAX else helpers.B_ARY_MIN
        if helpers._core_op(value.C_ARRAY, bit):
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
            and count <= MAX_UNROLLED:
        bit = helpers.B_ARY_MAX if mid == helpers.MAX else helpers.B_ARY_MIN
        if helpers._core_op(value.C_ARRAY, bit):
            if count == 0:
                _drop(frame, at)
                return value.Q_NIL
            result = _minmax(frame, at, count, mid)
            _drop(frame, at)
            return result

    recv = arrays.new(copy_slots(frame, at, count))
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
    if send_owners.array_pack != 0 \
            and dispatch.owner_of(value.class_of(recv), helpers.PACK) \
            == send_owners.array_pack:
        result = boot.pack_double_into(recv, fmt, buffer)
        if result != value.Q_UNDEF:
            debug.count_native()
            return result
    key = rubycall.sym_value(BUFFER)
    kwargs = boot.hash_new(1)
    boot.hash_aset(kwargs, key, buffer)
    return rubycall.call(recv, helpers.PACK, [fmt, kwargs], True)
