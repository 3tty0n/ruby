from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv.dispatch.core import *
from rpyyarv.dispatch.trampoline import *
from rpyyarv.dispatch.classes import *
from rpyyarv.dispatch.consts import *
from rpyyarv.dispatch.caches import *
from rpyyarv.dispatch.refine import *


def install():
    boot.set_const_hook(invalidate_consts)
    boot.set_method_hook(method_state_changed)
    boot.set_cvar_hook(cvar_state_changed)
    boot.set_classes_gone_hook(classes_gone)
