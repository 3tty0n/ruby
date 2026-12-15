"""Facade: re-exports every rpyyarv.boot submodule as one flat namespace."""
from __future__ import absolute_import

from rpyyarv.boot._core import *
from rpyyarv.boot.object import *
from rpyyarv.boot.klass import *
from rpyyarv.boot.variable import *
from rpyyarv.boot.string import *
from rpyyarv.boot.array import *
from rpyyarv.boot.hash import *
from rpyyarv.boot.symbol import *
from rpyyarv.boot.regexp import *
from rpyyarv.boot.proc import *
from rpyyarv.boot.gc import *
from rpyyarv.boot.error import *
from rpyyarv.boot.numeric import *
from rpyyarv.boot.load import *
from rpyyarv.boot.vm import *

# A ruby2_keywords-forwarded Hash, tested on its header word: value.py's
# one-word test of what boot.proc's kw_hash_p shim tests in C.
from rpyyarv.value import is_kw_hash as kw_hash_p

from rpyyarv.boot._core import (_HERE, _TOP, _BUILD, _ARCH,
    _arch_include_dir, _libruby_name, _link_extra, _ext, _v, _Nesting,
    _nesting, _enter_status, _leave_status,
    _enter_argv, _leave_argv, _failed, _failed_mid)
from rpyyarv.boot.symbol import _intern_memo
from rpyyarv.boot.array import _ary_new_chunked
from rpyyarv.boot.vm import _Node, _uninstalled_dirs, _boot_argv
from rpyyarv.boot import _shim
from rpyyarv.boot import native

_shim.flush()
