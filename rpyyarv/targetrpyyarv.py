"""RPython translation entry point: embedded CRuby compiles, RPyYARV runs.

--translation-taggedpointers at build time enables experimental immediate integers.
This helps recursive calls but currently slows arithmetic JIT loops.
"""

import os
import sys

# rpython puts only this dir on sys.path; add the repo root so `rpyyarv` imports resolve
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rpyyarv import boot
from rpyyarv import bootiseq
from rpyyarv import debug
from rpyyarv import delegation
from rpyyarv import interp
from rpyyarv import kernel
from rpyyarv import loader
from rpyyarv import symbols
from rpyyarv.objects.klass import w_object_class
from rpyyarv.options import configure_options
from rpyyarv.error import RPyYarvError
from rpyyarv.rlib import StackOverflow, check_stack_overflow


def load_file(path):
    iseqw = boot.compile_file(path)
    w_iseq = loader.load(bootiseq.load(iseqw), delegation.enabled())
    if delegation.enabled():
        delegation.check_stateless(w_iseq, path)
        boot.call0(iseqw, 'eval')
    return w_iseq


kernel.load_file = load_file
# Fixnums become W_SmallFixnum immediates (transparent.py)
TAGGED_INTS = True


def entry_point(argv):
    try:
        argv = configure_options(argv, None)
    except RPyYarvError, e:
        print '[rpyyarv] %s' % e.msg
        return 1
    if len(argv) < 2:
        print 'usage: %s [--jit PARAM=VALUE,...] [--debug CHANNELS] [--delegate[-direct] METHOD,...] [RUBY_OPTIONS] SCRIPT.rb' % argv[0]
        return 1

    iseqw, status = boot.boot(argv)
    if not iseqw:
        return status

    try:
        if delegation.enabled():
            delegation.init()
        w_iseq = loader.load(bootiseq.load(iseqw))
        w_object_class.set_const(symbols.intern('ARGV'),
                                 loader.load_argv(bootiseq.argv()))
        interp.run(w_iseq)
    except RPyYarvError, e:
        print '[rpyyarv] %s' % e.msg
        return 1
    except boot.RubyError, e:
        print '[rpyyarv] Ruby exception in %s' % e.mid
        return 1
    except StackOverflow:
        check_stack_overflow()
        print '[rpyyarv] stack level too deep (SystemStackError)'
        return 1

    return boot.cleanup(0)


def target(driver, args):
    driver.exe_name = 'rpyyarv-runtime-replacing'
    driver.config.translation.taggedpointers = TAGGED_INTS
    return entry_point, None


if __name__ == '__main__':
    import sys
    sys.exit(entry_point(sys.argv))
