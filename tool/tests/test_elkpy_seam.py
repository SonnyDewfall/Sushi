"""`elkpy_seam`, the one place the tool reaches into elkpy, checked against the
elkpy that is installed (#214).

The tests of `close_controller`, `quiet_elkpy` and `Confirmations` use fakes
built to elkpy 1.3.0's shape, and stay green whatever elkpy does. These are
the ones that say when elkpy no longer has that shape: each reads the
installed elkpy itself, its objects or its source, and fails naming what
moved. They need elkpy, and skip without it, like every test that does; CI's
3.14 leg and the rig container install it and fail on any such skip.

A failure here is not a test to loosen. It means `elkpy_seam` was read
against another elkpy: read the new one's source, change the seam to fit it,
and add the version to `elkpy_seam.CHECKED`.
"""

from __future__ import annotations

import ast
import contextlib
import gc
import io
import socket
import weakref
from importlib import metadata, resources

import pytest

from sushi_rig import elkpy_seam, live


def _unused_address() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"


def _elkpy_sources() -> dict[str, ast.Module]:
    """Every module of the installed elkpy package's own top level, parsed."""
    pytest.importorskip("elkpy")
    package = resources.files("elkpy")
    return {
        entry.name.removesuffix(".py"): ast.parse(entry.read_text())
        for entry in package.iterdir()
        if entry.name.endswith(".py")
    }


def _real_controller():
    pytest.importorskip("elkpy")
    with contextlib.redirect_stdout(io.StringIO()):  # elkpy prints on connect
        return live.connect(_unused_address())


def test_the_installed_elkpy_is_one_the_seam_was_read_against():
    pytest.importorskip("elkpy")
    version = metadata.version("elkpy")
    assert version in elkpy_seam.CHECKED, (
        f"elkpy {version} is installed, and elkpy_seam was read against {elkpy_seam.CHECKED} only: "
        "read its source and fit the seam to it (see this file's docstring)")


def test_a_real_connection_has_everything_the_seam_reads():
    controller = _real_controller()
    try:
        assert elkpy_seam.missing(controller) == []
        found = elkpy_seam.notification_loop(controller)
        assert found is not None, "elkpy made no notification thread and loop for a synchronous caller"
        thread, loop = found
        assert thread.is_alive() and not loop.is_closed()
        assert controller.notifications._parent is controller
        assert isinstance(controller.notifications.tasks, list)
    finally:
        live.close_controller(controller)


def test_a_real_connection_closed_through_the_seam_is_gone_without_the_collector():
    """The cycle `disarm` breaks, against the real sub-controllers: if elkpy
    gains a back-reference the seam does not know, the controller outlives
    its last reference here."""
    controller = _real_controller()
    _, loop = elkpy_seam.notification_loop(controller)
    gc.collect()
    gc.disable()
    try:
        live.close_controller(controller)
        assert loop.is_closed()
        gone = weakref.ref(controller)
        del controller
        assert gone() is None, "something of elkpy's still points at a closed controller"
    finally:
        gc.enable()


def test_the_modules_that_call_print_are_exactly_the_ones_given_a_print():
    """A module that starts printing is not quietened; one that stops, or
    goes, would be named on stderr by `quiet_elkpy` at every start."""
    printing = {
        name for name, tree in _elkpy_sources().items()
        if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"
               for node in ast.walk(tree))
    }
    assert printing == set(elkpy_seam.PRINTING)


def test_every_module_given_a_print_takes_it():
    pytest.importorskip("elkpy")
    import importlib

    said = []
    for name in elkpy_seam.PRINTING:
        module = importlib.import_module(f"elkpy.{name}")
        before = module.__dict__.get("print", None)
        try:
            elkpy_seam.set_print(name, lambda *a, **k: said.append(a))
            exec("print('x')", module.__dict__)  # a call as the module's own code makes it
        finally:
            if before is None:
                module.__dict__.pop("print", None)
            else:
                module.print = before
    assert len(said) == len(elkpy_seam.PRINTING)


def test_elkpy_uses_its_pending_commands_by_store_get_and_pop_alone():
    """`live.Confirmations` stands in for `command_responses` and overrides
    exactly `[id] = ...`, `.get` and `.pop`. Any other use elkpy makes of it
    (a `.setdefault`, an `in`, iterating it) would pass `Confirmations` by."""
    uses = set()
    for name, tree in _elkpy_sources().items():
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Attribute) and node.attr == "command_responses"):
                continue
            parent = parents.get(node)
            if isinstance(parent, ast.AnnAssign) and parent.target is node:
                uses.add("made")
            elif isinstance(parent, ast.Subscript) and isinstance(parent.ctx, ast.Store):
                uses.add("store")
            elif isinstance(parent, ast.Attribute) and isinstance(parents.get(parent), ast.Call):
                uses.add(parent.attr)
            else:
                uses.add(f"{name}:{node.lineno}: {ast.unparse(parent)}")
    assert uses == {"made", "store", "get", "pop"}


def test_a_real_connection_keeps_its_pending_commands_where_the_seam_put_them():
    controller = _real_controller()
    try:
        assert isinstance(controller.command_responses, live.Confirmations)
    finally:
        live.close_controller(controller)


def test_the_seam_does_less_rather_than_raise_on_an_object_it_does_not_fit():
    class Bare:
        pass

    bare = Bare()
    assert elkpy_seam.missing(bare) == ["command_responses", "notifications"]
    assert elkpy_seam.notification_loop(bare) is None
    elkpy_seam.disarm(bare)
    bare.notifications = Bare()
    assert elkpy_seam.missing(bare) == ["command_responses"] + [
        f"notifications.{name}" for name in elkpy_seam.NOTIFICATION_ATTRIBUTES]
    assert elkpy_seam.notification_loop(bare) is None
