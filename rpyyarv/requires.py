import os

from rpyyarv import boot
from rpyyarv import bootiseq
from rpyyarv import debug
from rpyyarv import gcroots
from rpyyarv import interp
from rpyyarv import loader
from rpyyarv import prelude
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import RubyException
from rpyyarv.frame import Frame

COMPILE_FILE = 'compile_file'
COMPILE_FILE_MID = symbols.intern(COMPILE_FILE)
FOREIGN_REQUIRE_ENV = 'RPYYARV_FOREIGN_REQUIRE'
CRUBY_REQUIRE = symbols.intern('__rpyyarv_cruby_require__')

OVERRIDE = """module Kernel
  alias_method :__rpyyarv_cruby_require__, :require
  alias_method :__rpyyarv_require__, :require
  def require(feature)
    __rpyyarv_require__(feature)
  end
  private :require
  # Kernel#require is a module_function, so the singleton copy needs the same
  # body: bundled_gems.rb:60 sends every require through ::Kernel's.
  def self.require(feature)
    __rpyyarv_require__(feature)
  end
end
"""


class _Files(object):
    def __init__(self):
        self.stack = []
        self.delegated = []


files = _Files()


class _Hook(rubycall.RequireHook):
    def handle(self, mid, arg):
        if os.environ.get(FOREIGN_REQUIRE_ENV) == '1':
            return rubycall.NOT_HANDLED
        if value.is_immediate(arg) or not boot.is_string(arg):
            return rubycall.NOT_HANDLED
        return _require(mid, arg)

    def from_cruby(self, arg):
        v = self.handle(rubycall.REQUIRE, arg)
        if v != rubycall.NOT_HANDLED:
            return v
        return _delegate(arg)


def install(main_path):
    if os.environ.get('RPYYARV_NO_REQUIRE') == '1':
        return
    spec = os.environ.get('RPYYARV_DELEGATE_FILES')
    if spec is not None and spec != '':
        files.delegated = spec.split(',')
    files.stack.append(main_path)
    rubycall.hooks.require = _Hook()
    prelude.run(OVERRIDE)


def _require(mid, arg):
    fname = arg
    if mid == rubycall.REQUIRE_RELATIVE:
        base = _current_dir()
        if base == '':
            return rubycall.NOT_HANDLED
        candidate = os.path.join(base, boot.str_of(arg))
        if not os.path.exists(candidate) and \
                not os.path.exists(candidate + '.rb'):
            return rubycall.NOT_HANDLED
        fname = boot.absolute_path(arg, boot.str_new(base))
    gcroots.hold(fname)
    try:
        return _load(fname)
    finally:
        gcroots.release(fname)


def _load(fname):
    ticket = boot.require_begin(fname)
    if boot.is_false(ticket):
        return value.Q_FALSE
    if not boot.is_nil(ticket):
        gcroots.hold(ticket)
        loaded = False
        try:
            loaded = _load_rb(boot.ary_entry(ticket, 0))
        finally:
            try:
                boot.require_end(ticket, int(loaded))
            finally:
                gcroots.release(ticket)
        if loaded:
            return value.Q_TRUE
    return _delegate(fname)


def _load_rb(path):
    name = boot.str_of(path)
    i = 0
    while i < len(files.delegated):
        if files.delegated[i] in name:
            return _decline(name, 0, 0, 'RPYYARV_DELEGATE_FILES names it')
        i += 1

    mark = gcroots.consts_mark()
    try:
        result = _compile(path)
    except RubyException:
        gcroots.consts_rollback(mark)
        return _decline(name, 0, 0,
                        'the embedded CRuby would not compile it')
    if len(result.reasons) > 0:
        gcroots.consts_rollback(mark)
        return _decline(name, result.total, result.supported,
                        result.reasons[0])

    debug.note_load(name, 'start')
    files.stack.append(name)
    try:
        interp.execute(result.w_iseq, Frame(result.w_iseq, boot.top_self()))
    finally:
        files.stack.pop()
    debug.count_native()
    debug.record_file(name, result.total, result.supported, '')
    debug.note_load(name, 'done')
    return True


def _decline(name, total, supported, reason):
    debug.record_file(name, total, supported, reason)
    debug.note_load(name, 'cruby')
    return False


def _compile(path):
    rubyvm = boot.const_get(value.core_class(value.C_OBJECT),
                            boot.intern('RubyVM'))
    iseq_class = boot.const_get(rubyvm, boot.intern('InstructionSequence'))
    iseqw = boot.funcallv(iseq_class, boot.intern(COMPILE_FILE), [path],
                          COMPILE_FILE_MID)
    gcroots.hold(iseqw)
    try:
        return loader.load(bootiseq.load(iseqw))
    finally:
        gcroots.release(iseqw)


def _delegate(fname):
    debug.count_foreign(rubycall.REQUIRE)
    return boot.funcallv(boot.top_self(), rubycall.rid(CRUBY_REQUIRE),
                         [fname], CRUBY_REQUIRE)


def _current_dir():
    path = rubycall.relative.path
    rubycall.relative.path = ''
    if path == '':
        return ''
    at = path.rfind('/')
    if at < 0:
        return ''
    assert at >= 0
    return path[:at]
