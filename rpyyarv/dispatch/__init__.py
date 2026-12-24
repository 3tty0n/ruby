from __future__ import absolute_import

from rpyyarv import boot
from rpyyarv import threading
from rpyyarv.dispatch.core import *
from rpyyarv.dispatch.trampoline import *
from rpyyarv.dispatch.classes import *
from rpyyarv.dispatch.consts import *
from rpyyarv.dispatch.caches import *
from rpyyarv.dispatch.refine import *


install_constant_changed = boot.constant_changed(invalidate_consts)
install_method_changed = boot.method_changed(method_state_changed)
install_cvar_changed = boot.cvar_changed(cvar_state_changed)
install_classes_gone = boot.classes_gone(classes_gone, threading.attached)


def install():
    install_constant_changed()
    install_method_changed()
    install_cvar_changed()
    install_classes_gone()
