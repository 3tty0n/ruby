from rpython.rlib import rgil, rthread
from rpython.rlib.hoststubs import Envelope

from rpyyarv import boot
from rpyyarv.rlib import (dont_look_inside, unchecked_stack_start,
                          unchecked_stack_stop)


class _Promotion(object):
    _immutable_fields_ = ['active?']

    def __init__(self):
        self.active = False


promotion = _Promotion()


@dont_look_inside
def enter_callback():
    if not promotion.active:
        return 0
    acquired = not rgil.am_I_holding_the_GIL()
    if acquired:
        rgil.acquire_maybe_in_new_thread()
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


attached = Envelope(enter_callback, leave_callback)


@dont_look_inside
def _enter():
    rgil.acquire_maybe_in_new_thread()
    unchecked_stack_start()
    if boot.foreign_depth() == 0:
        boot.enter_foreign_depth()


@dont_look_inside
def _leave():
    if boot.leave_foreign_depth() == 0:
        unchecked_stack_stop()
    boot.release_thread_state()
    rthread.gc_thread_die()
    rgil.release()


install_enter = boot.thread_enter(_enter)
install_leave = boot.thread_leave(_leave)
install_acquire = boot.gil_acquire(rgil.acquire)
install_release = boot.gil_release(rgil.release)


def install():
    install_enter()
    install_leave()
    install_acquire()
    install_release()


@dont_look_inside
def activate():
    promotion.active = True
    boot.activate_thread_state()
    boot.activate_threads()
