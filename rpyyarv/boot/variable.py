"""variable.c: constants, ivars, cvars, gvars, aliasing."""
from __future__ import absolute_import

from rpyyarv.boot._shim import shim


const_get = shim('const_get', 'VALUE klass, ID id', 'VALUE',
                 'rb_const_get(klass, id)', protect='const_get')

# Qualified A::B: a hit on Object does not count (variable.c:3470).
const_get_from = shim('const_get_from', 'VALUE klass, ID id', 'VALUE', '''
    if (!RB_TYPE_P(klass, T_CLASS) && !RB_TYPE_P(klass, T_MODULE))
        rb_raise(rb_eTypeError, "%+"PRIsVALUE" is not a class/module", klass);
    return rb_const_get_from(klass, id);''', protect='const_get')

# rb_const_lookup: this class's own table, no ancestors, no Object.
const_at = shim('const_at', 'VALUE klass, ID id', 'VALUE', '''
    if (!rb_const_defined_at(klass, id)) return Qundef;
    return rb_const_get_at(klass, id);''', protect='const_at')

const_set = shim('const_set', 'VALUE klass, ID id, VALUE val', 'void',
                 'rb_const_set(klass, id, val)', protect='const_set')

ivar_get = shim('ivar_get', 'VALUE obj, ID id', 'VALUE',
                'rb_ivar_get(obj, id)', protect='instance_variable_get')

ivar_set = shim('ivar_set', 'VALUE obj, ID id, VALUE val', 'void',
                'rb_ivar_set(obj, id, val)', protect='instance_variable_set')

gvar_get = shim('gvar_get', 'str name', 'VALUE', 'rb_gv_get(name)',
                protect='gvar', fail_arg='name')

gvar_set = shim('gvar_set', 'str name, VALUE val', 'void',
                'rb_gv_set(name, val)', protect='gvar', fail_arg='name')

gvar_defined = shim('gvar_defined', 'str name', 'bool',
                    'RTEST(rb_rpyyarv_gvar_defined(rb_intern(name)))',
                    reenters=False)

# `alias $new $old` (vm.c m_core_set_variable_alias).
alias_variable = shim('alias_variable', 'VALUE sym1, VALUE sym2', 'void',
                      'rb_alias_variable(SYM2ID(sym1), SYM2ID(sym2))',
                      protect='alias')

cvar_get = shim('cvar_get', 'VALUE klass, ID id', 'VALUE',
                'rb_cvar_get(klass, id)', protect='class variable')

cvar_set = shim('cvar_set', 'VALUE klass, ID id, VALUE val', 'void',
                'rb_cvar_set(klass, id, val)', protect='class variable')

cvar_defined = shim('cvar_defined', 'VALUE klass, ID id', 'bool',
                    'rb_cvar_defined(klass, id)')

class_ivar_get = shim('class_ivar_get', 'VALUE obj, ID id', 'VALUE', '''
    if (SPECIAL_CONST_P(obj) ||
        !(RB_TYPE_P(obj, T_CLASS) || RB_TYPE_P(obj, T_MODULE)))
        return Qundef;
    return rb_attr_get(obj, id);''', reenters=False, gc=False)

ivar_defined = shim('ivar_defined', 'VALUE obj, ID id', 'bool',
                    'RTEST(rb_ivar_defined(obj, id))', reenters=False)
