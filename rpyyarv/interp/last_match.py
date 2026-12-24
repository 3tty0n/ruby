from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import value
from rpyyarv.frame import NOT_PARKED
from rpyyarv.rlib import always_inline, specialize, unroll_safe


@unroll_safe
def _home_of(frame):
    while frame.defining_frame is not None:
        frame = frame.defining_frame
    return frame


@always_inline
@specialize.call_location()
def called_from(caller, run, *args):
    if caller is not None and caller.w_iseq.reads_match:
        return _keeping(_home_of(caller), run, *args)
    return run(*args)


@specialize.call_location()
def _keeping(home, run, *args):
    home.match = boot.last_match0()
    try:
        return run(*args)
    finally:
        boot.set_last_match(home.match)
        home.match = NOT_PARKED


@specialize.arg(0)
def at_home(run, iseq, frame, pc):
    home = _home_of(frame)
    if home.gc_pushed and home.match == NOT_PARKED:
        return run(iseq, frame, pc)
    outside = boot.last_match0()
    boot.set_last_match(value.Q_NIL if home.match == NOT_PARKED
                        else home.match)
    home.match = NOT_PARKED
    try:
        return run(iseq, frame, pc)
    finally:
        home.match = boot.last_match0()
        boot.set_last_match(outside)
