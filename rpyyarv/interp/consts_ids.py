"""Interned method-id symbols, in original interning order."""
from __future__ import absolute_import

import os

from rpyyarv import block as block_mod
from rpyyarv import boot
from rpyyarv import debug
from rpyyarv import dispatch
from rpyyarv import gcroots
from rpyyarv import helpers
from rpyyarv import insns
from rpyyarv import optable
from rpyyarv import rubycall
from rpyyarv import symbols
from rpyyarv import value
from rpyyarv.error import RPyYarvError, RubyException, UnsupportedOperation
from rpyyarv.frame import (Frame, PENDING_BREAK, PENDING_NEXT, PENDING_NONE,
                   PENDING_RAISE, PENDING_RETRY, PENDING_RETURN)
from rpyyarv.iseq import (CATCH_ENSURE, CATCH_RESCUE, CATCH_RETRY,
                          NO_BLOCK_ISEQ, W_CallInfo)
from rpyyarv.rlib import (JitDriver, StackOverflow, always_inline, check_stack_overflow,
                  dont_look_inside, on_foreign_stack, promote, set_user_param,
                  unchecked_stack_start, unchecked_stack_stop, unroll_safe)

TO_S = symbols.intern('to_s')


DUP = symbols.intern('dup')


BANG = symbols.intern('!')


EVAL = symbols.intern('eval')


# The empty leading segment the loader puts in a `::Foo` constant path.
ROOT_CBASE = symbols.intern('')


NEW = symbols.intern('new')


INITIALIZE = symbols.intern('initialize')


BINDING = symbols.intern('binding')
BLOCK_GIVEN = symbols.intern('block_given?')


DIR_UNDERSCORE = symbols.intern('__dir__')


BACKTRACE_PRIM = symbols.intern('__rpyyarv_backtrace__')


ARRAY_LENGTH_PRIM = symbols.intern('__rpyyarv_array_length__')
ARRAY_ENTRY_PRIM = symbols.intern('__rpyyarv_array_entry__')
BSEARCH_SIGN_PRIM = symbols.intern('__rpyyarv_bsearch_sign__')

HASH_PAIRS_PRIM = symbols.intern('__rpyyarv_hash_pairs__')


PAIR_YIELD_PRIM = symbols.intern('__rpyyarv_pair_yield__')


BLOCK_ONLY_PRIM = symbols.intern('__rpyyarv_block_only__')


BLOCK_EACH_ONLY_PRIM = symbols.intern('__rpyyarv_block_each_only__')


REQUIRE_PRIM = symbols.intern('__rpyyarv_require__')


R1_STATS_PRIM = symbols.intern('__rpyyarv_r1_stats__')


R1_COLLECT_PRIM = symbols.intern('__rpyyarv_r1_collect__')


METHOD_UNDERSCORE = symbols.intern('__method__')


CALLEE_UNDERSCORE = symbols.intern('__callee__')


ITSELF = symbols.intern('itself')


REVERSE_EACH = symbols.intern('reverse_each')


EACH_SLICE = symbols.intern('each_slice')


EACH_WITH_INDEX = symbols.intern('each_with_index')


STEP = symbols.intern('step')


PARAMETERS = symbols.intern('parameters')


OWNER = symbols.intern('owner')
SOURCE_LOCATION = symbols.intern('source_location')


INDEX = symbols.intern('index')


SUCC = symbols.intern('succ')


BUFFER = symbols.intern('buffer')


UNPACK1 = symbols.intern('unpack1')


OFFSET = symbols.intern('offset')


ATTR_READER = symbols.intern('attr_reader')


ATTR_WRITER = symbols.intern('attr_writer')


ATTR_ACCESSOR = symbols.intern('attr_accessor')


DEFINE_METHOD = symbols.intern('define_method')
DEFINE_SINGLETON_METHOD = symbols.intern('define_singleton_method')


SEND = symbols.intern('send')


SEND2 = symbols.intern('__send__')


PUBLIC_SEND = symbols.intern('public_send')


TO_SYM = symbols.intern('to_sym')


TO_A = symbols.intern('to_a')


NEGATIVE_P = symbols.intern('negative?')


FIRST = symbols.intern('first')


LAST = symbols.intern('last')


TO_I = symbols.intern('to_i')


TO_INT = symbols.intern('to_int')


ABS = symbols.intern('abs')


ORD = symbols.intern('ord')


# opt_regexpmatch2 falls through to this send; CRuby sets $~ there.
MATCH = symbols.intern('=~')


COMPILE = symbols.intern('compile')


METHOD_MISSING = symbols.intern('method_missing')


RUBY2_KEYWORDS = symbols.intern('ruby2_keywords')


# alias/undef compile to a send of one of these (vm.c); registry must see.
CORE_ALIAS = symbols.intern('core#set_method_alias')


CORE_UNDEF = symbols.intern('core#undef_method')


CORE_GVAR_ALIAS = symbols.intern('core#set_variable_alias')


# Literal keywords beside a **, and bare super forwarding (vm.c:4261).
HASH_MERGE_PTR = symbols.intern('core#hash_merge_ptr')


HASH_MERGE_KWD = symbols.intern('core#hash_merge_kwd')


# 4.1's owned-Hash merges (f01bf185f6); plain sends like the two above.
HASH_MERGE_BANG_PTR = symbols.intern('core#hash_merge_bang_ptr')


HASH_MERGE_BANG_KWD = symbols.intern('core#hash_merge_bang_kwd')


HASH_COERCE = symbols.intern('core#hash_coerce')


MODULE_FUNCTION = symbols.intern('module_function')


PRIVATE_CLASS_METHOD = symbols.intern('private_class_method')


PRIVATE = symbols.intern('private')


PUBLIC = symbols.intern('public')


PROTECTED = symbols.intern('protected')


DEFINE = symbols.intern('define')


REMOVE_METHOD = symbols.intern('remove_method')


UNDEF_METHOD = symbols.intern('undef_method')


ALIAS_METHOD = symbols.intern('alias_method')


INSTANCE_EVAL = symbols.intern('instance_eval')


INSTANCE_EXEC = symbols.intern('instance_exec')


CLASS_EVAL = symbols.intern('class_eval')


MODULE_EVAL = symbols.intern('module_eval')


CORE_LAMBDA = symbols.intern('lambda')


KERNEL_PROC = symbols.intern('proc')
LOCAL_VARIABLE_SET = symbols.intern('local_variable_set')


ENC_FIND = symbols.intern('find')


# CGI is absent at install(); const_at's version-keyed cache is memo enough.
CGI_CONST = symbols.intern('CGI')


TO_PROC = symbols.intern('to_proc')


CALL = symbols.intern('call')


YIELD = symbols.intern('yield')


AREF = symbols.intern('[]')


EQQ_ = symbols.intern('===')


SLICE = symbols.intern('slice')


ARITY = symbols.intern('arity')


LAMBDA_P = symbols.intern('lambda?')


EQQ = symbols.intern('===')


USING = symbols.intern('using')
REFINE = symbols.intern('refine')
# What rb_vm_cref() tells these C methods is the scope's refinements.
METHOD_M = symbols.intern('method')
PUBLIC_METHOD = symbols.intern('public_method')
SINGLETON_METHOD = symbols.intern('singleton_method')
INSTANCE_METHOD = symbols.intern('instance_method')
PUBLIC_INSTANCE_METHOD = symbols.intern('public_instance_method')
RESPOND_TO = symbols.intern('respond_to?')
USED_MODULES = symbols.intern('used_modules')
USED_REFINEMENTS = symbols.intern('used_refinements')
