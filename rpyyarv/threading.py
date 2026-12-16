"""Lazy promotion to serialized RPython state for CRuby Ractors."""

from rpython.rlib import rgil, rthread

from rpyyarv.rlib import (dont_look_inside, unchecked_stack_start,
                          unchecked_stack_stop)


class _Promotion(object):
    """False until the first Ractor; the GIL is nobody's lock before then.
    Quasi-immutable: until then every guest frame runs on the main Ractor,
    and a trace may fold that fact (host.objects' class-ivar reads)."""
    _immutable_fields_ = ['active?']

    def __init__(self):
        self.active = False


promotion = _Promotion()


@dont_look_inside
def enter_callback():
    """Take RPython GIL only when C called us on a foreign thread."""
    # The GVL serializes us already; taking the GIL here inverts lock order.
    if not promotion.active:
        return 0
    acquired = not rgil.am_I_holding_the_GIL()
    if acquired:
        rgil.acquire_maybe_in_new_thread()
    from rpyyarv import boot
    if not boot.ractor_callback_p():
        return 1 if acquired else 0
    from rpyyarv import interp
    interp.disable_jit_for_ractor()
    return (1 if acquired else 0) | 2


@dont_look_inside
def leave_callback(state):
    if state & 2:
        from rpyyarv import interp
        interp.configure_jitparams()
    if state & 1:
        rgil.release()


@dont_look_inside
def _enter():
    rgil.acquire_maybe_in_new_thread()
    unchecked_stack_start()
    from rpyyarv import boot
    if boot.foreign_depth() == 0:
        boot.enter_foreign_depth()


@dont_look_inside
def _leave():
    from rpyyarv import boot
    if boot.leave_foreign_depth() == 0:
        unchecked_stack_stop()
    boot.release_thread_state()
    rthread.gc_thread_die()
    rgil.release()


@dont_look_inside
def _acquire_gil():
    rgil.acquire()


@dont_look_inside
def _release_gil():
    rgil.release()


def install():
    from rpyyarv import boot
    boot.set_thread_callbacks(_enter, _leave, _acquire_gil, _release_gil)


@dont_look_inside
def activate():
    """Permanently promote the runtime before the first Ractor starts."""
    from rpyyarv import boot
    promotion.active = True
    boot.activate_thread_state()
    boot.activate_threads()
