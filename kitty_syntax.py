"""Python keywords that Scratch has no block for, rewritten as code that Kitty can build.

comp.py runs Keywords on every file before anything else reads it, then connect() on each once it has read them all.

    None            becomes the text "None"
    is, is not      become == and !=
    del items[0]    becomes items.pop(0)
    async def       becomes a script that a message starts, and calling it sends the message
    yield           stays. comp.py splits the function at each one
    for x in gen()  becomes a loop that asks the generator for one value at a time

Names and calls that start with a dot are Kitty's own. No script can write them.
"""

from __future__ import annotations

import ast
import copy

NOTHING = "None"  # what None is in Scratch

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_SCOPES = (*_FUNCTIONS, ast.ClassDef, ast.Lambda)
_BLOCKS = {"block", "number", "boolean"}
# The bitwise operators.
BIT_SIGNS = {ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>"}
_TESTING = {"wait_until", "repeat_until", "while_"}  # kitty blocks whose one input is a test
LOOP_BLOCKS = {"repeat", "forever", "repeat_until", "while_", "for_each"}  # used with `with`
_SPRITES = {"sprite", "stage"}


class Problem(Exception):
    """Code that cannot be compiled, and the place it is at."""

    def __init__(self, node, message):
        super().__init__(message)
        self.line = getattr(node, "lineno", "?")


class Same(ast.Eq):
    """is. The same as ==, but two lists with the same items are still two lists."""


class NotSame(ast.NotEq):
    """is not."""


# ------------------------------------------------------------------ small helpers

def _at(node, source):
    return ast.fix_missing_locations(ast.copy_location(node, source))


def _name(ident, source, store=False):
    return _at(ast.Name(id=ident, ctx=ast.Store() if store else ast.Load()), source)


def _const(value, source):
    return _at(ast.Constant(value=value), source)


def _assign(target, value, source):
    if isinstance(target, str):
        target = _name(target, source, True)
    return _at(ast.Assign(targets=[target], value=value), source)


def _call(name, args, source, gens=()):
    """A call of one of Kitty's own dotted names. gens names the generators that it can run."""
    call = _at(ast.Call(func=_name(name, source), args=args, keywords=[]), source)
    if gens:
        call.kitty_gens = tuple(gens)
    return call


def _expr(value, source):
    return _at(ast.Expr(value=value), source)


def _when(name, value, body, source):
    """if name == value: body"""
    test = ast.Compare(left=_name(name, source), ops=[ast.Eq()], comparators=[_const(value, source)])
    return _at(ast.If(test=_at(test, source), body=body, orelse=[]), source)


def own_nodes(nodes):
    """Every node of these statements, without looking inside nested functions."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _decorators(fn):
    found = set()
    for item in getattr(fn, "decorator_list", ()):
        node = item.func if isinstance(item, ast.Call) else item
        found.add(getattr(node, "attr", getattr(node, "id", None)))
    return found


def yields(fn):
    """The function is a generator."""
    return isinstance(fn, ast.FunctionDef) and any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in own_nodes(fn.body))


def _blocks(stmt):
    """The statement lists inside a statement, as (owner, field) pairs."""
    if isinstance(stmt, _SCOPES):
        return []
    found = [(stmt, field) for field in ("body", "orelse", "finalbody") if isinstance(getattr(stmt, field, None), list)]
    return found + [(handler, "body") for handler in getattr(stmt, "handlers", ())]


def _is_loop(stmt):
    if isinstance(stmt, (ast.For, ast.While)):
        return True
    if not isinstance(stmt, ast.With):
        return False
    func = getattr(stmt.items[0].context_expr, "func", None)
    return getattr(func, "attr", getattr(func, "id", None)) in LOOP_BLOCKS


def _breaks(stmts):
    """A break in these statements leaves the loop that they are the body of."""
    for stmt in stmts:
        if isinstance(stmt, ast.Break):
            return True
        if not _is_loop(stmt) and any(_breaks(getattr(owner, field)) for owner, field in _blocks(stmt)):
            return True
    return False


def _ends(stmts):
    """Nothing after these statements can run."""
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, ast.If):
        return _ends(last.body) and _ends(last.orelse)
    return isinstance(last, (ast.Return, ast.Raise))


def _is_condition(node):
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)) and _is_condition(node.left) and _is_condition(node.right)
    if isinstance(node, ast.IfExp):
        return _is_condition(node.body) and _is_condition(node.orelse)
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.Not)
    return isinstance(node, (ast.Compare, ast.BoolOp)) or (isinstance(node, ast.Constant) and isinstance(node.value, bool))


def _tested(node):
    """A test, where bits count as true unless they are all 0: if flags & 4 is if (flags & 4) != 0."""
    if isinstance(node, ast.BoolOp):
        node.values = [_tested(value) for value in node.values]
    elif isinstance(node, ast.IfExp):
        node.body, node.orelse = _tested(node.body), _tested(node.orelse)
    elif isinstance(node, ast.BinOp) and type(node.op) in BIT_SIGNS or isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        if not _is_condition(node):
            return _at(ast.Compare(left=node, ops=[ast.NotEq()], comparators=[_const(0, node)]), node)
    return node


# ------------------------------------------------------------------ one file at a time

class Keywords(ast.NodeTransformer):
    """None, is, del, async, and await, bits as a test, and the rules for where yield can go."""

    def __init__(self):
        self.around = []  # the functions and classes this code is inside

    def visit_Constant(self, node):
        return _const(NOTHING, node) if node.value is None else node

    def visit_Compare(self, node):
        self.generic_visit(node)
        node.ops = [Same() if isinstance(op, ast.Is) else NotSame() if isinstance(op, ast.IsNot) else op for op in node.ops]
        return node

    def _visit_test(self, node):
        self.generic_visit(node)
        node.test = _tested(node.test)
        return node

    visit_If = visit_While = visit_IfExp = visit_Assert = _visit_test

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not):
            node.operand = _tested(node.operand)
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in _TESTING and isinstance(node.func.value, ast.Name) and len(node.args) == 1:
            node.args = [_tested(node.args[0])]
        return node

    def visit_Delete(self, node):
        self.generic_visit(node)
        out = []
        waiting = list(node.targets)
        while waiting:
            target = waiting.pop(0)
            if isinstance(target, (ast.Tuple, ast.List)):
                waiting[:0] = target.elts
                continue
            if isinstance(target, ast.Subscript):
                call = ast.Call(func=ast.Attribute(value=target.value, attr="pop", ctx=ast.Load()), args=[target.slice], keywords=[])
                call.kitty_del = True
            else:
                target.ctx = ast.Load()
                call = _call(".forget", [target], node)
            out.append(_expr(call, node))
        return out

    # -- functions

    def visit_ClassDef(self, node):
        self.around.append(node)
        self.generic_visit(node)
        self.around.pop()
        return node

    def visit_FunctionDef(self, node):
        decorators = _decorators(node)
        if "ignore" in decorators:
            return node  # Python-only code
        inside = any(isinstance(item, _FUNCTIONS) and not _decorators(item) & _SPRITES for item in self.around)
        self.around.append(node)
        self.generic_visit(node)
        self.around.pop()
        if isinstance(node, ast.AsyncFunctionDef):
            node = self._async(node, inside)
        elif yields(node):
            self._generator(node, inside)
            return node
        hat = bool(_decorators(node)) and not _decorators(node) & (_BLOCKS | _SPRITES)
        node.body = self._bare_returns(node.body, hat)
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def _bare_returns(self, stmts, hat):
        """return on its own gives None. In an event script it stops the script."""
        out = []
        for stmt in stmts:
            for owner, field in _blocks(stmt):
                setattr(owner, field, self._bare_returns(getattr(owner, field), hat))
            if isinstance(stmt, ast.Return) and stmt.value is None:
                if hat:
                    stop = ast.Attribute(value=_name("kitty", stmt), attr="stop", ctx=ast.Load())
                    out.append(_expr(ast.Call(func=stop, args=[_const("this script", stmt)], keywords=[]), stmt))
                    out[-1].kitty_leave = True
                    return out
                stmt.value = _const(NOTHING, stmt)
                stmt.kitty_bare = True
            out.append(stmt)
        return out

    def _async(self, node, inside):
        """async def jump(): a script that starts when it receives "jump"."""
        if yields(ast.FunctionDef(name=node.name, args=node.args, body=node.body, decorator_list=[])):
            raise Problem(node, "an async function cannot use yield. Write def without async")
        fn = ast.FunctionDef(**{field: getattr(node, field) for field in node._fields if hasattr(node, field)})
        ast.copy_location(fn, node)
        if fn.decorator_list:
            return fn  # an event script or a custom block. async only lets it use await
        if inside:
            raise Problem(node, "define an async function at the top of the file, or in a sprite class")
        for item in own_nodes(fn.body):
            if isinstance(item, ast.Return) and item.value is not None:
                raise Problem(item, "an async function does not give back a value. Put the answer in a variable")
        args = fn.args
        if args.vararg or args.kwarg or args.posonlyargs:
            raise Problem(node, "an async function takes plain parameters")
        method = bool(self.around) and isinstance(self.around[-1], ast.ClassDef)
        kept = args.args[:1] if method else []
        named = args.args[len(kept):]
        defaults = [None] * (len(args.args) - len(args.defaults)) + list(args.defaults)
        pairs = [*zip(named, defaults[len(kept):]), *zip(args.kwonlyargs, args.kw_defaults)]
        fn.kitty_async = fn.name
        fn.kitty_params = []
        copies = []
        for index, (arg, default) in enumerate(pairs):
            condition = getattr(arg.annotation, "id", None) == "bool" or (
                isinstance(default, ast.Constant) and isinstance(default.value, bool))
            fn.kitty_params.append((arg.arg, default, condition))
            parts = [_const(fn.name, arg), _const(index, arg), _const(condition, arg), *([default] if default is not None else [])]
            copies.append(_assign(arg.arg, _call(".arg", parts, arg), arg))
        fn.args = ast.arguments(posonlyargs=[], args=kept, vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
        fn.body = [*copies, *fn.body]
        receive = ast.Attribute(value=_name("kitty", node), attr="when_receive", ctx=ast.Load())
        fn.decorator_list = [_at(ast.Call(func=receive, args=[_const(fn.name, node)], keywords=[]), node)]
        return fn

    def visit_Await(self, node):
        self.generic_visit(node)
        call = node.value
        if not isinstance(call, ast.Call):
            raise Problem(node, "await takes a call, as in await jump()")
        call.kitty_wait = True
        if isinstance(call.func, ast.Attribute) and call.func.attr == "broadcast":
            call.func.attr = "broadcast_and_wait"
        elif isinstance(call.func, ast.Name) and call.func.id == "broadcast":
            call.func = _at(ast.Attribute(value=_name("kitty", node), attr="broadcast_and_wait", ctx=ast.Load()), node)
        return call

    def visit_AsyncFor(self, node):
        raise Problem(node, "write for without async")

    def visit_AsyncWith(self, node):
        raise Problem(node, "write with without async")

    def visit_comprehension(self, node):
        if node.is_async:
            raise Problem(node.target, "write for without async")
        self.generic_visit(node)
        node.ifs = [_tested(test) for test in node.ifs]
        return node

    # -- yield

    def _generator(self, fn, inside):
        if fn.decorator_list:
            hat = not _decorators(fn) & (_BLOCKS | _SPRITES)
            raise Problem(fn, "an event script cannot yield. Put yield in a function of its own" if hat else "a function with yield takes no decorator")
        if inside:
            raise Problem(fn, "define a function with yield at the top of the file, or in a sprite class")
        if fn.args.vararg or fn.args.kwarg:
            raise Problem(fn, "a function with yield takes plain parameters")
        for node in own_nodes(fn.body):
            if isinstance(node, ast.Return) and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value == NOTHING):
                    raise Problem(node, "a function with yield hands out its values with yield. Write return on its own")
                node.value = None
        fn.kitty_yields = True

    def visit_Expr(self, node):
        if isinstance(node.value, (ast.Yield, ast.YieldFrom)):
            if not any(isinstance(item, _FUNCTIONS) for item in self.around):
                raise Problem(node, "yield belongs in a function")
            node.value.value = self.visit(node.value.value) if node.value.value is not None else _const(NOTHING, node)
            return node
        return self.generic_visit(node)

    def visit_Yield(self, node):
        raise Problem(node, "yield only hands a value out. Write it on a line of its own")

    visit_YieldFrom = visit_Yield


# ------------------------------------------------------------------ generators

def generator_methods(tree):
    """The methods with yield in this file's sprite classes, and how many values each hands out at a time."""
    return {
        fn.name: max(_widths(fn), default=1)
        for stmt in tree.body if isinstance(stmt, ast.ClassDef)
        for fn in stmt.body if hasattr(fn, "kitty_yields")
    }


def class_family(tree):
    """The names in this file of the classes that inherit from another class of the program, or that one inherits from."""
    found = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            bases = {base.id for base in stmt.bases if isinstance(base, ast.Name)} - {"Sprite", "Stage"}
            found |= bases | ({stmt.name} if bases else set())
    return found


def connect(tree, methods, family):
    """Turn every loop over a generator into steps.

    methods holds the generators of every file's classes, and family the classes that share code with another.
    """
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            if methods:
                stmt.body = _Flow(stmt.body, "self", methods, stmt.name in family).rewrite()
        elif isinstance(stmt, ast.FunctionDef) and _decorators(stmt) & _SPRITES:
            connect(stmt, methods, family)
    if any(hasattr(stmt, "kitty_yields") for stmt in tree.body):
        tree.body = _Flow(tree.body).rewrite()


def _widths(fn):
    """How many values each yield hands out."""
    found = set()
    for node in own_nodes(fn.body):
        if isinstance(node, ast.Yield):
            many = isinstance(node.value, ast.Tuple)
            if many and (not node.value.elts or any(isinstance(item, ast.Starred) for item in node.value.elts)):
                raise Problem(node, "yield each value by name, as in yield x, y")
            found.add(len(node.value.elts) if many else 1)
    return found


class _Names:
    """One function, and the names that belong to it."""

    def __init__(self, fn, parent):
        self.fn = fn
        self.parent = parent
        args = fn.args
        self.params = [arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
        body = fn.body if isinstance(fn.body, list) else [fn.body]
        outer, stored = set(), set()
        for node in own_nodes(body):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                outer.update(node.names)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                stored.add(node.id)
            elif isinstance(node, _FUNCTIONS):
                stored.add(node.name)
        extra = {arg.arg for arg in (args.vararg, args.kwarg) if arg}
        self.names = (set(self.params) | extra | stored) - outer


class _Flow:
    """Where the generators of one sprite go: into which names, lists, parameters, and answers."""

    def __init__(self, stmts, receiver=None, methods=None, shared=False):
        self.stmts = stmts
        self.shared = shared  # other classes use this code too
        self.receiver = receiver
        self.methods = methods or {}
        self.functions = {stmt.name: stmt for stmt in stmts if isinstance(stmt, ast.FunctionDef) and "ignore" not in _decorators(stmt)}
        self.generators = {name for name, fn in self.functions.items() if hasattr(fn, "kitty_yields")}
        self.generators |= set(self.methods) - set(self.functions)
        self.nodes, self.where, self.parents = [], {}, {}
        self.uses = {}
        self.holds, self.items, self.answers = {}, {}, {}
        self.given = {}  # parameter -> the values it receives
        self.tags = 0
        for stmt in stmts:
            self._index(stmt, None, None)
        self._learn()
        self._find_private()

    # -- reading the code

    def _index(self, node, parent, scope):
        self.nodes.append(node)
        self.where[id(node)] = scope
        self.parents[id(node)] = parent
        if isinstance(node, ast.ClassDef) or (isinstance(node, _FUNCTIONS) and _decorators(node) & {"ignore", *_SPRITES}):
            return
        inner = scope
        if isinstance(node, (*_FUNCTIONS, ast.Lambda)):
            inner = _Names(node, scope)
            for child in ast.iter_child_nodes(node.args):
                self._index(child, node, scope)
            for child in node.body if isinstance(node.body, list) else [node.body]:
                self._index(child, node, inner)
            return
        key = self.key(node)
        if key is not None:
            self.uses.setdefault(key, []).append(node)
        for child in ast.iter_child_nodes(node):
            self._index(child, node, scope)

    def key(self, node):
        """What a name stands for: (id of its function, name), or (None, name) for the sprite's own."""
        if isinstance(node, ast.Name):
            scope = self.where.get(id(node))
            while scope is not None:
                if node.id in scope.names:
                    return id(scope.fn), node.id
                scope = scope.parent
            return ("file" if self.receiver else None), node.id
        if self.receiver and isinstance(node, ast.Attribute) and getattr(node.value, "id", None) == self.receiver:
            return None, node.attr
        return None

    def callee(self, call):
        """The name of the function that a call runs, or None."""
        if not isinstance(call, ast.Call):
            return None
        if self.receiver:
            key = self.key(call.func) if isinstance(call.func, ast.Attribute) else None
        else:
            key = self.key(call.func) if isinstance(call.func, ast.Name) else None
        name = key[1] if key is not None and key[0] is None else None
        return name if name in self.functions or name in self.generators else None

    def makes(self, node):
        """This call makes a new generator."""
        return self.callee(node) in self.generators

    def bound(self, call):
        """Parameter key -> value for a call of one of this sprite's functions."""
        fn = self.functions.get(self.callee(call))
        if fn is None:
            return {}
        args = fn.args
        params = [arg.arg for arg in [*args.posonlyargs, *args.args]][1 if self.receiver else 0:]
        found = {(id(fn), name): value for name, value in zip(params, call.args)}
        found.update({(id(fn), item.arg): item.value for item in call.keywords if item.arg})
        return found

    def gens(self, node):
        """The generators that a value can be."""
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self.holds.get(self.key(node), set())
        if isinstance(node, ast.IfExp):
            return self.gens(node.body) | self.gens(node.orelse)
        if isinstance(node, ast.Subscript):
            return self.kept(node.value)
        if isinstance(node, ast.Call):
            name = self.callee(node)
            if name in self.generators:
                return {name}
            if name is not None:
                return self.answers.get(name, set())
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"pop", "get"}:
                return self.kept(node.func.value)
        return set()

    def kept(self, node):
        """The generators that the items of a list or dictionary can be."""
        if isinstance(node, (ast.List, ast.Tuple)):
            return set().union(*(self.gens(item) for item in node.elts))
        if isinstance(node, ast.Dict):
            return set().union(*(self.gens(item) for item in node.values))
        if isinstance(node, ast.ListComp):
            return self.gens(node.elt)
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self.items.get(self.key(node), set())
        return set()

    def _add(self, table, key, names):
        if key is not None and names and not names <= table.setdefault(key, set()):
            table[key] |= names
            self.changed = True

    def _give(self, target, value):
        if isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts):
                for one, item in zip(target.elts, value.elts):
                    self._give(one, item)
        elif isinstance(target, ast.Subscript):
            self._add(self.items, self.key(target.value), self.gens(value))
        else:
            self._add(self.holds, self.key(target), self.gens(value))
            self._add(self.items, self.key(target), self.kept(value))

    def _learn(self):
        """Follow every generator until nothing new is found."""
        self.changed = True
        while self.changed:
            self.changed = False
            for node in self.nodes:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        self._give(target, node.value)
                elif isinstance(node, ast.AnnAssign) and node.value is not None:
                    self._give(node.target, node.value)
                elif isinstance(node, (ast.For, ast.comprehension)):
                    self._add(self.holds, self.key(node.target), self.kept(node.iter))
                elif isinstance(node, ast.Return) and node.value is not None:
                    scope = self.where[id(node)]
                    name = getattr(scope.fn, "name", None) if scope is not None else None
                    if name is not None and self.functions.get(name) is scope.fn:
                        self._add(self.answers, name, self.gens(node.value))
                elif isinstance(node, ast.Call):
                    for key, value in self.bound(node).items():
                        self._add(self.holds, key, self.gens(value))
                        self._add(self.items, key, self.kept(value))
                    if isinstance(node.func, ast.Attribute) and node.func.attr in {"append", "insert"} and node.args:
                        self._add(self.items, self.key(node.func.value), self.gens(node.args[-1]))
        for node in self.nodes:
            if isinstance(node, ast.Call):
                for key, value in self.bound(node).items():
                    self.given.setdefault(key, []).append(value)

    def width(self, names, node, seen=()):
        """How many values these generators hand out at a time."""
        found = set()
        for name in names:
            fn = self.functions.get(name)
            if fn is None:
                found.add(self.methods[name])
            elif name not in seen:
                found |= _widths(fn)
                for item in own_nodes(fn.body):
                    if isinstance(item, ast.YieldFrom):
                        inner = self.gens(item.value)
                        found.add(self.width(inner, item, (*seen, name)) if inner else 1)
        found.discard(0)
        if len(found) > 1:
            raise Problem(node, "yield the same number of values every time")
        return found.pop() if found else (0 if seen else 1)

    # -- generators that only one name can reach, which stop when that name lets go of them

    def _find_private(self):
        self.params = {(id(fn), name) for fn in self.functions.values() for name in _Names(fn, None).params}
        # Code in a class that inherits this one can use its attributes and methods too.
        self.private = {
            key for key in self.holds
            if key[0] != "file" and not (self.shared and (key[0] is None or key in self.params))
        }
        self.moved = set()  # reads that hand the generator over for good
        for key in self.private:
            stores = [node for node in self.uses.get(key, ()) if isinstance(node.ctx, ast.Store)]
            loads = [node for node in self.uses.get(key, ()) if isinstance(node.ctx, ast.Load)]
            handed = []
            if key[0] is not None and len(loads) == 1:
                # The only read, and it runs once for each generator that the name holds.
                places = [None] if key in self.params and not stores else [self._loop_of(node) for node in stores]
                if len(places) == 1 and places[0] is self._loop_of(loads[0]):
                    handed = loads
            for node in stores:
                # g = evens(g)
                parent = self.parents[id(node)]
                inside = [item for item in ast.walk(parent.value) if self.key(item) == key] if isinstance(parent, ast.Assign) else []
                handed = [*handed, *(inside if len(inside) == 1 else [])]
            self.moved.update(id(node) for node in handed if self.makes(self._call_of(node)))
        changed = True
        while changed:
            changed = False
            for key in list(self.private):
                if not all(self._keeps_private(node, key) for node in self.uses.get(key, ())):
                    self.private.discard(key)
                    changed = True
        self.moved = {
            ident for ident in self.moved
            if any(id(node) == ident and self._param_of(node) in self.private for key in self.uses for node in self.uses[key])
        }

    def _loop_of(self, node):
        """The loop that runs this node many times. What a for loop walks is worked out once, before it."""
        inner = None
        while node is not None:
            if (_is_loop(node) or isinstance(node, ast.comprehension)) and getattr(node, "iter", None) is not inner:
                return node
            inner, node = node, self.parents.get(id(node))
        return None

    def _call_of(self, node):
        parent = self.parents.get(id(node))
        if isinstance(parent, ast.keyword):
            parent = self.parents.get(id(parent))
        return parent if isinstance(parent, ast.Call) and node is not parent.func else None

    def _param_of(self, node):
        """The parameter that a value is handed to, or None."""
        call = self._call_of(node)
        for key, value in (self.bound(call) if call is not None else {}).items():
            if value is node:
                return key
        return None

    def _keeps_private(self, node, key):
        """After this use, no other name can reach the generator."""
        scope = self.where[id(node)]
        if key[0] is not None and (scope is None or id(scope.fn) != key[0]):
            return False
        parent = self.parents.get(id(node))
        if isinstance(node.ctx, ast.Store):
            if not isinstance(parent, ast.Assign) or len(parent.targets) != 1:
                return False
            empty = isinstance(parent.value, ast.Constant) and parent.value.value == NOTHING
            return empty or (
                self.makes(parent.value) and all(id(item) in self.moved for item in ast.walk(parent.value) if self.key(item) == key))
        if isinstance(parent, (ast.For, ast.comprehension)):
            if parent.iter is not node:
                return False
            stores = [use for use in self.uses[key] if isinstance(use.ctx, ast.Store)]
            # The loop goes on with the old generator when its name gets a new one.
            return key[0] is not None and not any(self._inside(use, parent) for use in stores)
        if isinstance(parent, (ast.YieldFrom, ast.Compare)):
            return True
        call = self._call_of(node)
        if call is None:
            return False
        if isinstance(call.func, ast.Name) and call.func.id in {"next", ".forget", "list", "tuple", "set"}:
            return True
        if self.callee(call) is None or self._param_of(node) not in self.private:
            return False
        return id(node) in self.moved or not self.makes(call)

    def _inside(self, node, loop):
        while node is not None and node is not loop:
            node = self.parents.get(id(node))
        return node is loop

    # -- rewriting

    def rewrite(self):
        maker = _Steps(self)
        out = []
        for stmt in self.stmts:
            made = maker.visit(stmt)
            out.extend(made if isinstance(made, list) else [made])
        return maker.stops(out, False)


class _Steps(ast.NodeTransformer):
    """Rewrite the loops and calls that ask a generator for its values."""

    def __init__(self, flow):
        self.flow = flow
        self.functions = []

    def _tag(self):
        self.flow.tags += 1
        return self.flow.tags

    def _names(self, node):
        return sorted(self.flow.gens(node))

    def visit_FunctionDef(self, node):
        if _decorators(node) & {"ignore", *_SPRITES}:
            return node
        flow = self.flow
        node.kitty_inner = []  # (name, generators, the name holds a slot) that end with this generator
        self.functions.append(node)
        width = flow.width({node.name}, node) if hasattr(node, "kitty_yields") else 0  # before yield from is rewritten
        self.generic_visit(node)
        self.functions.pop()
        maker = hasattr(node, "kitty_yields")
        if maker:
            node.kitty_width = width
        node.body = self.stops(node.body, False)
        before, ends, names = [], [], set()
        for key in sorted((key for key in flow.private if key[0] == id(node)), key=lambda key: key[1]):
            gens, name = sorted(flow.holds[key]), key[1]
            stored = any(isinstance(use.ctx, ast.Store) for use in flow.uses.get(key, ()))
            if not stored and any(id(use) in flow.moved for use in flow.uses.get(key, ())):
                continue  # a parameter that goes straight on to another generator
            if key in flow.params:
                if not self._owned(key):
                    continue
                before.extend(self._own_param(name, node))
                name = f".own {name}"
            elif all(id(use) in flow.moved for use in flow.uses[key] if isinstance(use.ctx, ast.Load)) and not self._kept(key):
                continue
            names |= {name, key[1]}
            if maker:
                node.kitty_inner.append((name, gens, False))
            else:
                ends.append(_expr(_call(".drop", [_name(name, node)], node, gens), node))
        if ends:
            node.body = _before_returns(node.body, ends, names)
            if not _ends(node.body):
                node.body.extend(copy.deepcopy(ends))
        if maker:
            node.kitty_start = before  # runs when the generator is made
        else:
            node.body = [*before, *node.body]
        return node

    def _owned(self, key):
        """A parameter that can have a generator of its own, which nothing else can reach."""
        flow = self.flow
        return any(isinstance(use.ctx, ast.Store) for use in flow.uses.get(key, ())) or any(
            flow.makes(value) or id(value) in flow.moved for value in flow.given.get(key, ()))

    def _kept(self, key):
        """After its last read, the name can get another generator."""
        flow = self.flow
        return any(isinstance(use.ctx, ast.Store) and any(flow.key(item) == key for item in ast.walk(flow.parents[id(use)].value))
                   for use in flow.uses[key])

    @staticmethod
    def _own_param(param, node):
        """A caller that keeps nothing of its own sends the number of the generator as a negative one."""
        name = f".own {param}"
        mine = _at(ast.BinOp(left=_const(0, node), op=ast.Sub(), right=_name(param, node)), node)
        test = ast.Compare(left=_name(param, node), ops=[ast.Lt()], comparators=[_const(0, node)])
        return [
            _assign(name, _const(0, node), node),
            _at(ast.If(test=test, body=[_assign(name, mine, node), _assign(param, _name(name, node), node)], orelse=[]), node),
        ]

    def visit_ClassDef(self, node):
        return node

    # -- loops

    def visit_For(self, node):
        flow = self.flow
        source, count = node.iter, None
        if isinstance(source, ast.Call) and getattr(source.func, "id", None) in {"enumerate", "zip"}:
            if any(flow.gens(arg) for arg in source.args):
                if source.func.id == "zip":
                    raise Problem(node, "zip takes lists. Read the generator with next() inside the loop")
                if not isinstance(node.target, ast.Tuple) or len(node.target.elts) != 2:
                    raise Problem(node, "write for i, item in enumerate(items)")
                count = source.args[1] if len(source.args) > 1 else _const(0, node)
                source = source.args[0]
        gens = self._names(source)
        if not gens:
            return self.generic_visit(node)
        self._same_kind(source)
        width, direct = flow.width(gens, node), flow.makes(source)
        self.generic_visit(node)
        source = node.iter if count is None else node.iter.args[0]
        if count is None:
            return self.loop(node, source, gens, width, direct)
        number = f".n{self._tag()}"
        node.target, index = node.target.elts[1], node.target.elts[0]
        node.body = [
            _assign(index, _name(number, node), node),
            _at(ast.AugAssign(target=_name(number, node, True), op=ast.Add(), value=_const(1, node)), node),
            *node.body,
        ]
        return [_assign(number, count, node), *self.loop(node, source, gens, width, direct)]

    def _same_kind(self, source):
        """A parameter that gets a generator in one call cannot get a list in another."""
        for value in self.flow.given.get(self.flow.key(source), ()):
            key = self.flow.key(value)
            unknown = key in self.flow.params and key not in self.flow.given  # nothing calls that function
            if not self.flow.gens(value) and not isinstance(value, ast.Constant) and not unknown:
                raise Problem(value, f"{source.id} is a generator in another call. Write one function for lists and one for generators")

    def loop(self, node, source, gens, width, direct):
        """for x in count(): ask for a value, leave when there is none, then run the body."""
        tag = self._tag()
        maker = bool(self.functions) and hasattr(self.functions[-1], "kitty_yields")
        out = generator_loop(node, source, gens, width, direct, tag, maker)
        if direct:
            if maker:
                self.functions[-1].kitty_inner.append((f".it{tag}", gens, True))
            else:
                drop = _drop(f".it{tag}", gens, True, node)
                for stmt in out:
                    if isinstance(stmt, ast.While):
                        stmt.body = _before_returns(stmt.body, [drop], set())
        return out

    def visit_comprehension(self, node):
        gens = self._names(node.iter)
        if gens:
            self._same_kind(node.iter)
            node.kitty_gens = tuple(gens)
            node.kitty_width = self.flow.width(gens, node.iter)
            node.kitty_direct = self.flow.makes(node.iter)
        return self.generic_visit(node)

    def visit_Expr(self, node):
        if isinstance(node.value, ast.YieldFrom):
            source = node.value.value
            gens = self._names(source)
            width = self.flow.width(gens, node) if gens else 1
            names = [f".y{self._tag()}" for _ in range(width)]
            target = _name(names[0], node, True)
            value = _name(names[0], node)
            if width > 1:
                target = _at(ast.Tuple(elts=[_name(name, node, True) for name in names], ctx=ast.Store()), node)
                value = _at(ast.Tuple(elts=[_name(name, node) for name in names], ctx=ast.Load()), node)
            body = [_expr(_at(ast.Yield(value=value), node), node)]
            loop = _at(ast.For(target=target, iter=source, body=body, orelse=[]), node)
            direct = self.flow.makes(source)
            loop.iter = self.visit(source)
            return self.loop(loop, loop.iter, gens, width, direct) if gens else loop
        call = node.value
        if self.flow.makes(call):
            held, gens = f".it{self._tag()}", self._names(call)  # nothing keeps it
            return [_assign(held, _call(".slot", [self.visit(call)], node), node), _drop(held, gens, True, node)]
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "extend" and len(call.args) == 1:
            if self.flow.gens(call.args[0]):
                return self._add_all(call.func.value, call.args[0], node)
        if isinstance(call, ast.Call) and getattr(call.func, "id", None) == ".forget" and self.flow.key(call.args[0]) in self.flow.private:
            return _expr(_call(".drop", call.args, node, self._names(call.args[0])), node)
        return self.generic_visit(node)

    def visit_AugAssign(self, node):
        if isinstance(node.op, ast.Add) and self.flow.gens(node.value) and isinstance(node.target, (ast.Name, ast.Attribute)):
            items = copy.copy(node.target)
            items.ctx = ast.Load()
            return self._add_all(items, node.value, node)
        return self.generic_visit(node)

    def _add_all(self, items, source, node):
        """items.extend(count()) adds one value at a time."""
        item = f".y{self._tag()}"
        call = ast.Call(func=ast.Attribute(value=items, attr="append", ctx=ast.Load()), args=[_name(item, node)], keywords=[])
        gens, direct = self._names(source), self.flow.makes(source)
        loop = _at(ast.For(target=_name(item, node, True), iter=self.visit(source), body=[_expr(call, node)], orelse=[]), node)
        return self.loop(loop, loop.iter, gens, self.flow.width(gens, node), direct)

    # -- values

    def visit_Assign(self, node):
        """g = count(3) lets go of the generator that g had, which nothing else can reach."""
        flow = self.flow
        target = node.targets[0]
        key = flow.key(target)
        if key not in flow.private:
            return self.generic_visit(node)
        gens = sorted(flow.holds[key])
        param = key in flow.params
        old = _name(f".own {key[1]}", node) if param else copy.copy(target)
        old.ctx = ast.Load()
        drop = _expr(_call(".drop", [old], node, gens), node)
        if isinstance(node.value, ast.Constant):
            return [drop, *([_assign(old.id, _const(0, node), node)] if param else []), node]
        stores = [use for use in flow.uses[key] if isinstance(use.ctx, ast.Store)]
        hat = bool(self.functions) and bool(_decorators(self.functions[-1]) - _BLOCKS)
        again = param or key[0] is None or hat or len(stores) > 1 or flow._loop_of(node) is not None
        handed = any(flow.key(item) == key for item in ast.walk(node.value))  # g = evens(g)
        self.generic_visit(node)
        if not again or (handed and not param):
            return node
        new = f".new{self._tag()}"
        out = [_assign(new, node.value, node), *([] if handed else [drop]), _assign(target, _name(new, node), node)]
        return [*out, _assign(old.id, _name(new, node), node)] if param else out

    def _builtin(self, func):
        """The name of one of Python's own functions, or None when the file gives that name something else."""
        key = self.flow.key(func) if isinstance(func, ast.Name) else None
        if key is None or key[0] not in {None, "file"} or (func.id in self.flow.functions and not self.flow.receiver):
            return None
        return None if any(isinstance(use.ctx, ast.Store) for use in self.flow.uses.get(key, ())) else func.id

    def visit_Call(self, node):
        flow = self.flow
        label = self._builtin(node.func)
        first = node.args[0] if node.args else None
        gens = self._names(first) if first is not None else []
        if label == "next":
            if node.keywords or len(node.args) not in {1, 2}:
                raise Problem(node, "next takes a generator, or a generator and a default")
            gens = gens or sorted(flow.generators)
            width = flow.width(gens, node)
            if width > 1 and len(node.args) == 2:
                raise Problem(node, f"next has no default for a generator that yields {width} values")
            node.kitty_gens, node.kitty_width, node.kitty_direct = tuple(gens), width, flow.makes(first)
            self.generic_visit(node)
            if node.kitty_direct:
                node.args[0] = _call(".slot", [node.args[0]], node)
            return node
        if gens and label == "len":
            raise Problem(node, "a generator has no length. Make a list of it with list()")
        if gens and label in {"list", "tuple", "set"}:
            item = f".y{self._tag()}"
            source = ast.comprehension(target=_name(item, node, True), iter=first, ifs=[], is_async=0)
            source.kitty_gens, source.kitty_width, source.kitty_direct = tuple(gens), flow.width(gens, node), flow.makes(first)
            source.iter = self.visit(first)
            made = _at((ast.SetComp if label == "set" else ast.ListComp)(elt=_name(item, node), generators=[source]), node)
            if label == "tuple":
                node.args = [made]
                return node
            return made
        # A generator that no name holds belongs to the function it is given to.
        owned = [value for key, value in flow.bound(node).items() if key in flow.private and (flow.makes(value) or id(value) in flow.moved)]
        self.generic_visit(node)
        for value in owned:
            sent = self._sent(value, node)
            node.args = [sent if arg is value else arg for arg in node.args]
            for item in node.keywords:
                item.value = sent if item.value is value else item.value
        return node

    def _sent(self, value, node):
        """The number of a generator, negative when the function that gets it has to end it."""
        flow, key = self.flow, self.flow.key(value)
        if key not in flow.params:
            return _at(ast.BinOp(left=_const(0, node), op=ast.Sub(), right=value), node)
        if not any(isinstance(use.ctx, ast.Store) for use in flow.uses[key]):
            return value  # it came with the right sign
        # .own holds the same number when this function owns the generator, and 0 when it does not.
        twice = _at(ast.BinOp(left=_name(f".own {value.id}", node), op=ast.Mult(), right=_const(2, node)), node)
        return _at(ast.BinOp(left=value, op=ast.Sub(), right=twice), node)

    def visit_Compare(self, node):
        for op, value in zip(node.ops, node.comparators):
            if isinstance(op, (ast.In, ast.NotIn)) and self.flow.gens(value):
                raise Problem(node, "in looks in a list. Make a list of the generator with list(), or use a for loop")
        return self.generic_visit(node)

    def visit_Subscript(self, node):
        if self.flow.gens(node.value):
            raise Problem(node, "a generator has no indexes. Ask for its next value with next()")
        return self.generic_visit(node)

    # -- next() inside try, which can run out

    def stops(self, stmts, inside):
        """x = next(g) inside try goes to except when the generator has nothing left."""
        out = []
        for stmt in stmts:
            if isinstance(stmt, ast.Try):
                stmt.body = self.stops(stmt.body, inside or bool(stmt.handlers))
                stmt.orelse = self.stops(stmt.orelse, inside)
                stmt.finalbody = self.stops(stmt.finalbody, inside)
                for handler in stmt.handlers:
                    handler.body = self.stops(handler.body, inside)
            else:
                for owner, field in _blocks(stmt):
                    setattr(owner, field, self.stops(getattr(owner, field), inside))
            field = "test" if isinstance(stmt, ast.If) else "value"
            if inside and isinstance(stmt, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Return, ast.If)) and getattr(stmt, field) is not None:
                calls = []
                self._always(getattr(stmt, field), calls)
                for call in calls:
                    out.extend(self._or_raise(stmt, call))
            if inside:
                self._none_left(stmt)
            out.append(stmt)
        return out

    @staticmethod
    def _can_stop(node):
        """next(g) with no default, which has nothing to give at the end."""
        return hasattr(node, "kitty_gens") and getattr(getattr(node, "func", None), "id", None) == "next" and len(node.args) == 1

    def _none_left(self, stmt):
        """The next() calls that _always did not find run many times, or only sometimes."""
        waiting = [stmt]
        while waiting:
            node = waiting.pop()
            if self._can_stop(node):
                raise Problem(node, "inside try, write next() on a line of its own first, as in x = next(g)")
            waiting.extend(child for child in ast.iter_child_nodes(node) if not isinstance(child, (ast.stmt, ast.ExceptHandler)))

    def _always(self, node, found):
        """The next() calls with no default that this expression always makes."""
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            return
        if isinstance(node, ast.IfExp):
            return self._always(node.test, found)
        if isinstance(node, ast.BoolOp):
            return self._always(node.values[0], found)
        for child in ast.iter_child_nodes(node):
            self._always(child, found)
        if self._can_stop(node):
            found.append(node)

    def _or_raise(self, stmt, call):
        width = call.kitty_width
        names = [f".nx{self._tag()}" for _ in range(width)]
        error = _at(ast.Raise(exc=ast.Call(func=ast.Name(id="StopIteration", ctx=ast.Load()), args=[], keywords=[]), cause=None), stmt)
        read = _name(names[0], stmt)
        if width > 1:
            read = _at(ast.Tuple(elts=[_name(name, stmt) for name in names], ctx=ast.Load()), stmt)
        source, out = call.args[0], []
        if call.kitty_direct:  # next(count(3)): nothing can ask this generator again
            held = f".it{self._tag()}"
            out.append(_assign(held, source, stmt))
            source = _name(held, stmt)
        step = _call(".step", [source], stmt, call.kitty_gens)
        step.kitty_slot = call.kitty_direct
        out.extend([
            _expr(step, stmt),
            _when(".more", 0, [error], stmt),
            *(_assign(name, _name(value_name(index), stmt), stmt) for index, name in enumerate(names)),
        ])
        if call.kitty_direct:
            out.append(_drop(source.id, call.kitty_gens, True, stmt))

        class Swap(ast.NodeTransformer):
            def visit(self, node):
                return read if node is call else self.generic_visit(node)

        if isinstance(stmt, ast.Expr) and stmt.value is call:
            stmt.value = _const("", stmt)  # nothing uses the value
            return out
        for field in ("value", "test"):
            if isinstance(getattr(stmt, field, None), ast.expr):
                setattr(stmt, field, Swap().visit(getattr(stmt, field)))
        return out


def value_name(index):
    """Where a generator leaves its values: .value, .value2, .value3."""
    return ".value" if index == 0 else f".value{index + 1}"


def _drop(name, gens, slot, source):
    call = _call(".drop", [_name(name, source)], source, gens)
    call.kitty_slot = slot
    return _expr(call, source)


def _before_returns(stmts, extra, names):
    """Put statements before every return. names are the ones that stand for what the extra statements let go of."""
    out = []
    for stmt in stmts:
        final = getattr(stmt, "finalbody", [])
        if any(isinstance(node, ast.Name) and node.id in names for part in final for node in ast.walk(part)):
            out.append(stmt)  # finally still needs them after the return
            continue
        for owner, field in _blocks(stmt):
            setattr(owner, field, _before_returns(getattr(owner, field), extra, names))
        if isinstance(stmt, ast.Return):
            uses = stmt.value is not None and any(isinstance(node, ast.Name) and node.id in names for node in ast.walk(stmt.value))
            if uses and (_is_condition(stmt.value) or isinstance(stmt.value, (ast.Tuple, ast.List))):
                out.append(stmt)
                continue
            if uses:
                out.append(_assign(".answer", stmt.value, stmt))
                stmt.value = _name(".answer", stmt)
            out.extend(copy.deepcopy(extra))
        out.append(stmt)
    return out


def generator_loop(node, source, gens, width, direct, tag, maker=False):
    """The steps of `for target in source`. direct: the loop makes the generator, so nothing else can reach it.

    maker: the loop is in a generator itself, which lets go of this one when it ends.
    """
    held, more = f".it{tag}", f".more{tag}"
    targets = [node.target]
    if width > 1:
        if not isinstance(node.target, (ast.Tuple, ast.List)) or len(node.target.elts) != width:
            raise Problem(node.target, f"this generator yields {width} values. Give the loop {width} names")
        targets = node.target.elts
    if not all(isinstance(target, ast.Name) for target in targets):
        raise Problem(node.target, "this generator yields one value. Give the loop one name")
    step = _call(".step", [_name(held, node)], node, gens)
    step.kitty_slot = direct
    body = [
        _expr(step, node),
        _assign(more, _name(".more", node), node),
        _when(more, 0, [_at(ast.Break(), node)], node),
        *(_assign(target.id, _name(value_name(index), node), node) for index, target in enumerate(targets) if target.id != "_"),
    ]
    leaves = _breaks(node.body)
    out = [
        _assign(held, _call(".slot", [source], node) if direct else source, node),
        _at(ast.While(test=_const(True, node), body=[*body, *node.body], orelse=[]), node),
    ]
    if direct and leaves:
        out.append(_when(more, 1, [_drop(held, gens, True, node)], node))
    if direct and maker:
        out.append(_assign(held, _const(0, node), node))
    return out
