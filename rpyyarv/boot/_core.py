"""FFI setup, VALUE types, and shim call plumbing (boot_shim.c)."""
from __future__ import absolute_import
import os
import sys

from rpython.rlib import jit
from rpython.rtyper.lltypesystem import lltype, rffi
from rpython.rlib.objectmodel import not_rpython
from rpython.rlib.rthread import ThreadLocalReference
from rpython.tool.sourcetools import func_with_new_name
from rpython.translator.tool.cbuild import ExternalCompilationInfo

from rpyyarv import host
from rpyyarv import host_effects
from rpyyarv import symbols
from rpyyarv.error import RubyException
from rpyyarv.rlib import gc_mark_state
from rpyyarv.value import Q_NIL


_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The host tree whose internal headers the shim compiles against.
_TOP = host.SRC
_BUILD = host.BUILD


def _arch_include_dir():
    base = os.path.join(_BUILD, '.ext', 'include')
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            cand = os.path.join(base, name)
            if os.path.exists(os.path.join(cand, 'ruby', 'config.h')):
                return cand
    raise RuntimeError(
        '%s not found. Build CRuby with --enable-shared first:\n'
        '    mkdir build && cd build\n'
        '    ../configure --enable-shared --disable-install-doc && make -j'
        % base)



# The arch name, not a path: fixed by the libruby this binary links against.
_ARCH = os.path.basename(_arch_include_dir())


def _libruby_name():
    for name in sorted(os.listdir(_BUILD)):
        for ext in ('.dylib', '.so'):
            if name.startswith('libruby.') and name.endswith(ext):
                if 'static' in name:
                    continue
                return name[len('lib'):-len(ext)]
    raise RuntimeError('no libruby shared library in %s' % _BUILD)


def _link_extra():
    flags = ['-Wl,-rpath,' + _BUILD]
    if sys.platform == 'darwin':
        # ld bakes in libruby's install prefix; `make relink` rewrites it after
        flags.append('-Wl,-headerpad_max_install_names')
    return flags


eci = ExternalCompilationInfo(
    includes=['ruby.h', 'boot_shim.h'],
    # _TOP and _BUILD carry shape.h and the generated id.h it pulls in.
    include_dirs=[os.path.join(_TOP, 'include'), _arch_include_dir(), _HERE,
                  _TOP, _BUILD],
    separate_module_files=[os.path.join(_HERE, 'boot_shim.c')],
    libraries=[_libruby_name()],
    library_dirs=[_BUILD],
    link_extra=_link_extra(),
)


# VALUE is uintptr_t. Only VALUEs cross this boundary
VALUE = rffi.UINTPTR_T
VALUEP = rffi.CArrayPtr(VALUE)
INTP = rffi.INTP
VOIDP = rffi.VOIDP


MARK_HOOK = lltype.Ptr(lltype.FuncType([], lltype.Void))


THREAD_HOOK = lltype.Ptr(lltype.FuncType([], lltype.Void))


CONST_HOOK = lltype.Ptr(lltype.FuncType([VALUE], lltype.Void))

METHOD_HOOK = lltype.Ptr(lltype.FuncType([VALUE, VALUE], lltype.Void))


BLOCK_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed, rffi.INT, VALUEP,
                                         VALUE, VALUE, VALUE, rffi.INT],
                                        VALUE))


# (self, mid, argc, argv, blockproc, kw, status, errval) -> result
TRAMP_HOOK = lltype.Ptr(lltype.FuncType(
    [VALUE, VALUE, VALUE, VALUE, rffi.INT, VALUEP, VALUE, rffi.INT, INTP,
     VALUEP], VALUE))


# Mirrors RPYYARV_MAX_ARGC; a splat can expand past 32 (fileutils passes 47).
MAX_ARGC = 256


# Calls compiled as unable to collect that are running now. A host GC
# inside one must not run RPython that can: boot_shim.c then holds its
# weak classes strongly, and so needs no purge.
nocollect = lltype.malloc(rffi.CArray(lltype.Signed), 1, flavor='raw',
                          zero=True, immortal=True)


def _marked_enter():
    nocollect[0] += 1
    return 0


def _marked_leave(token):
    nocollect[0] -= 1


def _unmarked_enter():
    # Compiled as unable to collect: a mark inside must not allocate.
    prev = gc_mark_state.may_allocate
    gc_mark_state.may_allocate = False
    nocollect[0] += 1
    return 1 if prev else 0


def _unmarked_leave(token):
    nocollect[0] -= 1
    gc_mark_state.may_allocate = token != 0


# CRuby's guards for a collecting entry, bound once (host_effects.org).
_bind_entry = host_effects.make_entry_binder(
    _marked_enter, _marked_leave, _unmarked_enter, _unmarked_leave)


def _ext(name, args, result, reenters=True, marks=None, releasegil=False,
         gc=True):
    # The flags name a host_effects class; reenters is the safe default:
    # an extern that re-enters Ruby can run the RPython GC under us, and a
    # forgotten annotation must not lie. gc=False: its C side allocates
    # nothing, so no host GC starts in it. A host GC marks this frame's
    # live VALUEs, which may sit in the jitframe, unless marks=False.
    # Most shim calls keep GIL to preserve CRuby/RPython lock ordering.
    effect = host_effects.classify(reenters, gc, marks)
    # Four classes only: marks qualifies a collecting, non-reentrant entry.
    assert not marks or (gc and not reenters), name
    random_effects, forces = host_effects.extern_flags(effect)
    fn = rffi.llexternal(name, args, result, compilation_info=eci,
                         releasegil=releasegil,
                         random_effects_on_gcobjs=random_effects,
                         forces_virtualizable=forces)
    entry = _bind_entry(fn, name, effect, raw=releasegil)
    if entry is fn:
        return fn
    return func_with_new_name(entry, name)


HANDLE_MARK_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed], lltype.Void))


FIBER_SAVE_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed], VOIDP))
FIBER_ARRIVE_HOOK = lltype.Ptr(lltype.FuncType(
    [lltype.Signed, lltype.Signed, lltype.Signed], VOIDP))


FIBER_BORN_HOOK = lltype.Ptr(lltype.FuncType(
    [lltype.Signed, lltype.Signed, lltype.Signed], lltype.Void))


FIBER_KEY_HOOK = lltype.Ptr(lltype.FuncType([lltype.Signed], lltype.Void))


rb_swap_errinfo = _ext('rpyyarv_swap_errinfo', [VALUE], VALUE)


def _v(n):
    return rffi.cast(VALUE, n)


# One cell per shim nesting level; CRuby can trampoline back in, so they nest.
SHIM_DEPTH = 64


class ActivatableThreadLocalReference(object):
    """TLS after activate(); a plain field until then."""
    _immutable_fields_ = ['_activated?']

    @not_rpython
    def __init__(self, Cls, initial=None, loop_invariant=False):
        assert isinstance(initial, Cls) or initial is None
        self._tls = ThreadLocalReference(Cls, loop_invariant=loop_invariant)
        self._main_value = initial
        self._activated = False

    def get(self):
        if self._activated:
            return self._tls.get()
        return self._main_value

    def set(self, value):
        if self._activated:
            self._tls.set(value)
        else:
            self._main_value = value

    def activate(self):
        if self._activated:
            return
        self._tls.set(self._main_value)
        self._activated = True


class _Nesting(object):
    def __init__(self):
        self.status = 0
        self.argv = 0
        self.foreign = 0
        self.status_pool = lltype.malloc(INTP.TO, SHIM_DEPTH, flavor='raw',
                                         zero=True)
        self.argv_pool = lltype.malloc(
            rffi.CArray(VALUE), SHIM_DEPTH * (MAX_ARGC + 1),
            flavor='raw', zero=True)


_nesting = _Nesting()
_nesting_tls = ActivatableThreadLocalReference(_Nesting, _nesting)


def activate_thread_state():
    _nesting_tls.activate()


def release_thread_state():
    nesting = _nesting_tls.get()
    if nesting is None or nesting is _nesting:
        return
    assert (nesting.status == 0 and nesting.argv == 0
            and nesting.foreign == 0)
    lltype.free(nesting.status_pool, flavor='raw')
    lltype.free(nesting.argv_pool, flavor='raw')
    _nesting_tls.set(None)


def _current_nesting():
    # Quasi-immutable until the first Ractor: a trace folds this to _nesting.
    if not _nesting_tls._activated:
        return _nesting
    return _thread_nesting()


# Per thread, fixed until the thread dies: a trace reads it once per loop.
@jit.loop_invariant
def _thread_nesting():
    nesting = _nesting_tls.get()
    if nesting is None:
        nesting = _Nesting()
        _nesting_tls.set(nesting)
    return nesting


def nesting_depth():
    """Protected calls in flight; equal depth means the same CRuby frame."""
    return _current_nesting().status


def set_nesting_depths(status, argv):
    nesting = _current_nesting()
    nesting.status = status
    nesting.argv = argv


def nesting_depths():
    nesting = _current_nesting()
    return nesting.status, nesting.argv


def foreign_depth():
    return _current_nesting().foreign


def set_foreign_depth(depth):
    _current_nesting().foreign = depth


def enter_foreign_depth():
    nesting = _current_nesting()
    nesting.foreign += 1


def leave_foreign_depth():
    nesting = _current_nesting()
    nesting.foreign -= 1
    return nesting.foreign


def _enter_status():
    """Status cell for one shim call; past SHIM_DEPTH, a fresh raw cell."""
    return _enter_status_at(_current_nesting())


def _enter_status_at(nesting):
    d = nesting.status
    nesting.status = d + 1
    if d >= SHIM_DEPTH:
        p = lltype.malloc(INTP.TO, 1, flavor='raw')
    else:
        p = rffi.ptradd(nesting.status_pool, d)
    p[0] = rffi.cast(rffi.INT, 0)
    return p


FOREIGN_TAG = -2


class ForeignJump(Exception):
    """A tag CRuby aimed past our frames; boot_shim re-issues it."""


def _leave_status_code(p):
    return _leave_status_code_at(_current_nesting(), p)


def _leave_status_code_at(nesting, p):
    d = nesting.status - 1
    nesting.status = d
    code = rffi.cast(lltype.Signed, p[0])
    if d >= SHIM_DEPTH:
        lltype.free(p, flavor='raw')
    return code


def _leave_status(p):
    return _leave_status_at(_current_nesting(), p)


def _leave_status_at(nesting, p):
    d = nesting.status - 1
    nesting.status = d
    failed = rffi.cast(lltype.Signed, p[0]) != 0
    if d >= SHIM_DEPTH:
        lltype.free(p, flavor='raw')
    return failed


def _enter_argv(n):
    """Copied to the machine stack before anything allocates, so unscanned."""
    return _enter_argv_at(_current_nesting(), n)


def _enter_argv_at(nesting, n):
    assert n <= MAX_ARGC
    d = nesting.argv
    nesting.argv = d + 1
    if d >= SHIM_DEPTH:
        return lltype.malloc(rffi.CArray(VALUE), n + 1, flavor='raw')
    return rffi.ptradd(nesting.argv_pool, d * (MAX_ARGC + 1))


def _leave_argv(p):
    _leave_argv_at(_current_nesting(), p)


def _leave_argv_at(nesting, p):
    d = nesting.argv - 1
    nesting.argv = d
    if d >= SHIM_DEPTH:
        lltype.free(p, flavor='raw')


class RubyError(Exception):
    # A call RPyYARV could not make; one that raised becomes a RubyException.
    def __init__(self, mid):
        self.mid = mid


def take_errinfo():
    """Hand the exception over; CRuby leaves ec->errinfo nil once caught."""
    return rffi.cast(lltype.Signed, rb_swap_errinfo(_v(Q_NIL)))


def _failed(name):
    raise RubyException(take_errinfo(), name)


def _failed_mid(mid):
    """Off the send path, where resolving the name costs a dict lookup."""
    _failed(symbols.name_of(mid))
