"""Shared setup for every RPyYARV test.

Puts the repo root on sys.path (so `rpyyarv` imports as a package), undoes
the global state a test leaves behind, and hands out the pieces a test needs
from outside: captured output, arbitrary Ruby source compiled to an ISeq
dump, and the same source run on CRuby as an oracle.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_REPO = os.path.dirname(ROOT)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

import pytest

from rpyyarv import debug
from rpyyarv import interp
from rpyyarv import kernel
from rpyyarv import loader
from rpyyarv.objects import klass
from rpyyarv.objects.klass import VersionTag, W_Class, w_object_class

from rpyyarv.test import support


@pytest.fixture(autouse=True)
def _isolate():
    """A toplevel `def` or constant lands on the one Object, a reopened
    built-in class is shared too, and debug flags and global variables are
    global."""
    baseline = []
    for w_class in vars(klass).values():
        if isinstance(w_class, W_Class) and w_class.builtin:
            w_single = w_class.w_singleton
            baseline.append((w_class, w_class.methods.methods.copy(),
                             w_class.redefined, w_single,
                             w_single and w_single.methods.methods.copy()))
    baseline_consts = w_object_class.constants_w.copy()
    saved_kernel_write = kernel.write
    saved_load_file = kernel.load_file
    saved_debug_write = debug.write
    debug.reset()
    yield
    debug.reset()
    debug.write = saved_debug_write
    kernel.write = saved_kernel_write
    kernel.load_file = saved_load_file
    kernel.loaded_features.clear()
    for w_class, methods, redefined, w_single, single_methods in baseline:
        w_class.methods.methods = methods
        w_class.redefined = redefined
        w_class.w_singleton = w_single
        if w_single is not None:
            w_single.methods.methods = single_methods
            w_single.method_table_changed()
        w_class.method_table_changed()
    w_object_class.constants_w = baseline_consts
    w_object_class.const_version = VersionTag()
    interp.global_entries.clear()


class Output(object):
    """What the interpreter's builtins printed, while a test runs."""

    def __init__(self):
        self.chunks = []

    @property
    def text(self):
        return ''.join(self.chunks)


@pytest.fixture
def out():
    captured = Output()
    kernel.write = captured.chunks.append
    return captured


@pytest.fixture(scope='session')
def ruby():
    """This tree's ruby; only it emits instructions that match insns.py."""
    exe, env = support.ruby_exe()
    if exe is None:
        pytest.skip(env)
    return exe, env


@pytest.fixture(scope='session')
def compile_rb(ruby):
    """Compiles a .rb path to the ISeq dump text loader.load_dump() reads."""
    return lambda path: support.compile_rb(path, ruby)


@pytest.fixture(scope='session')
def compile_source(ruby):
    """Compiles arbitrary Ruby source to the same ISeq dump text."""
    return lambda source: support.compile_source(source, ruby)


@pytest.fixture
def load_rb(ruby):
    """Lets require_relative load a .rb through CRuby's compiler."""
    kernel.load_file = lambda path: loader.load_dump(
        support.compile_rb(path, ruby))


@pytest.fixture(scope='session')
def cruby_program(ruby):
    """Runs arbitrary Ruby source on CRuby and returns its stdout."""
    return lambda source: support.run_ruby(source, ruby)


@pytest.fixture
def ruby_program(ruby, out):
    """Runs Ruby source on RPyYARV -- source, CRuby's compiler, ISeq, us.

        def test_addition(ruby_program):
            assert ruby_program('puts 1 + 2') == '3\n'
    """
    def ruby_program(source):
        support.run_dump(support.compile_source(source, ruby))
        return out.text

    return ruby_program
