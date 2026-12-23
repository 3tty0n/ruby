from __future__ import absolute_import
import os

from rpython.rlib.objectmodel import not_rpython

from rpyyarv import symbols
from rpyyarv.boot import _core
from rpyyarv.boot._core import VALUE, MAX_ARGC, _HERE
from rpyyarv.host_stubs import HostStubs
from rpyyarv.value import FAILED


shim = HostStubs(
    extern=_core._ext, prefix='rpyyarv_', value=('VALUE', VALUE),
    words=('ID',), failed=('RPYYARV_FAILED', FAILED),
    labels={'mid': symbols.name_of}, protect='rpyyarv_protect_guest',
    swallow='protect_keeping_errinfo',
    drain='rpyyarv_maybe_flush_classes_gone();',
    open_call=_core.open_crossing, close_call=_core.close_crossing,
    limit=MAX_ARGC, refuse=_core._refuse, take_vector=_core._enter_argv,
    give_vector=_core._leave_argv, fail=_core._failed)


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
                      head + '\n'.join(shim.definitions))
