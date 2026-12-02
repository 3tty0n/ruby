"""The toplevel self: an ordinary Object, as in CRuby."""

from rpyyarv import classlib
from rpyyarv import symbols
from rpyyarv import kernel
from rpyyarv.objects.base import W_Root
from rpyyarv.objects.klass import (W_Class, w_array_class, w_class_class,
                                   w_enumerator_class, w_exception_class,
                                   w_false_class, w_file_class, w_float_class,
                                   w_frozen_core_class,
                                   w_hash_class,
                                   w_integer_class, w_math_module,
                                   w_module_class, w_nil_class,
                                   w_numeric_class, w_object_class,
                                   w_proc_class, w_process_module,
                                   w_range_class, w_regexp_class,
                                   w_standard_error_class,
                                   w_string_class, w_symbol_class,
                                   w_true_class)
from rpyyarv.objects import array as arraylib
from rpyyarv.objects import enumerator as enumeratorlib
from rpyyarv.objects import env as envlib
from rpyyarv.objects import exception as exceptionlib
from rpyyarv.objects import file as filelib
from rpyyarv.objects import float as floatlib
from rpyyarv.objects import hash as hashlib
from rpyyarv.objects import mathmodule
from rpyyarv.objects import numeric as numericlib
from rpyyarv.objects import processmodule
from rpyyarv.objects import proc as proclib
from rpyyarv.objects import range as rangelib
from rpyyarv.objects import regexp as regexplib
from rpyyarv.objects import string as stringlib
from rpyyarv.objects.transparent import w_nil

# CRuby gives main a singleton class with its own to_s, so a toplevel
# `def to_s` (which lands on Object) does not change how main prints.
w_main_class = W_Class('Object', w_object_class)


class W_Main(W_Root):
    def __init__(self):
        self.ivars_w = {}

    def getclass(self):
        return w_main_class

    def get_ivar(self, mid):
        return self.ivars_w.get(mid, w_nil)

    def set_ivar(self, mid, w_value):
        self.ivars_w[mid] = w_value

    # CRuby defines a toplevel `def` as a private method on Object, not on a
    # singleton class of main.
    def defines_private(self):
        return True

    def method_owner(self):
        return w_object_class

    def ruby_class(self):
        return w_object_class

    def to_s_str(self):
        return 'main'

    def repr(self):
        return 'main'


kernel.install(w_object_class)
kernel.install_to_s(w_main_class)
# CRuby defines these on the classes themselves, so a reopened Object must
# not reach them
for _w_class in (w_integer_class, w_float_class, w_nil_class, w_true_class,
                 w_false_class, w_string_class, w_symbol_class, w_hash_class,
                 w_range_class, w_regexp_class, w_module_class):
    kernel.install_to_s(_w_class)
# ponytail: Symbol's repr misses the quotes of names like :"a b"
for _w_class in (w_integer_class, w_float_class, w_nil_class, w_true_class,
                 w_false_class, w_symbol_class):
    kernel.install_inspect(_w_class)
kernel.install_identity_eq(w_symbol_class)
for _w_class in (w_object_class, w_nil_class, w_true_class, w_false_class):
    kernel.install_case_equal(_w_class)
kernel.install_case_equal(w_symbol_class, kernel.W_Equal)
for _w_class in (w_range_class, w_regexp_class):
    kernel.install_case_equal(_w_class, kernel.W_CaseEqualNotYet)
kernel.install_identity_eq(w_module_class)
classlib.install(w_class_class)
classlib.install_module(w_module_class)
classlib.install_object(w_object_class)
classlib.install_frozen_core(w_frozen_core_class)
stringlib.install(w_string_class)
arraylib.install(w_array_class)
hashlib.install(w_hash_class)
rangelib.install(w_range_class)
proclib.install(w_proc_class)
proclib.install_constructors(w_object_class, ['lambda', 'proc'])
proclib.install_constructors(w_frozen_core_class, ['lambda'])
regexplib.install(w_regexp_class)
enumeratorlib.install(w_enumerator_class)
numericlib.install(w_numeric_class)
numericlib.install_integer(w_integer_class)
floatlib.install(w_float_class)
numericlib.install_operators(w_integer_class)
numericlib.install_operators(w_float_class)
mathmodule.install(w_math_module)
processmodule.install(w_process_module)
filelib.install(w_file_class)
exceptionlib.install(w_exception_class)
exceptionlib.install_raise(w_object_class)
envlib.install()

for _w_class in (w_object_class, w_class_class, w_numeric_class,
                 w_integer_class, w_float_class, w_string_class,
                 w_symbol_class, w_array_class, w_hash_class, w_range_class,
                 w_enumerator_class, w_regexp_class, w_nil_class,
                 w_true_class, w_false_class, w_module_class, w_math_module,
                 w_proc_class, w_process_module, w_file_class,
                 w_exception_class, w_standard_error_class):
    w_object_class.set_const(symbols.intern(_w_class.name), _w_class)
w_object_class.set_const(symbols.intern('RUBY_ENGINE'),
                         stringlib.W_String('ruby', frozen=True))

w_main = W_Main()
