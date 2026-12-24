from __future__ import absolute_import
import os

from rpython.rlib.hoststubs import HostStubs
from rpython.rlib.objectmodel import not_rpython

from rpyyarv import symbols
from rpyyarv.boot import _core
from rpyyarv.boot._core import MAX_ARGC, _HERE
from rpyyarv.value import FAILED


_stubs = HostStubs(
    _core.functions, prefix='rpyyarv_', failed=FAILED,
    protect='rpyyarv_protect_guest', fail=_core._failed,
    swallow='protect_keeping_errinfo', words=('ID',),
    labels={'mid': symbols.name_of},
    drain='rpyyarv_maybe_flush_classes_gone();',
    open_call=_core.open_crossing, close_call=_core.close_crossing,
    limit=MAX_ARGC, on_c_stack=True, refuse=_core._refuse,
    take_vector=_core._enter_argv, give_vector=_core._leave_argv,
    alone='without_guest')


@not_rpython
def shim(name, sig, ret, body=None, reenters=True, gc=True, **options):
    return _stubs(name, sig, ret, body, random_effects_on_gcobjs=reenters,
                  host_collects=reenters or gc, **options)


@not_rpython
def callback(name, sig='', ret='void', reenters=True, gc=True, **options):
    return _stubs.callback(name, sig, ret, random_effects_on_gcobjs=reenters,
                           host_collects=reenters or gc, **options)


def _write_if_changed(path, text):
    if os.path.exists(path):
        with open(path) as f:
            if f.read() == text:
                return
    with open(path, 'w') as f:
        f.write(text)


@not_rpython
def flush():
    head = '/* GENERATED from shim() in boot/ -- DO NOT EDIT. */\n'
    _write_if_changed(os.path.join(_HERE, 'boot_gen.h'),
                      head + '\n'.join(_core.prototypes) + '\n')
    _write_if_changed(os.path.join(_HERE, 'boot_gen.inc'),
                      head + '\n'.join(_core.definitions))
