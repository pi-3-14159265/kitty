"""What kitty build --fast does to a script before comp.py turns it into blocks.

Scratch runs one block at a time and every block has a price, so a fast build is a build with
fewer blocks to run. Timed in Scratch's own engine, in nanoseconds:

    set a variable        160      call a custom block     590, and 80 for each input
    read a variable        80      if / if else            190 to 540
    + - * and compare  60 to 80    one pass of repeat      230
    item of a list        120      one pass of repeat until 540, forever with a stop 670

This file has two halves. optimize() rewrites Python into Python that does the same work in fewer
steps: small functions are written out where they are called, short loops are written out in full,
names that never change become numbers, and a long if/elif chain on one value becomes a search.
Plan then answers questions for the compiler: which lists can be plain Scratch lists, and which
indexes can never be negative.

Everything here keeps one promise: a program that runs without an error in Python gives the same
answers. Where that cannot be shown, the code is left as it was.
"""
import ast
import copy
import math
import operator

# Blocks that hand the turn to other scripts. Code around them stays in its own custom block.
_WAITS = {
    "wait", "wait_until", "ask", "broadcast_and_wait", "glide_to", "glide_to_xy", "say_for", "think_for",
    "play_until_done", "switch_backdrop_and_wait", "play_drum", "play_midi_drum", "play_note", "rest",
    "wedo_motor_on_for", "wedo_motor_on", "wedo_motor_off", "wedo_motor_power", "wedo_motor_direction", "wedo_light", "wedo_note",
}
# Blocks that take a variable and change it.
_SETTERS = {"set", "change", "for_each"}
_LOOPS = (ast.For, ast.While, ast.With, ast.Try)
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
_COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_PURE_CALLS = {"len", "abs", "round", "int", "float", "str", "chr"}

_INLINE_SMALL = 45  # a function this small is written out at every call
_INLINE_ONCE = 4000  # a function called from one place can be this large
_FUNCTION_LIMIT = 9000  # stop writing functions out inside one that has grown this large
_UNROLL_PASSES = 16
_UNROLL_SIZE = 900
_SEARCH_CASES = 8  # a chain needs this many cases before a search beats asking one by one


# ------------------------------------------------------------------ small helpers

def _size(node):
    if isinstance(node, list):
        return sum(_size(item) for item in node)
    return sum(1 for item in ast.walk(node) if isinstance(item, (ast.expr, ast.stmt)))


def _own_nodes(nodes):
    """Every node of these statements, without looking inside nested functions."""
    stack = list(nodes) if isinstance(nodes, list) else [nodes]
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _number(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)


def _const(value, source):
    """A constant in the form Python itself writes it: -3 is a minus sign and a 3."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value < 0:
        inner = ast.copy_location(ast.Constant(value=-value), source)
        return ast.copy_location(ast.UnaryOp(op=ast.USub(), operand=inner), source)
    made = ast.copy_location(ast.Constant(value=value), source)
    made.kitty_number = True  # Scratch would work this number out, which a costume menu can tell from written digits
    return made


def _value_of(node):
    """The number a node is, or None."""
    if _number(node):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and _number(node.operand):
        return -node.operand.value
    return None


def _name(ident, source, store=False):
    return ast.copy_location(ast.Name(id=ident, ctx=ast.Store() if store else ast.Load()), source)


def _assign(ident, value, source):
    return ast.copy_location(ast.Assign(targets=[_name(ident, source, True)], value=value), source)


def _is_docstring(stmt):
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)


def _bodies(stmt):
    """The statement lists inside a statement, as (owner, field) pairs."""
    found = [(stmt, field) for field in ("body", "orelse", "finalbody") if isinstance(getattr(stmt, field, None), list)]
    for handler in getattr(stmt, "handlers", []) or []:
        found.append((handler, "body"))
    return found


def _params(fn):
    args = fn.args
    return [arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]]


def _stored_names(nodes):
    """Names these statements give a value to, without nested functions."""
    found = set()
    for node in _own_nodes(nodes):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            found.add(node.name)
        elif isinstance(node, _SCOPES[:3]):
            found.add(node.name)
    return found


def _set_by_block(node):
    """What kitty.set, kitty.change, or kitty.for_each changes here: "score", ".score" for self.score, or None."""
    if not isinstance(node, ast.Call) or getattr(node.func, "attr", getattr(node.func, "id", None)) not in _SETTERS:
        return None
    if len(node.args) + len(node.keywords) != 2:
        return None  # Python's own set(items)
    given = node.args[0] if node.args else next((item.value for item in node.keywords if item.arg == "variable"), None)
    if isinstance(given, ast.Attribute):
        return "." + given.attr
    return given.id if isinstance(given, ast.Name) else None


def _always_returns(stmts):
    for stmt in stmts:
        if isinstance(stmt, ast.Return):
            return True
        if isinstance(stmt, ast.If) and stmt.orelse and _always_returns(stmt.body) and _always_returns(stmt.orelse):
            return True
    return False


def _has(nodes, kinds):
    return any(isinstance(node, kinds) for node in _own_nodes(nodes))


def _boolean_expr(node):
    if isinstance(node, ast.Compare):
        return True
    if isinstance(node, ast.BoolOp):
        return all(_boolean_expr(value) for value in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor)):
        return _boolean_expr(node.left) and _boolean_expr(node.right)
    return isinstance(node, ast.Constant) and isinstance(node.value, bool)


# ------------------------------------------------------------------ the bits a number can have

BIT_MATH = {
    ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor, ast.LShift: operator.lshift, ast.RShift: operator.rshift,
}


def whole_number(node):
    """The whole number that is written here, or None."""
    value = _value_of(node)
    return value if isinstance(value, int) else None


def _up_to(value):
    """Every bit that a number from 0 to value can have."""
    return (1 << value.bit_length()) - 1


def possible_bits(node, leaf=lambda node: -1):
    """A number with a 1 for every bit that node can have.

    It is negative when node can be negative, or can be anything. leaf answers for what is not an operator. Only a
    whole number has bits, so for a value that can have a fraction the answer says nothing.
    """
    value = _value_of(node)
    if value is not None:
        return value if isinstance(value, int) and abs(value) <= 2 ** 53 else -1
    if _boolean_expr(node):
        return 1
    if isinstance(node, ast.IfExp):
        return possible_bits(node.body, leaf) | possible_bits(node.orelse, leaf)
    if isinstance(node, ast.BinOp):
        return joined_bits(node.op, possible_bits(node.left, leaf), possible_bits(node.right, leaf), whole_number(node.right))
    if isinstance(node, (ast.UnaryOp, ast.Constant)):
        return -1
    return leaf(node)


def joined_bits(op, left, right, amount):
    """The bits that left op right can have. amount: the number on the right, when it is written there."""
    found = _joined_bits(op, left, right, amount)
    return found if found < 2 ** 53 else -1


def _joined_bits(op, left, right, amount):
    positive = left >= 0 and right >= 0
    power = amount.bit_length() - 1 if amount is not None and amount > 0 and amount & (amount - 1) == 0 else None
    if isinstance(op, ast.BitAnd):
        return left & right
    if isinstance(op, (ast.BitOr, ast.BitXor)):
        return left | right
    if isinstance(op, ast.LShift):
        if amount is not None:
            return left << amount if 0 <= amount <= 64 else -1
        return _up_to(left << right) if positive and right <= 64 else -1
    if isinstance(op, ast.RShift):
        if amount is not None:
            return left >> amount if 0 <= amount <= 1023 else -1
        return _up_to(left) if left >= 0 else -1
    if isinstance(op, (ast.Add, ast.Sub)):
        if left & right == 0 and isinstance(op, ast.Add):
            return left | right  # nothing carries
        # Zeros that both sides end with stay.
        zeros = -((left | right) & -(left | right)) if left | right else 0
        return _up_to(left + right) & zeros if positive and isinstance(op, ast.Add) else zeros
    if isinstance(op, ast.Mult):
        if power is not None:
            return left << power
        return _up_to(left * right) if positive else -1
    if isinstance(op, ast.FloorDiv):
        if power is not None:
            return left >> power
        if amount is not None:
            return _up_to(left // amount) if left >= 0 and amount > 0 else -1
        return _up_to(left) if positive else -1
    if isinstance(op, ast.Mod):
        if power is not None:
            return left & (amount - 1)
        if amount is not None and amount > 0:
            return _up_to(min(left, amount - 1) if left >= 0 else amount - 1)
        return _up_to(min(left, right) if left >= 0 else right) if right >= 0 else -1
    return -1


# ------------------------------------------------------------------ work out constants

def _shows_text(node):
    """Code that + joins instead of adding. comp.py follows the same rule."""
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, ast.Add) and (_shows_text(node.left) or _shows_text(node.right))
    if isinstance(node, ast.IfExp):
        return _shows_text(node.body) or _shows_text(node.orelse)
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Name) and node.func.id in {"str", "chr"}
    return isinstance(node, ast.JoinedStr) or isinstance(node, ast.Constant) and isinstance(node.value, str)


class _Fold(ast.NodeTransformer):
    """Do arithmetic on numbers now, and drop the branches that can never run."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, (ast.Mod, ast.Mult, ast.Sub, ast.Div, ast.FloorDiv, *BIT_MATH)):
            # These read their inputs as numbers anyway, so adding 0 first changes nothing.
            node.left = self._without_zero(node.left)
            if not isinstance(node.op, ast.Mult):
                node.right = self._without_zero(node.right)
        left, right = _value_of(node.left), _value_of(node.right)
        if left is None or right is None:
            return node
        try:
            if isinstance(node.op, ast.Add):
                value = left + right
            elif isinstance(node.op, ast.Sub):
                value = left - right
            elif isinstance(node.op, ast.Mult):
                value = left * right
            elif isinstance(node.op, ast.Div):
                value = left / right
            elif isinstance(node.op, ast.FloorDiv):
                value = left // right
            elif isinstance(node.op, ast.Mod):
                value = left % right
            elif type(node.op) in BIT_MATH and isinstance(left, int) and isinstance(right, int) and abs(right) < 2 ** 53:
                if isinstance(node.op, ast.LShift) and right > 1023:
                    return node
                value = BIT_MATH[type(node.op)](left, right)
            else:
                return node
        except (ZeroDivisionError, OverflowError, ValueError):
            return node
        if isinstance(value, complex) or value != value or abs(value) > 2 ** 53:
            return node
        return _const(value, node)

    @staticmethod
    def _without_zero(node):
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)) and _value_of(node.right) == 0:
            return node.left
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if len(node.ops) != 1:
            return node
        left, right = _value_of(node.left), _value_of(node.comparators[0])
        if left is None or right is None:
            return node
        checks = {
            ast.Eq: left == right, ast.NotEq: left != right, ast.Lt: left < right,
            ast.LtE: left <= right, ast.Gt: left > right, ast.GtE: left >= right,
        }
        answer = checks.get(type(node.ops[0]))
        return node if answer is None else ast.copy_location(ast.Constant(value=answer), node)

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        settles = isinstance(node.op, ast.Or)
        kept = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, bool):
                if value.value is settles:
                    # Whatever came before it still has to be asked, unless it is only a comparison.
                    if all(not _has(item, ast.Call) for item in kept):
                        return value
                    kept.append(value)
                    break
                continue
            kept.append(value)
        if not kept:
            return ast.copy_location(ast.Constant(value=not settles), node)
        if len(kept) == 1:
            return kept[0]
        node.values = kept
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, bool):
            return ast.copy_location(ast.Constant(value=not node.operand.value), node)
        if isinstance(node.op, ast.Invert) and whole_number(node.operand) is not None:
            return _const(~whole_number(node.operand), node)
        return node

    def visit_If(self, node):
        self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
            return (node.body if node.test.value else node.orelse) or ast.copy_location(ast.Pass(), node)
        return node

    def visit_IfExp(self, node):
        self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
            kept, dropped = (node.body, node.orelse) if node.test.value else (node.orelse, node.body)
            if _shows_text(dropped) and not _shows_text(kept):
                return node  # the dropped side is what tells + to join
            return kept
        return node

    def visit_Lambda(self, node):
        return node


class _Tidy(ast.NodeTransformer):
    """Use the shorter of two ways to say the same thing."""

    def __init__(self, own_int=False):
        self.own_int = own_int

    def visit_Assign(self, node):
        self.generic_visit(node)
        if len(node.targets) != 1 or not isinstance(node.targets[0], (ast.Name, ast.Attribute)):
            return node
        target, value = node.targets[0], node.value
        if isinstance(value, ast.IfExp):
            yes, no = _value_of(value.body), _value_of(value.orelse)
            if yes == 1 and no == 0 and _boolean_expr(value.test) and not self.own_int:
                call = ast.Call(func=_name("int", node), args=[value.test], keywords=[])
                node.value = ast.copy_location(call, node)
                return node
            kinds = (ast.List, ast.Tuple, ast.Dict, ast.Set, *_COMPS)
            if any(_boolean_expr(answer) or isinstance(answer, kinds) for answer in (value.body, value.orelse)):
                return node
            branches = []
            for answer in (value.body, value.orelse):
                piece = ast.copy_location(ast.Assign(targets=[copy.deepcopy(target)], value=answer), node)
                branches.append([self.visit_Assign(piece)])
            return ast.copy_location(ast.If(test=value.test, body=branches[0], orelse=branches[1]), node)
        if (
            isinstance(value, ast.BinOp) and isinstance(value.op, (ast.Add, ast.Sub))
            and ast.dump(value.left).replace("Load()", "") == ast.dump(target).replace("Store()", "")
            and _value_of(value.right) is not None
        ):
            return ast.copy_location(ast.AugAssign(target=target, op=value.op, value=value.right), node)
        return node

    def visit_If(self, node):
        self.generic_visit(node)
        if self.own_int or len(node.body) != 1 or len(node.orelse) != 1 or not _boolean_expr(node.test):
            return node
        yes, no = node.body[0], node.orelse[0]
        for part in (yes, no):
            if not (isinstance(part, ast.Assign) and len(part.targets) == 1 and isinstance(part.targets[0], (ast.Name, ast.Attribute))):
                return node
        if ast.dump(yes.targets[0]) != ast.dump(no.targets[0]) or {_value_of(yes.value), _value_of(no.value)} != {0, 1}:
            return node
        test = node.test
        if _value_of(yes.value) == 0:
            test = ast.copy_location(ast.UnaryOp(op=ast.Not(), operand=test), node)
        call = ast.copy_location(ast.Call(func=_name("int", node), args=[test], keywords=[]), node)
        return ast.copy_location(ast.Assign(targets=yes.targets, value=call), node)

    def visit_Lambda(self, node):
        return node


class _Replace(ast.NodeTransformer):
    """Put expressions in place of names, and give names new ones."""

    def __init__(self, values, renames=None):
        self.values = values
        self.renames = renames or {}

    def visit_Name(self, node):
        if node.id in self.values and isinstance(node.ctx, ast.Load):
            return copy.deepcopy(self.values[node.id])
        if node.id in self.renames:
            return ast.copy_location(ast.Name(id=self.renames[node.id], ctx=node.ctx), node)
        return node


# ------------------------------------------------------------------ the rewriting

class _Function:
    def __init__(self, fn, receiver):
        self.fn = fn
        self.params = _params(fn)
        if receiver and self.params:
            self.params = self.params[1:]
        self.has_nested = any(isinstance(node, _SCOPES) for stmt in fn.body for node in ast.walk(stmt))
        self.globals = {name for node in ast.walk(fn) if isinstance(node, ast.Global) for name in node.names}
        self.nonlocal_ = any(isinstance(node, ast.Nonlocal) for node in ast.walk(fn))


class Optimizer:
    def __init__(self, stmts, receiver=None, strings=(), waits_on=(), inline=True):
        self.stmts = stmts
        self.receiver = receiver
        self.strings = set(strings)
        self.waits_on = set(waits_on)
        self.may_inline = inline
        self.functions = {}
        self.temps = 0
        self.own_int = any(
            getattr(node, "name", None) == "int" or getattr(node, "arg", None) == "int"
            or (isinstance(node, ast.Name) and node.id == "int" and isinstance(node.ctx, ast.Store))
            for stmt in self.stmts for node in ast.walk(stmt)
        )
        self.math = {
            alias.asname or alias.name for stmt in self.stmts if isinstance(stmt, ast.Import)
            for alias in stmt.names if alias.name == "math"
        }

    def run(self):
        names = {}
        for stmt in self.stmts:
            if isinstance(stmt, ast.FunctionDef):
                names.setdefault(stmt.name, []).append(stmt)
        if not self.receiver:
            self._constants()
        for name, found in names.items():
            if self.receiver and _params(found[0])[:1] != [self.receiver]:
                continue
            if len(found) == 1 and not self._ignored(found[0]):
                self.functions[name] = _Function(found[0], self.receiver)
        answers = {name: self._boolean(name) for name in self.functions if self._gives_value(name)}
        for index, stmt in enumerate(self.stmts):
            if isinstance(stmt, ast.FunctionDef) and not self._ignored(stmt):
                stmt.body = self._clean(stmt.body)
        self._keep_answers(answers)
        self._study()
        for name in self._callees_first():
            self._improve(name)
        if self.may_inline and not self.receiver:
            self._drop_unused()
        for info in self.functions.values():
            info.fn.body = self._search(info.fn.body)
            ast.fix_missing_locations(info.fn)
        self._keep_answers(answers)
        return self.stmts

    def _keep_answers(self, answers):
        """A function whose returns were all in code that never runs still gives an answer."""
        for name, boolean in answers.items():
            if name in self.functions and not (self._boolean(name) if boolean else self._gives_value(name)):
                fn = self.functions[name].fn
                fn.body.append(ast.copy_location(ast.Return(value=_const(False if boolean else "None", fn)), fn))

    # -- facts

    @staticmethod
    def _ignored(fn):
        for decorator in fn.decorator_list:
            node = decorator.func if isinstance(decorator, ast.Call) else decorator
            if getattr(node, "attr", getattr(node, "id", None)) in {"ignore", "sprite", "stage"}:
                return True
        return False

    @staticmethod
    def _decorator(fn):
        """The custom-block kind: "" with no decorator, its name for block/number/boolean, None for anything else."""
        if not fn.decorator_list:
            return ""
        if len(fn.decorator_list) != 1:
            return None
        decorator = fn.decorator_list[0]
        if isinstance(decorator, ast.Call):
            return None  # it may say warp=False
        name = getattr(decorator, "attr", getattr(decorator, "id", None))
        return name if name in {"block", "number", "boolean"} else None

    def _callee(self, call):
        """The name of the script's own function that this call runs, or None."""
        if not isinstance(call, ast.Call):
            return None
        func = call.func
        name = None
        if self.receiver:
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == self.receiver:
                name = func.attr
        elif isinstance(func, ast.Name):
            name = func.id
        # Calling an async function only sends a message.
        return name if name in self.functions and not hasattr(self.functions[name].fn, "kitty_async") else None

    def _calls_out(self, call):
        """A call this file cannot see into, other than Python's own conversions and Scratch's own blocks."""
        func = call.func
        if isinstance(func, ast.Name):
            return func.id not in _PURE_CALLS and func.id not in {"range", "enumerate", "zip", "list", "tuple", "set"}
        return not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in self.math)

    def _study(self):
        """Which functions call which, which can wait, and which names each one can change."""
        self.edges = {}
        self.waiting = set()
        self.writes = {}
        self.sites = {name: 0 for name in self.functions}
        for name, info in self.functions.items():
            calls = set()
            writes = set()
            if self._decorator(info.fn) is None:
                self.waiting.add(name)  # a script, or a block with warp=False
            for node in ast.walk(info.fn):
                calls.update(callee for callee in getattr(node, "kitty_gens", ()) if callee in self.functions)
                if isinstance(node, ast.Call):
                    callee = self._callee(node)
                    if callee:
                        calls.add(callee)
                    label = getattr(node.func, "attr", getattr(node.func, "id", None))
                    owner = getattr(getattr(node.func, "value", None), "id", None)
                    if (label in _WAITS and not callee) or owner in self.waits_on or hasattr(node, "kitty_wait"):
                        self.waiting.add(name)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in info.globals:
                    writes.add(node.id)
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
                    writes.add("." + node.attr)
                if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
                    writes.add("[]")
                if isinstance(node, ast.Call) and (isinstance(node.func, ast.Attribute) or not self._callee(node) and self._calls_out(node)):
                    writes.add("[]")  # a list method, or a block that can move the sprite
                if _set_by_block(node):
                    writes.add(_set_by_block(node))
            self.edges[name] = calls
            self.writes[name] = writes
        for stmt in self.stmts:
            for node in ast.walk(stmt):
                callee = self._callee(node)
                if callee:
                    self.sites[callee] += 1
        changed = True
        while changed:
            changed = False
            for name, calls in self.edges.items():
                for callee in calls:
                    if not self.writes[callee] <= self.writes[name]:
                        self.writes[name] |= self.writes[callee]
                        changed = True
                    if callee in self.waiting and name not in self.waiting:
                        self.waiting.add(name)
                        changed = True
        self.cyclic = {name for name in self.edges if self._reaches(name, name)}

    def _reaches(self, start, target):
        seen, stack = set(), list(self.edges[start])
        while stack:
            name = stack.pop()
            if name == target:
                return True
            if name not in seen:
                seen.add(name)
                stack.extend(self.edges[name])
        return False

    def _callees_first(self):
        order, seen = [], set()

        def visit(name):
            if name in seen:
                return
            seen.add(name)
            for callee in sorted(self.edges[name]):
                visit(callee)
            order.append(name)

        for name in self.functions:
            visit(name)
        return order

    # -- names that never change

    def _constants(self):
        """SIZE = 8, with nothing else that assigns SIZE, becomes 8 wherever it is read."""
        counts = {}
        values = {}
        for stmt in self.stmts:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                value = _value_of(stmt.value)
                if value is not None and stmt.targets[0].id not in values:
                    values[stmt.targets[0].id] = value
        for stmt in self.stmts:
            if isinstance(stmt, ast.FunctionDef):
                declared = {name for node in ast.walk(stmt) if isinstance(node, ast.Global) for name in node.names}
                for name in declared:
                    counts[name] = counts.get(name, 0) + 2
            else:
                for name in _stored_names([stmt]):
                    counts[name] = counts.get(name, 0) + 1
        fixed = {name: value for name, value in values.items() if counts.get(name) == 1 and name not in self.strings}
        # A block that sets a variable takes the variable itself: kitty.change_variable(score, 1).
        for stmt in self.stmts:
            for node in ast.walk(stmt):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and "variable" in node.func.attr:
                    for arg in [*node.args, *[item.value for item in node.keywords]]:
                        if isinstance(arg, ast.Name):
                            fixed.pop(arg.id, None)
                fixed.pop(_set_by_block(node), None)
        if not fixed:
            return
        for stmt in self.stmts:
            if isinstance(stmt, ast.FunctionDef):
                self._put_constants(stmt, fixed)
            elif not (isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id in fixed):
                _Replace({name: _const(value, stmt) for name, value in fixed.items()}).visit(stmt)

    def _put_constants(self, fn, fixed):
        """Names a function makes for itself hide the outer ones, in it and in the functions inside it."""
        hidden = set(_params(fn)) | {arg.arg for arg in (fn.args.vararg, fn.args.kwarg) if arg}
        for node in ast.walk(fn):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                hidden.add(node.id)
            elif isinstance(node, ast.arg):
                hidden.add(node.arg)
            elif isinstance(node, _SCOPES[:3]) and node is not fn:
                hidden.add(node.name)
        values = {name: value for name, value in fixed.items() if name not in hidden}
        if values:
            replace = _Replace({name: _const(value, fn) for name, value in values.items()})
            fn.body = [replace.visit(stmt) for stmt in fn.body]

    def _clean(self, stmts):
        out = []
        for stmt in stmts:
            for tool in (_Fold(), _Tidy(self.own_int)):
                if isinstance(stmt, list):
                    stmt = [piece for item in stmt for piece in Optimizer._listed(tool.visit(item))]
                else:
                    stmt = tool.visit(stmt)
            out.extend(Optimizer._listed(stmt))
        return out

    @staticmethod
    def _listed(found):
        return found if isinstance(found, list) else [found]

    # -- one function at a time, the ones it calls first

    def _improve(self, name):
        info = self.functions[name]
        fn = info.fn
        if info.has_nested or info.nonlocal_ or hasattr(fn, "kitty_yields"):
            return
        self.caller = info
        self.caller_locals = (set(info.params) | _stored_names(fn.body)) - info.globals
        warp = self._decorator(fn) is not None
        for _round in range(3):
            before = _size(fn.body)
            self.room = _FUNCTION_LIMIT - before
            if self.may_inline:
                fn.body = self._inline_block(fn.body, name)
            if warp:
                fn.body = self._unroll_block(fn.body, fn)
            fn.body = self._clean(fn.body)
            if _size(fn.body) == before:
                break
        fn.body = self._without_passes(fn.body) or [ast.copy_location(ast.Pass(), fn)]
        if info.globals:
            fn.body = [stmt for stmt in fn.body if not isinstance(stmt, ast.Global)]
            fn.body.insert(0, ast.copy_location(ast.Global(names=sorted(info.globals)), fn))
        ast.fix_missing_locations(fn)

    @staticmethod
    def _without_passes(stmts):
        kept = [stmt for stmt in stmts if not isinstance(stmt, ast.Pass)]
        return kept or stmts[:1]

    # -- writing functions out where they are called

    def _inlinable(self, name, caller):
        info = self.functions.get(name)
        if info is None or name == caller or name in self.cyclic or name in self.waiting:
            return False
        fn = info.fn
        if hasattr(fn, "kitty_yields"):
            return False  # calling it runs none of its code
        if self._decorator(fn) is None or info.has_nested or info.nonlocal_ or (self.own_int and self._boolean(name)):
            return False
        args = fn.args
        if args.vararg or args.kwarg or args.posonlyargs or args.kwonlyargs:
            return False
        if any(_value_of(item) is None and not (isinstance(item, ast.Constant) and isinstance(item.value, str)) for item in args.defaults):
            return False
        if any(isinstance(arg.annotation, ast.Name) and arg.annotation.id == "bool" for arg in args.args):
            return False
        if _has(fn.body, (*_LOOPS, *_COMPS, ast.Break, ast.Continue, ast.Raise, ast.Starred)):
            return False
        size = _size(fn.body)
        if size > (_INLINE_ONCE if self.sites.get(name, 0) <= 1 else _INLINE_SMALL):
            return False
        if self.caller_locals & (info.globals | self._read_globals(info)):
            return False  # the caller uses one of these names for something else
        returns = [node.value for node in _own_nodes(fn.body) if isinstance(node, ast.Return)]
        if any(value is None or isinstance(value, (ast.Tuple, ast.List, ast.Dict, ast.Set, *_COMPS)) for value in returns):
            return False
        if self._collection(name):
            return False
        kinds = {_boolean_expr(value) for value in returns if not _is_none(value)}
        if len(kinds) > 1:
            return False
        return self._tail_form(fn.body) is not None

    def _read_globals(self, info):
        own = set(info.params) | _stored_names(info.fn.body)
        return {node.id for node in _own_nodes(info.fn.body) if isinstance(node, ast.Name) and node.id not in own}

    def _maybe_list(self, value, info, seen=()):
        """A name or attribute that some statement gives a list, a dictionary, or a value this file cannot see."""
        label = value.id if isinstance(value, ast.Name) else value.attr
        if label in seen:
            return False
        if isinstance(value, ast.Name) and label in (set(info.params) | _stored_names(info.fn.body)) - info.globals:
            places = [info.fn]
            if label in info.params and any(
                isinstance(node, (ast.Subscript, ast.For, ast.Attribute))
                and getattr(getattr(node, "iter", None) or getattr(node, "value", None), "id", None) == label
                for node in ast.walk(info.fn)
            ):
                return True
        else:
            places = [
                stmt for stmt in self.stmts
                if isinstance(value, ast.Attribute) or not isinstance(stmt, ast.FunctionDef)
                or any(isinstance(node, ast.Global) and label in node.names for node in ast.walk(stmt))
            ]
        plain = (ast.Constant, ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.JoinedStr)
        for place in places:
            for node in ast.walk(place):
                if not isinstance(node, ast.Assign):
                    continue
                if not any(getattr(target, "id", getattr(target, "attr", None)) == label for target in node.targets):
                    continue
                given = node.value
                if isinstance(given, plain) or (isinstance(given, ast.Subscript) and not isinstance(given.slice, ast.Slice)):
                    continue
                if isinstance(given, ast.Call) and isinstance(given.func, ast.Name) and given.func.id in _PURE_CALLS:
                    continue
                callee = self._callee(given)
                if callee and callee not in seen and not self._collection(callee, (*seen, label, callee)):
                    continue
                if isinstance(given, (ast.Name, ast.Attribute)) and place is info.fn and not self._maybe_list(given, info, (*seen, label)):
                    continue
                return True
        return False

    def _tail_form(self, stmts):
        """The body with every return as the last thing on its path, or None when that needs a copy of the rest."""
        out = []
        for index, stmt in enumerate(stmts):
            if isinstance(stmt, ast.Global) or _is_docstring(stmt) or isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Return):
                out.append(stmt)
                return out
            if isinstance(stmt, ast.If) and _has([stmt], ast.Return):
                rest = stmts[index + 1:]
                body, orelse = stmt.body, stmt.orelse
                if rest and not _always_returns([stmt]):
                    if _always_returns(body):
                        orelse = [*orelse, *rest]
                    elif orelse and _always_returns(orelse):
                        body = [*body, *rest]
                    else:
                        return None
                body, orelse = self._tail_form(body), self._tail_form(orelse)
                if body is None or orelse is None:
                    return None
                out.append(ast.copy_location(
                    ast.If(test=stmt.test, body=body or [ast.copy_location(ast.Pass(), stmt)], orelse=orelse), stmt))
                return out
            if _has([stmt], ast.Return):
                return None
            out.append(stmt)
        return out

    def _inline_block(self, stmts, caller):
        out = []
        for stmt in stmts:
            for owner, field in _bodies(stmt):
                inner = self._inline_block(getattr(owner, field), caller)
                setattr(owner, field, inner or ([ast.copy_location(ast.Pass(), stmt)] if field == "body" else []))
            if self.room > 0 and not isinstance(stmt, _SCOPES):
                field = self._header(stmt)[0]
                before = _size(getattr(stmt, field)) if field and getattr(stmt, field) is not None else 0
                made = self._inline_statement(stmt, caller)
                # The bodies inside an if were counted on their own, so only its test is measured again.
                self.room -= sum(_size(getattr(part, field)) - before if part is stmt and before else _size(part)
                                 for part in made if part is not stmt or before)
                out.extend(made)
            else:
                out.append(stmt)
        return out

    @staticmethod
    def _header(stmt):
        """The one expression a statement works out before anything else happens, as (field, may put code before it)."""
        if isinstance(stmt, ast.Expr) and "wait_until" in (getattr(getattr(stmt.value, "func", None), key, None) for key in ("attr", "id")):
            return "value", False  # asked again and again, like the test of a while loop
        if isinstance(stmt, (ast.Assign, ast.AugAssign, ast.Expr, ast.Return)):
            return "value", True
        if isinstance(stmt, ast.If):
            return "test", True
        if isinstance(stmt, ast.For):
            return "iter", True
        if isinstance(stmt, ast.While):
            return "test", False
        return None, False

    def _ordered_calls(self, stmt, field):
        """This file's own functions called in a statement, in the order Kitty runs them.

        Each is (call, always runs, wants a condition).
        """
        found = []

        def visit(node, always, condition):
            if isinstance(node, _SCOPES):
                return
            if isinstance(node, _COMPS):
                for child in ast.iter_child_nodes(node):
                    visit(child, False, False)
                return
            if isinstance(node, ast.IfExp):
                visit(node.test, always, True)
                visit(node.body, False, condition)
                visit(node.orelse, False, condition)
                return
            if isinstance(node, ast.BoolOp):
                for index, value in enumerate(node.values):
                    visit(value, always and index == 0, True)
                return
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                visit(node.operand, always, True)
                return
            for child in ast.iter_child_nodes(node):
                visit(child, always, False)
            if hasattr(node, "kitty_gens") or isinstance(node, ast.Call) and (self._callee(node) or getattr(node.func, "attr", None) == "pop"):
                found.append((node, always, condition))

        if isinstance(stmt, ast.AugAssign):
            visit(stmt.target, True, False)
        # A function that returns another one's yes or no stays a yes-or-no function.
        visit(getattr(stmt, field), True, field == "test" or isinstance(stmt, ast.Return))
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                visit(target, True, False)
        return found

    def _inline_statement(self, stmt, caller):
        field, before = self._header(stmt)
        if field is None:
            return [stmt]
        calls = self._ordered_calls(stmt, field)
        if not calls or not any(self._inlinable(self._callee(call), caller) for call, _always, _cond in calls):
            return [stmt]
        prelude = []
        swaps = {}
        plans = []
        for call, always, condition in calls:
            name = self._callee(call)
            plans.append([call, name, always, condition, self._inlinable(name, caller)])
        for index, (call, name, always, condition, can) in enumerate(plans):
            _Swap(swaps).visit_children(call)
            if name is None or self._read_too_late(stmt, field, call, name):
                # Python reads something before this call that the call can change. Kitty keeps a copy when the
                # call stays where it is, so it stays, and so does everything after it.
                for later in plans[index + 1:]:
                    later[4] = later[4] and self._single_expression(later[1]) is not None and later is plans[-1]
                continue
            after = plans[index + 1:]
            reader = next((spot for spot, later in enumerate(after) if any(item is call for item in ast.walk(later[0]))), None)
            if reader is not None:
                after = after[:reader]  # once that call has its inputs, nothing reads this answer again
            quiet = all(later[4] and self._single_expression(later[1]) for later in after)
            if can and quiet:
                expr = self._as_expression(name, call)
                if expr is not None:
                    if _boolean_expr(expr) and not condition:
                        expr = ast.copy_location(ast.Call(func=_name("int", call), args=[expr], keywords=[]), call)
                    swaps[id(call)] = expr
                    continue
            if not before or not always:
                # It may run many times, or not at all, so it stays a call, and no later one may put code before it.
                for later in plans[index + 1:]:
                    later[4] = later[4] and self._single_expression(later[1]) is not None and later is plans[-1]
                continue
            whole = call is getattr(stmt, field)
            if can:
                if whole and isinstance(stmt, ast.Expr):
                    prelude.extend(self._as_statements(name, call, None))
                    return prelude
                target = None
                if (
                    whole and isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], (ast.Name, ast.Attribute)) and self._gives_value(name)
                ):
                    prelude.extend(self._as_statements(name, call, stmt.targets[0]))
                    return prelude
                if not self._gives_value(name):
                    continue
                target = self._temp(name)
                prelude.extend(self._as_statements(name, call, _name(target, call, True)))
            elif any(later[4] for later in plans[index + 1:]) and self._gives_value(name) and not self._collection(name):
                # A later call puts code before this statement, and this one has to run first.
                target = self._temp(name)
                prelude.append(_assign(target, call, call))
            else:
                if any(later[4] for later in plans[index + 1:]):
                    for later in plans[index + 1:]:
                        later[4] = False
                continue
            self.caller_locals.add(target)
            read = _name(target, call)
            if self._boolean(name) and condition:
                read = ast.copy_location(ast.Compare(left=read, ops=[ast.Eq()], comparators=[_const(1, call)]), call)
            swaps[id(call)] = read
        stmt = _Swap(swaps).visit(stmt)
        return [*prelude, stmt]

    def _looks_inside(self, node):
        """This reads a list, a dictionary, or the sprite, so a function that changes one can change the answer."""
        if isinstance(node, ast.Subscript):
            return isinstance(node.ctx, ast.Load)
        if isinstance(node, ast.Call):
            if getattr(node.func, "id", None) == "len":
                return not all(isinstance(arg, ast.Constant) for arg in node.args)
            return self._callee(node) is None and self._calls_out(node)
        if isinstance(node, ast.Compare):
            if any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                return True
            return any(
                isinstance(side, (ast.List, ast.Tuple, ast.Set))
                or isinstance(side, (ast.Name, ast.Attribute)) and self._maybe_list(side, self.caller)
                for side in (node.left, *node.comparators)
            )
        return False

    def _read_too_late(self, stmt, field, call, name):
        """The statement reads a name or an item before this call, and the call can change it."""
        writes = self.writes[name]
        if not writes:
            return False
        parts = [getattr(stmt, field)]
        if isinstance(stmt, ast.Assign):
            parts = [*parts, *stmt.targets]  # Python works out the right side first
        elif isinstance(stmt, ast.AugAssign):
            parts = [stmt.target, *parts]
        early = []

        def visit(node):
            """True once the call is reached. Its own inputs belong to it."""
            if node is call:
                return True
            for child in ast.iter_child_nodes(node):
                if visit(child):
                    return True
            early.append(node)
            return False

        for part in parts:
            if visit(part):
                break
        for node in early:
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in writes:
                return True
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and "." + node.attr in writes:
                return True
            if "[]" in writes and self._looks_inside(node):
                return True
        # x += f() reads x first.
        if isinstance(stmt, ast.AugAssign):
            label = getattr(stmt.target, "id", None) or "." + getattr(stmt.target, "attr", "")
            return label in writes or (isinstance(stmt.target, ast.Subscript) and "[]" in writes)
        return False

    def _temp(self, name):
        self.temps += 1
        return f"{name} answer {self.temps}"

    def _returns(self, name):
        return [node.value for node in _own_nodes(self.functions[name].fn.body) if isinstance(node, ast.Return)]

    def _gives_value(self, name):
        return bool(self._returns(name))

    def _collection(self, name, seen=()):
        """The function may hand back a list, a dictionary, or several values."""
        info = self.functions[name]
        values = list(self._returns(name))
        for value in values:
            if isinstance(value, ast.IfExp):
                values.extend([value.body, value.orelse])
            if isinstance(value, (ast.Tuple, ast.List, ast.Dict, ast.Set, *_COMPS)):
                return True
            if isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Slice):
                return True
            callee = self._callee(value)
            if callee and (callee in seen or self._collection(callee, (*seen, name, callee))):
                return True
            if isinstance(value, (ast.Name, ast.Attribute)) and self._maybe_list(value, info, seen):
                return True
        return False

    def _boolean(self, name):
        if self._decorator(self.functions[name].fn) == "boolean":
            return True
        values = [value for value in self._returns(name) if value is not None and not _is_none(value)]
        return bool(values) and all(_boolean_expr(value) for value in values)

    def _single_expression(self, name):
        """The expression of a function that is only `return expression` and changes nothing, or None."""
        body = [
            stmt for stmt in self.functions[name].fn.body
            if not isinstance(stmt, (ast.Global, ast.Pass)) and not _is_docstring(stmt)
        ]
        if len(body) != 1 or not isinstance(body[0], ast.Return) or body[0].value is None:
            return None
        for node in ast.walk(body[0].value):
            if isinstance(node, ast.Call) and (self._callee(node) or self._calls_out(node)):
                return None
            if isinstance(node, (*_COMPS, ast.Lambda, ast.IfExp)):
                return None
        return body[0].value

    def _arguments(self, name, call):
        """Parameter -> expression for this call, or None when the call is not a plain one."""
        info = self.functions[name]
        params = info.params
        if any(isinstance(arg, ast.Starred) for arg in call.args) or any(item.arg is None for item in call.keywords):
            return None
        if len(call.args) > len(params):
            return None
        found = dict(zip(params, call.args))
        for item in call.keywords:
            if item.arg in found or item.arg not in params:
                return None
            found[item.arg] = item.value
        defaults = info.fn.args.defaults
        for param, value in zip(params[len(params) - len(defaults):], defaults):
            found.setdefault(param, value)
        if set(found) != set(params):
            return None
        return {param: found[param] for param in params}

    @staticmethod
    def _simple(node):
        return isinstance(node, ast.Constant) or _value_of(node) is not None or (
            isinstance(node, ast.Name) or (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)))

    def _harmless(self, node):
        return not any(isinstance(item, ast.Call) and (self._callee(item) or self._calls_out(item)) for item in ast.walk(node))

    def _as_expression(self, name, call):
        expr = self._single_expression(name)
        args = self._arguments(name, call)
        if expr is None or args is None:
            return None
        used = {}
        for node in ast.walk(expr):
            if isinstance(node, ast.Name):
                used[node.id] = used.get(node.id, 0) + 1
        for param, value in args.items():
            if self._simple(value):
                continue
            if used.get(param, 0) != 1 or not self._harmless(value):
                return None
        return _Replace(args).visit(copy.deepcopy(expr))

    def _as_statements(self, name, call, target):
        """The function's statements for this call. target is the name that gets its answer, or None."""
        info = self.functions[name]
        args = self._arguments(name, call)
        if args is None:
            return [self._put(target, call, call) if target is not None else ast.copy_location(ast.Expr(value=call), call)]
        body = copy.deepcopy(self._tail_form(info.fn.body))
        stored = _stored_names(body)
        own = (set(info.params) | stored) - info.globals
        renames = {local: f"{name} {local}" for local in own}
        values = {}
        setup = []
        writes = self.writes[name]
        for param, value in args.items():
            if param not in stored:
                if self._simple(value):
                    key = getattr(value, "id", None) or ("." + value.attr if isinstance(value, ast.Attribute) else None)
                    if key is None or key not in writes:
                        values[param] = value
                        continue
                elif self._harmless(value) and self._used_first(body, param):
                    values[param] = value
                    continue
            setup.append(_assign(renames[param], value, call))
        answer = self._answer_local(info, body, target, args)
        if answer is not None:
            renames[answer] = target.id
            body.pop()
            target = None
        replace = _Replace(values, renames)
        body = [replace.visit(stmt) for stmt in body]
        self.caller_locals |= set(renames.values())
        self.caller.globals |= info.globals
        if answer is not None:
            return [*setup, *body]
        return [*setup, *self._answers(body, target, self._boolean(name), call)]

    def _answer_local(self, info, body, target, args):
        """The local that holds the answer all along, when it can be the caller's variable instead of a copy."""
        if not isinstance(target, ast.Name) or not body or not isinstance(body[-1], ast.Return):
            return None
        value = body[-1].value
        if not isinstance(value, ast.Name) or value.id in info.globals or value.id in info.params:
            return None
        if value.id not in _stored_names(body) or _has(body[:-1], ast.Return):
            return None
        # The caller's variable must not be read or changed by the function in the meantime.
        used = {node.id for stmt in body for node in ast.walk(stmt) if isinstance(node, ast.Name)}
        used |= {node.id for arg in args.values() for node in ast.walk(arg) if isinstance(node, ast.Name)}
        for stmt in body:
            for node in ast.walk(stmt):
                callee = self._callee(node)
                if callee and (target.id in self.writes[callee] or target.id in self._reach_reads(callee)):
                    return None
        return None if target.id in used else value.id

    def _reach_reads(self, name):
        """Names that a function, or anything it calls, reads."""
        seen, stack, found = set(), [name], set()
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(self.edges[current])
            found |= {node.id for node in ast.walk(self.functions[current].fn) if isinstance(node, ast.Name)}
        return found

    def _used_first(self, body, param):
        """The parameter is read once, by the first statement, before anything can change."""
        if not body or self._reads([body[0]], param) != self._reads(body, param) or self._reads(body, param) != 1:
            return self._reads(body, param) == 0
        first = body[0]
        field, _before = self._header(first)
        if field is None or isinstance(first, (ast.For, ast.While)):
            return False
        looked_at = [getattr(first, field), *(first.targets if isinstance(first, ast.Assign) else [])]
        if isinstance(first, ast.AugAssign):
            return False
        if any(not self._harmless(node) for node in looked_at):
            # The one call may be list.append, whose own input is worked out first.
            value = first.value if isinstance(first, ast.Expr) else None
            if not (isinstance(value, ast.Call) and not self._callee(value) and all(self._harmless(arg) for arg in value.args)):
                return False
        for node in looked_at:
            for item in ast.walk(node):
                if isinstance(item, (ast.BoolOp, ast.IfExp, *_COMPS)) and self._reads([item], param):
                    return False
        return sum(self._reads([node], param) for node in looked_at) == 1

    @staticmethod
    def _reads(nodes, name):
        return sum(1 for item in nodes for node in ast.walk(item) if isinstance(node, ast.Name) and node.id == name)

    def _answers(self, stmts, target, boolean, source):
        """Turn each return at the end of a path into target = value."""
        out = []
        for stmt in stmts:
            if isinstance(stmt, ast.Return):
                value = stmt.value
                if target is None:
                    if not self._harmless(value):
                        out.append(ast.copy_location(ast.Expr(value=value), stmt) if isinstance(value, ast.Call) else _assign(self._temp("unused"), value, stmt))
                    break
                if boolean and not _is_none(value):
                    if isinstance(value, ast.Constant):
                        value = _const(int(bool(value.value)), stmt)
                    else:
                        value = ast.copy_location(ast.Call(func=_name("int", stmt), args=[value], keywords=[]), stmt)
                out.append(self._put(target, value, stmt))
                return out
            if isinstance(stmt, ast.If) and _has([stmt], ast.Return):
                body = self._answers(stmt.body, target, boolean, source)
                orelse = self._answers(stmt.orelse, target, boolean, source)
                out.append(ast.copy_location(
                    ast.If(test=stmt.test, body=body or [ast.copy_location(ast.Pass(), stmt)], orelse=orelse), stmt))
                return out
            out.append(stmt)
        if target is not None:
            out.append(self._put(target, _const("None", source), source))  # no return ran
        return out

    @staticmethod
    def _put(target, value, source):
        return ast.copy_location(ast.Assign(targets=[copy.deepcopy(target)], value=value), source)

    # -- short loops written out in full

    def _unroll_block(self, stmts, fn):
        out = []
        for stmt in stmts:
            for owner, field in _bodies(stmt):
                setattr(owner, field, self._unroll_block(getattr(owner, field), fn))
            out.extend(self._unroll(stmt, fn) or [stmt])
        return out

    def _unroll(self, stmt, fn):
        if not isinstance(stmt, ast.For) or stmt.orelse or not isinstance(stmt.target, ast.Name):
            return None
        call = stmt.iter
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "range") or call.keywords:
            return None
        bounds = [_value_of(arg) for arg in call.args]
        if not 1 <= len(bounds) <= 3 or any(not isinstance(value, int) for value in bounds) or (len(bounds) == 3 and not bounds[2]):
            return None
        passes = range(*bounds)
        if not 1 <= len(passes) <= _UNROLL_PASSES or len(passes) * _size(stmt.body) > _UNROLL_SIZE:
            return None
        name = stmt.target.id
        if name in self.caller.globals or name in _stored_names(stmt.body):
            return None
        if self._leaves_loop(stmt.body) or _has(stmt.body, (*_SCOPES, *_COMPS, ast.Global)):
            return None
        out = []
        for number in passes:
            replace = _Replace({name: _const(number, stmt)})
            out.extend(replace.visit(copy.deepcopy(item)) for item in stmt.body)
        if self._reads([fn], name) > self._reads([stmt], name):
            out.append(_assign(name, _const(passes[-1], stmt), stmt))
        return out

    def _leaves_loop(self, stmts):
        for stmt in stmts:
            if isinstance(stmt, (ast.Break, ast.Continue)):
                return True
            if isinstance(stmt, (ast.For, ast.While)):
                continue
            if any(self._leaves_loop(getattr(owner, field)) for owner, field in _bodies(stmt)):
                return True
        return False

    # -- long if/elif chains

    def _search(self, stmts):
        out = []
        for stmt in stmts:
            if isinstance(stmt, ast.If):
                found = self._search_chain(stmt)
                if found is not None:
                    out.extend(found)
                    continue
            for owner, field in _bodies(stmt):
                setattr(owner, field, self._search(getattr(owner, field)))
            out.append(stmt)
        return out

    def _case(self, test):
        """(key of the value, number) for `value == number`, else None."""
        if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            return None
        for value, other in ((test.left, test.comparators[0]), (test.comparators[0], test.left)):
            number = _value_of(other)
            if number is not None and isinstance(value, (ast.Name, ast.Attribute)) and self._simple(value):
                return ast.dump(value), value, number
        return None

    def _search_chain(self, stmt):
        cases = []
        subject = None
        node = stmt
        while True:
            case = self._case(node.test)
            if case is None or (subject is not None and case[0] != subject) or any(case[2] == number for number, _body in cases):
                rest = [node]
                break
            subject = case[0]
            subject_node = case[1]
            cases.append((case[2], node.body))
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                node = node.orelse[0]
                continue
            rest = node.orelse
            break
        if len(cases) < _SEARCH_CASES:
            return None
        cases = [(number, self._search(body)) for number, body in cases]
        rest = self._search(rest)
        rest = [item for item in rest if not isinstance(item, ast.Pass)]
        small = _size(rest) <= 8 and not _has(rest, (ast.If, *_LOOPS))
        self.temps += 1
        miss = f".miss{self.temps}"

        def otherwise():
            if not rest:
                return []
            return copy.deepcopy(rest) if small else [_assign(miss, _const(1, stmt), stmt)]

        def tree(part):
            if len(part) <= 2:
                branch = otherwise()
                for number, body in reversed(part):
                    test = ast.Compare(left=copy.deepcopy(subject_node), ops=[ast.Eq()], comparators=[_const(number, stmt)])
                    branch = [ast.copy_location(ast.If(test=ast.copy_location(test, stmt), body=body, orelse=branch), body[0])]
                return branch
            middle = len(part) // 2
            test = ast.Compare(left=copy.deepcopy(subject_node), ops=[ast.Lt()], comparators=[_const(part[middle][0], stmt)])
            return [ast.copy_location(
                ast.If(test=ast.copy_location(test, stmt), body=tree(part[:middle]), orelse=tree(part[middle:])), stmt)]

        found = tree(sorted(cases, key=lambda case: case[0]))
        if rest and not small:
            test = ast.Compare(left=_name(miss, stmt), ops=[ast.Eq()], comparators=[_const(1, stmt)])
            found = [
                _assign(miss, _const(0, stmt), stmt), *found,
                ast.copy_location(ast.If(test=ast.copy_location(test, stmt), body=rest, orelse=[]), stmt),
            ]
        return found

    # -- functions nothing calls any more

    def _drop_unused(self):
        """A function that was written out everywhere has no caller left."""
        changed = True
        while changed:
            changed = False
            used = set()
            for stmt in self.stmts:
                for node in ast.walk(stmt):
                    if isinstance(node, ast.Name) and not (isinstance(stmt, ast.FunctionDef) and stmt.name == node.id):
                        used.add(node.id)
                    used.update(getattr(node, "kitty_gens", ()))
            for name, info in list(self.functions.items()):
                if self.sites.get(name) and name not in used and self._decorator(info.fn) is not None and name not in self.strings:
                    self.stmts[:] = [stmt for stmt in self.stmts if stmt is not info.fn]
                    del self.functions[name]
                    changed = True


class _Swap(ast.NodeTransformer):
    """Replace exact nodes, found by identity."""

    def __init__(self, swaps):
        self.swaps = swaps

    def visit(self, node):
        if id(node) in self.swaps:
            return self.swaps[id(node)]
        if isinstance(node, ast.stmt) and _bodies(node):
            # The statements inside were done on their own.
            for field in ("test", "iter", "target"):
                if isinstance(getattr(node, field, None), ast.AST):
                    setattr(node, field, self.visit(getattr(node, field)))
            return node
        return self.generic_visit(node)

    def visit_children(self, node):
        self.generic_visit(node)


def optimize(stmts, **options):
    """Rewrite one sprite's statements so they take fewer blocks to run."""
    return Optimizer(list(stmts), **options).run()


# ------------------------------------------------------------------ what the compiler asks

LIST_METHODS = {"append", "extend", "insert", "remove", "pop", "clear", "index", "add", "discard"}
DICT_METHODS = {"get", "pop", "update", "clear"}


class _Scope:
    def __init__(self, fn, parent, receiver):
        self.fn = fn
        self.parent = parent
        args = fn.args
        self.params = [arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
        self.extra = {arg.arg for arg in (args.vararg, args.kwarg) if arg}
        self.own_params = self.params[1:] if receiver and parent is None and self.params else self.params
        body = fn.body if isinstance(fn.body, list) else [fn.body]
        self.outer = set()
        for node in _own_nodes(body):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                self.outer.update(node.names)
        self.names = (set(self.params) | self.extra | _stored_names(body)) - self.outer
        for node in _own_nodes(body):
            if isinstance(node, _COMPS):
                for gen in node.generators:
                    self.names |= {item.id for item in ast.walk(gen.target) if isinstance(item, ast.Name)}


class Plan:
    """Facts about one sprite's code that hold for every run of it.

    A name is written as a key: (None, name) for a sprite variable or a self attribute, and
    (id of the function, name) for a local.
    """

    def __init__(self, functions, scripts, declared, receiver=None, strings=(), open_methods=(), list_slot=None, variable_slot=None,
                 waits_on=(), unknown_vars=(), grids=None):
        self.grids = grids  # comp.py's notes on grids whose rows are not all written out
        self.functions = list(functions)
        self.scripts = list(scripts)
        self.declared = declared
        self.receiver = receiver
        self.strings = set(strings)
        self.open_methods = set(open_methods)
        self.list_slot = list_slot or (lambda call, index: False)
        self.variable_slot = variable_slot or (lambda call, index: False)
        self.unknown_vars = set(unknown_vars)
        self.by_name = {}
        self.scopes = {}
        self.parents = {}
        self.where = {}
        self.uses = {}
        self.calls = []
        self._alive = []  # what is known about a node is stored by its id, so no node may be thrown away
        for fn in self.functions:
            self.by_name.setdefault(fn.name, []).append(fn)
        for fn in self.functions:
            self._enter(fn, None)
        for stmt in self.scripts:
            self._index(stmt, None, None)
        self.framed = self._find_framed(set(waits_on))
        self._choose_lists()
        self._find_lows()
        # Only code with a bitwise operator asks which bits a number can have.
        code = [*self.functions, *self.scripts]
        self.bits = _Bits(self) if any(type(getattr(node, "op", None)) in BIT_MATH for item in code for node in ast.walk(item)) else None

    # -- reading the code

    def _enter(self, fn, parent):
        scope = _Scope(fn, parent, self.receiver)
        self.scopes[id(fn)] = scope
        for item in fn.body if isinstance(fn.body, list) else [fn.body]:
            self._index(item, None, scope)

    def _index(self, node, parent, scope):
        self._alive.append(node)
        self.parents[id(node)] = parent
        self.where[id(node)] = scope
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            self._enter(node, scope)
            return
        key = self.key(node, scope)
        if key is not None:
            self.uses.setdefault(key, []).append(node)
        if isinstance(node, ast.Call):
            self.calls.append(node)
        for child in ast.iter_child_nodes(node):
            self._index(child, node, scope)

    def key(self, node, scope):
        if isinstance(node, ast.Name):
            while scope is not None:
                if node.id in scope.names:
                    return id(scope.fn), node.id
                scope = scope.parent
            # In a class, a bare name belongs to the file and self.name to the sprite.
            return ("file" if self.receiver else None), node.id
        if self.receiver and isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == self.receiver:
            return None, node.attr
        return None

    def callee(self, call):
        """The function of this file that a call runs, or None."""
        func = call.func
        found = []
        if self.receiver:
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == self.receiver:
                found = self.by_name.get(func.attr, [])
        elif isinstance(func, ast.Name) and self.key(func, self.where.get(id(call))) == (None, func.id):
            found = self.by_name.get(func.id, [])
        return found[0] if len(found) == 1 and not hasattr(found[0], "kitty_async") else None

    def _asked(self, node):
        """The functions with yield that a node asks for a value."""
        return [fn for name in getattr(node, "kitty_gens", ()) for fn in self.by_name.get(name, [])]

    def _known_name(self, func):
        label = getattr(func, "attr", getattr(func, "id", None))
        return label in self.by_name

    def bound(self, fn, call):
        """Parameter -> argument for a call, or None when it uses *, **, or something unusual."""
        scope = self.scopes[id(fn)]
        if any(isinstance(arg, ast.Starred) for arg in call.args) or any(item.arg is None for item in call.keywords):
            return None
        if scope.extra or len(call.args) > len(scope.own_params):
            return None
        found = dict(zip(scope.own_params, call.args))
        for item in call.keywords:
            found[item.arg] = item.value
        return found

    # -- functions that can be running twice at once

    def _find_framed(self, waits_on):
        """Functions that call themselves or wait, and everything that calls a waiting one. Their locals stay per call."""
        edges, waiting = {}, set()
        for fn in self.functions:
            calls = set()
            for node in ast.walk(fn):
                calls.update(id(asked) for asked in self._asked(node))
                if isinstance(node, ast.Call):
                    callee = self.callee(node)
                    if callee is not None:
                        calls.add(id(callee))
                    label = getattr(node.func, "attr", getattr(node.func, "id", None))
                    owner = getattr(getattr(node.func, "value", None), "id", None)
                    if label in _WAITS or owner in waits_on or hasattr(node, "kitty_wait"):
                        waiting.add(id(fn))
            if any(isinstance(item, ast.Call) and item.keywords for item in fn.decorator_list):
                waiting.add(id(fn))  # @kitty.block(warp=False)
            edges[id(fn)] = calls
        changed = True
        while changed:
            changed = False
            for name, calls in edges.items():
                if name not in waiting and calls & waiting:
                    waiting.add(name)
                    changed = True

        def reaches(start):
            seen, stack = set(), list(edges.get(start, ()))
            while stack:
                name = stack.pop()
                if name == start:
                    return True
                if name not in seen:
                    seen.add(name)
                    stack.extend(edges.get(name, ()))
            return False

        nested = {key for key, scope in self.scopes.items() if scope.parent is not None}
        scripts = {id(fn) for fn in self.functions if self._is_script(fn)}
        makers = {id(fn) for fn in self.functions if hasattr(fn, "kitty_yields")}
        return (waiting - scripts) | {name for name in edges if reaches(name)} | nested | makers

    @staticmethod
    def _is_script(fn):
        """An event script. Scratch starts it over instead of running it twice."""
        for decorator in fn.decorator_list:
            node = decorator.func if isinstance(decorator, ast.Call) else decorator
            if getattr(node, "attr", getattr(node, "id", None)) in {"block", "number", "boolean"}:
                return False
        return bool(fn.decorator_list)

    # -- lists that can be plain Scratch lists

    def _choose_lists(self):
        self.direct = {}
        self.shapes = {}
        self.aliases = {}
        kinds = {}
        for name, value in self.declared.items():
            kind = value[0]
            if kind in {"list", "dict"}:
                kinds[(None, name)] = kind
                self.shapes[(None, name)] = value[1]
        for scope in self.scopes.values():
            if id(scope.fn) in self.framed or not isinstance(scope.fn, ast.FunctionDef):
                continue
            for name in scope.names - set(scope.params) - scope.extra:
                kind, shape = self._local_kind((id(scope.fn), name))
                if kind:
                    kinds[(id(scope.fn), name)] = kind
                    self.shapes[(id(scope.fn), name)] = shape
        self.kinds = kinds
        good = {key for key in kinds if self._uses_fit(key, kinds[key], self.shapes[key])}
        if self.grids is not None:
            good -= self.grids.grow | self.grids.loose  # their sizes are only known when they run
        # A parameter that always receives the same list is another name for it.
        sources = {}
        for call in self.calls:
            fn = self.callee(call)
            if fn is None:
                if self._known_name(call.func):
                    sources[None] = True
                continue
            found = self.bound(fn, call)
            for param in self.scopes[id(fn)].own_params:
                key = (id(fn), param)
                value = found.get(param) if found is not None else None
                sources.setdefault(key, []).append(self.key(value, self.where.get(id(call))) if value is not None else None)
        params = {(id(scope.fn), name) for scope in self.scopes.values() for name in scope.own_params}
        aliases = {}
        changed = True
        while changed:
            changed = False
            for key in params - set(aliases):
                found = {aliases.get(source, source) for source in sources.get(key, [None])}
                if len(found) != 1:
                    continue
                target = next(iter(found))
                if target in good and target[0] is None:
                    aliases[key] = target
                    changed = True
        # Each pass can rule out a list, and with it the parameters that stood for it.
        while True:
            bad = set()
            for key, target in list(aliases.items()):
                fits = target in good and self._uses_fit(key, kinds[target], self.shapes[target], param=True)
                name_open = self.receiver and self.scopes[key[0]].fn.name in self.open_methods
                if not fits or name_open or self._rebound_during(key[0], target):
                    del aliases[key]
                    bad.add(target)
            for key in list(good):
                for node in self.uses.get(key, []):
                    param = self._param_of(node)
                    if param is not None and aliases.get(param) != key:
                        bad.add(key)
            for param, target in list(aliases.items()):
                for node in self.uses.get(param, []):
                    other = self._param_of(node)
                    if other is not None and aliases.get(other) != target:
                        bad.add(target)
            if not bad & good and all(target in good for target in aliases.values()):
                break
            good -= bad
            for key in [key for key, target in aliases.items() if target not in good]:
                del aliases[key]
        self.direct = {key: kinds[key] for key in good}
        self.aliases = aliases

    def _param_of(self, node):
        """The parameter this node is handed to, when its parent is a call of one of this file's functions."""
        parent = self.parents.get(id(node))
        if isinstance(parent, ast.keyword):
            call, label = self.parents.get(id(parent)), parent.arg
        elif isinstance(parent, ast.Call) and node is not parent.func:
            call, label = parent, None
        else:
            return None
        fn = self.callee(call)
        if fn is None:
            return None
        found = self.bound(fn, call)
        if found is None:
            return id(fn), None
        for param, value in found.items():
            if value is node:
                return id(fn), param
        return id(fn), label

    def _rebound_during(self, fn_id, target):
        """The list gets a new value while a function that holds it as a parameter may be running."""
        rebinds = set()
        for node in self.uses.get(target, []):
            if isinstance(getattr(node, "ctx", None), ast.Store):
                scope = self.where.get(id(node))
                while scope is not None and scope.parent is not None:
                    scope = scope.parent
                rebinds.add(id(scope.fn) if scope is not None else None)
        if not rebinds:
            return False
        if hasattr(self.scopes[fn_id].fn, "kitty_yields"):
            return True  # it can go on much later
        seen, stack = set(), [fn_id]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            for node in ast.walk(self.scopes[current].fn):
                stack.extend(id(asked) for asked in self._asked(node))
                if isinstance(node, ast.Call):
                    label = getattr(node.func, "attr", getattr(node.func, "id", None))
                    if label in _WAITS or hasattr(node, "kitty_wait"):
                        return True  # another script gets a turn
                    callee = self.callee(node) if id(node) in self.where else None
                    if callee is not None:
                        stack.append(id(callee))
        return bool(rebinds & seen)

    def _local_kind(self, key):
        kinds = set()
        shapes = set()
        for node in self.uses.get(key, []):
            if not isinstance(node.ctx, ast.Store):
                continue
            parent = self.parents.get(id(node))
            if isinstance(parent, ast.AugAssign):
                continue
            if not isinstance(parent, ast.Assign) or len(parent.targets) != 1 or parent.targets[0] is not node:
                return None, ()
            value = parent.value
            if isinstance(value, ast.Dict):
                kinds.add("dict")
            elif isinstance(value, (ast.List, ast.ListComp)):
                kinds.add("list")
                shapes.add(self._shape(value))
            else:
                return None, ()
        if len(kinds) != 1 or len(shapes) > 1 or None in shapes:
            return None, ()
        return kinds.pop(), (shapes.pop() if shapes else ())

    def _shape(self, node):
        """() for a flat list, (rows, columns, ...) for a grid whose sizes are all in the code, None for anything else."""
        if self.grids is not None and id(node) in self.grids.fixed:
            return self.grids.fixed[id(node)]
        if not isinstance(node, ast.List):
            return ()
        nested = [isinstance(item, (ast.List, ast.Tuple)) for item in node.elts]
        if not any(nested):
            return () if not any(isinstance(item, ast.Starred) for item in node.elts) else None
        if not all(nested):
            return None
        inner = {self._shape(ast.List(elts=item.elts, ctx=ast.Load())) for item in node.elts}
        widths = {len(item.elts) for item in node.elts}
        if len(inner) != 1 or len(widths) != 1 or None in inner:
            return None
        deeper = inner.pop()
        return (len(node.elts), *(deeper or (widths.pop(),)))

    def _uses_fit(self, key, kind, shape, param=False):
        return all(self._use_fits(node, key, kind, shape, param) for node in self.uses.get(key, []))

    def _use_fits(self, node, key, kind, shape, param):
        parent = self.parents.get(id(node))
        flat = not shape
        if isinstance(parent, ast.keyword):
            return self._param_of(node) is not None
        if isinstance(parent, ast.Subscript) and parent.value is node:
            if isinstance(parent.slice, ast.Slice):
                return kind == "list" and flat and isinstance(parent.ctx, ast.Load)
            if kind == "dict" or flat:
                above = self.parents.get(id(parent))
                return kind == "dict" or not (isinstance(above, ast.Subscript) and above.value is parent) and not isinstance(parent.slice, ast.Tuple)
            depth, top = 0, parent
            while isinstance(top, ast.Subscript) and not isinstance(top.slice, ast.Slice):
                depth += len(top.slice.elts) if isinstance(top.slice, ast.Tuple) else 1
                above = self.parents.get(id(top))
                if not (isinstance(above, ast.Subscript) and above.value is top):
                    break
                top = above
            if depth == len(shape):
                return True
            above = self.parents.get(id(top))
            return depth < len(shape) and isinstance(above, ast.Call) and getattr(above.func, "id", None) == "len"
        if isinstance(parent, ast.Attribute) and parent.value is node:
            call = self.parents.get(id(parent))
            methods = DICT_METHODS if kind == "dict" else LIST_METHODS
            if not (isinstance(call, ast.Call) and call.func is parent and parent.attr in methods):
                return False
            return flat and not any(self.key(arg, self.where.get(id(node))) == key for arg in call.args)
        if isinstance(parent, ast.Call):
            if node is parent.func:
                return False
            if self._param_of(node) is not None:
                return True  # decided by what the function does with it
            func = parent.func
            if isinstance(func, ast.Name) and func.id == "len":
                return True
            if not flat:
                return False
            above = self.parents.get(id(parent))
            if isinstance(func, ast.Name) and func.id in {"enumerate", "zip"}:
                return kind == "list" and isinstance(above, ast.For) and above.iter is parent
            if isinstance(func, ast.Name) and func.id == "list":
                return kind == "list" and isinstance(above, ast.Assign) and above.value is parent and len(parent.args) == 1
            if isinstance(func, ast.Attribute) and func.attr in {"extend", "update"}:
                return True
            if isinstance(func, ast.Attribute) and func.attr == "append" and self.grids is not None:
                return self.key(func.value, self.where.get(id(node))) in self.grids.grow  # a row is copied in
            if isinstance(func, ast.Attribute) and func.attr == "join":
                return kind == "list"
            return kind == "list" and node in parent.args and self.list_slot(parent, parent.args.index(node))
        if isinstance(parent, (ast.For, ast.comprehension)):
            return parent.iter is node and flat
        if isinstance(parent, ast.Compare):
            for op, other in zip(parent.ops, parent.comparators):
                if other is node:
                    return flat and isinstance(op, (ast.In, ast.NotIn))
            return False
        if isinstance(parent, ast.AugAssign):
            if parent.target is node:
                return (
                    not param and kind == "list" and flat and isinstance(parent.op, ast.Add)
                    and isinstance(parent.value, (ast.List, ast.Name)) and self.key(parent.value, self.where.get(id(node))) != key
                )
            other = self.key(parent.target, self.where.get(id(node)))
            return kind == "list" and flat and other in self.kinds and self.kinds[other] == "list"
        if isinstance(parent, ast.Assign):
            if parent.value is node:
                return kind == "list" and flat and isinstance(parent.targets[0], (ast.Tuple, ast.List))
            if param or len(parent.targets) != 1 or parent.targets[0] is not node:
                return False
            value = parent.value
            if any(self.key(item, self.where.get(id(node))) == key for item in ast.walk(value)):
                return False
            if any(self._asked(item) or isinstance(item, ast.Call) and self.callee(item) for item in ast.walk(value)):
                return False  # the call could read the list, which is already empty by then
            if kind == "dict":
                return isinstance(value, ast.Dict)
            if isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Slice):
                other = self.key(value.value, self.where.get(id(node)))
                return flat and other in self.kinds and self.kinds[other] == "list"
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "list":
                return flat and len(value.args) == 1 and isinstance(value.args[0], ast.Name)
            if isinstance(value, ast.ListComp):
                return self._shape(value) == tuple(shape) and not (flat and isinstance(value.elt, (ast.List, ast.Tuple)))
            return isinstance(value, ast.List) and self._shape(value) == tuple(shape)
        return False

    def is_direct(self, name, fn=None):
        return (id(fn) if fn is not None else None, name) in self.direct

    def shape_of(self, name, fn=None):
        return self.shapes.get((id(fn) if fn is not None else None, name), ())

    def alias(self, fn, param):
        """The sprite's list that this parameter always is, or None."""
        target = self.aliases.get((id(fn), param))
        return target[1] if target else None

    # -- the lowest value each number can have

    _LOWEST = -8  # below this, a number is taken to have no lowest value
    _MOST = 2 ** 40  # a number that can have this bit is taken to have any
    _NONE = math.inf  # the lowest value of a name that never gets one
    _ANY = -math.inf  # nothing is known, or it may be text
    _join = staticmethod(lambda values: min(values, default=math.inf))

    def _lower(self, key, value):
        """Note that key can be as low as value."""
        if key is None:
            return
        if value < self._LOWEST:
            value = -math.inf
        if value < self.low.get(key, math.inf):
            self.low[key] = value
            self._changed = True

    def _find_lows(self):
        """Start with no values at all, then lower each name's bound to what every assignment allows, until none changes."""
        self.low = {}
        self.sure = {}
        self._find_guards()
        unknown = self._ANY
        for name, value in self.declared.items():
            if value[0] == "value":
                self._lower((None, name), self._constant_low(value[1]))
            if value[0] == "list":
                self._lower((None, name, "items"), self._join([self._constant_low(item) for item in value[2]]))
        for key in self.uses:
            if key[0] is None and (key[1] in self.strings or key[1] in self.unknown_vars):
                self._lower(key, unknown)
                self._lower((*key, "items"), unknown)
            if key[0] is None and key[1] not in self.declared:
                self._lower((*key, "items"), unknown)
        for scope in self.scopes.values():
            if isinstance(scope.fn, ast.Lambda) or scope.parent is not None or scope.fn.name in self.open_methods \
                    or len(self.by_name.get(scope.fn.name, [])) != 1:
                for name in scope.params:
                    self._lower((id(scope.fn), name), unknown)
            for name in scope.extra:
                self._lower((id(scope.fn), name), unknown)
            body = scope.fn.body if isinstance(scope.fn.body, list) else [scope.fn.body]
            for node in _own_nodes(body):
                if isinstance(node, ast.ExceptHandler) and node.name:
                    self._lower(self.key(ast.Name(id=node.name, ctx=ast.Load()), scope), unknown)
        for call in self.calls:
            for index, arg in enumerate(call.args):
                if self.variable_slot(call, index):
                    self._lower(self.key(arg, self.where.get(id(call))), unknown)
            if self.callee(call) is None and self._known_name(call.func):
                for fn in self.by_name[getattr(call.func, "attr", getattr(call.func, "id", None))]:
                    for name in self.scopes[id(fn)].params:
                        self._lower((id(fn), name), unknown)
        self._changed = True
        while self._changed:
            self._changed = False
            for key, nodes in self.uses.items():
                for node in nodes:
                    if isinstance(node.ctx, ast.Store):
                        self._lower(key, self._stored_low(node, key))
                    self._items_lower(node, key)
            for call in self.calls:
                fn = self.callee(call)
                if fn is None:
                    continue
                found = self.bound(fn, call)
                for name in self.scopes[id(fn)].own_params:
                    if found is None:
                        self._lower((id(fn), name), unknown)
                    elif name in found:
                        self._lower((id(fn), name), self.lowest(found[name], self.where.get(id(call))))
            for scope in self.scopes.values():
                if isinstance(scope.fn, ast.Lambda):
                    continue
                args = scope.fn.args
                named = [*args.posonlyargs, *args.args]
                pairs = [*zip(named[len(named) - len(args.defaults):], args.defaults), *zip(args.kwonlyargs, args.kw_defaults)]
                for arg, default in pairs:
                    if default is not None:
                        self._lower((id(scope.fn), arg.arg), self.lowest(default, None))
                for node in _own_nodes(scope.fn.body):
                    if isinstance(node, ast.Return):
                        self._lower((id(scope.fn), None, "answer"), unknown if node.value is None else self.lowest(node.value, scope))

    @staticmethod
    def _constant_low(value):
        if isinstance(value, bool):
            return 0
        return value if isinstance(value, (int, float)) else -math.inf

    # A test such as while j >= 0 says how low j is inside it, until something changes j.

    def _find_guards(self):
        for scope in self.scopes.values():
            if isinstance(scope.fn, ast.FunctionDef):
                self._guard_block(scope.fn.body, scope)
        self._guard_block(self.scripts, None)

    def _guard_block(self, stmts, scope):
        for stmt in stmts:
            if isinstance(stmt, _SCOPES[:3]):
                continue
            for node in _own_nodes(stmt):
                if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And) and not self._calls_functions(node):
                    for index, value in enumerate(node.values):
                        for key, bound in self._bounds(value, scope):
                            for later in node.values[index + 1:]:
                                self._mark_sure([later], key, bound, scope)
            if isinstance(stmt, (ast.If, ast.While)):
                for key, bound in self._bounds(stmt.test, scope):
                    for inner in stmt.body:
                        if self._can_change([inner], key, scope):
                            self._mark_header(inner, key, bound, scope)
                            break
                        self._mark_sure([inner], key, bound, scope)
            for owner, field in _bodies(stmt):
                self._guard_block(getattr(owner, field), scope)

    def _bounds(self, test, scope):
        """(key, lowest) for each name that this test, when true, keeps from going below a number."""
        if self._calls_functions(test):
            return []  # a function could change the name after the test reads it
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return [found for value in test.values for found in self._bounds(value, scope)]
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            return []
        left, op, right = test.left, test.ops[0], test.comparators[0]
        if isinstance(op, (ast.LtE, ast.Lt)):
            left, right = right, left
        elif not isinstance(op, (ast.GtE, ast.Gt)):
            return []
        key, bound = self.key(left, scope), _value_of(right)
        if key is None or bound is None:
            return []
        return [(key, bound)]

    def _calls_functions(self, node):
        """Other code can run here. That includes a yield, where the code that asked for the value goes on."""
        return any(
            isinstance(item, ast.Yield) or hasattr(item, "kitty_gens")
            or isinstance(item, ast.Call) and (self._known_name(item.func) or isinstance(item.func, (ast.Attribute, ast.Lambda)))
            for item in ast.walk(node)
        )

    def _can_change(self, nodes, key, scope):
        """These statements can give the name a new value, themselves or through a function they call."""
        for item in nodes:
            for node in ast.walk(item):
                if isinstance(getattr(node, "ctx", None), ast.Store) and self.key(node, scope) == key:
                    return True
        return any(self._calls_functions(item) or _has([item], _SCOPES) for item in nodes)

    def _mark_sure(self, nodes, key, bound, scope):
        for item in nodes:
            if self._calls_functions(item):
                return
            for node in ast.walk(item):
                if isinstance(getattr(node, "ctx", None), ast.Load) and self.key(node, scope) == key:
                    self.sure[id(node)] = max(bound, self.sure.get(id(node), -math.inf))

    def _mark_header(self, stmt, key, bound, scope):
        """The statement that changes the name reads it first: j = j - 1, or j -= 1."""
        if isinstance(stmt, (ast.Assign, ast.AugAssign)) and not self._calls_functions(stmt.value):
            self._mark_sure([stmt.value], key, bound, scope)
            if isinstance(stmt, ast.AugAssign) and self.key(stmt.target, scope) == key:
                self.sure[id(stmt.target)] = bound

    def _stored_low(self, node, key):
        """How low the name can be after this assignment."""
        scope = self.where.get(id(node))
        parent = self.parents.get(id(node))
        if isinstance(parent, ast.Assign) and parent.targets[0] is node:
            if isinstance(parent.value, (ast.List, ast.ListComp, ast.Dict, ast.Set, ast.SetComp, ast.Tuple)):
                return self._NONE
            return self.lowest(parent.value, scope)
        if isinstance(parent, ast.AugAssign):
            if key not in self.low:
                return self._NONE
            return self._combined(parent.op, self._now(key, node), parent.value, scope)
        if isinstance(parent, ast.For) and parent.target is node:
            return self._loop_low(parent.iter, scope)
        loop = self.parents.get(id(parent))
        if (
            isinstance(parent, ast.Tuple) and isinstance(loop, ast.For) and loop.target is parent and len(parent.elts) == 2
            and isinstance(loop.iter, ast.Call) and getattr(loop.iter.func, "id", None) == "enumerate" and loop.iter.args
        ):
            if parent.elts[0] is node:
                return self._count_low(loop.iter.args[1] if len(loop.iter.args) > 1 else None, scope)
            return self._loop_low(loop.iter.args[0], scope)
        return self._ANY

    def _now(self, key, node):
        """How low the name can be when this statement reads it."""
        return max(self.low[key], self.sure.get(id(node), -math.inf))

    def _count_low(self, start, scope):
        return 0 if start is None else self.lowest(start, scope)

    def _loop_low(self, source, scope):
        if isinstance(source, ast.Call) and isinstance(source.func, ast.Name) and source.func.id == "range" and not source.keywords:
            args = source.args
            step = _value_of(args[2]) if len(args) == 3 else 1
            if step is None or step == 0 or not args:
                return self._ANY
            return self._range_low(args, step, scope)
        key = self.key(source, scope)
        return self._items_low(key) if key is not None else self._ANY

    def _range_low(self, args, step, scope):
        if step > 0:
            return 0 if len(args) == 1 else self.lowest(args[0], scope)
        return self.lowest(args[1], scope) + 1

    def _items_low(self, key):
        key = self.aliases.get(key, key)
        if self.direct.get(key) != "list":
            return self._ANY
        return self.low.get((*key, "items"), self._NONE)

    def _items_lower(self, node, key):
        """Lower the bound of a list's items by what this use can put in it."""
        target = self.aliases.get(key, key)
        items = (*target, "items")
        if target not in self.direct:
            self._lower((*key, "items"), self._ANY)
            return
        scope = self.where.get(id(node))
        parent = self.parents.get(id(node))
        if isinstance(parent, ast.Assign) and parent.targets[0] is node:
            self._lower(items, self._list_low(parent.value, scope))
        elif isinstance(parent, ast.AugAssign) and parent.target is node:
            self._lower(items, self._list_low(parent.value, scope))
        elif isinstance(parent, ast.Attribute):
            call = self.parents.get(id(parent))
            if parent.attr in {"append", "add", "insert"}:
                for arg in call.args[parent.attr == "insert":]:
                    self._lower(items, self.lowest(arg, scope))
            elif parent.attr == "extend":
                for arg in call.args:
                    self._lower(items, self._list_low(arg, scope))
        elif isinstance(parent, ast.Call) and self._param_of(node) is None and getattr(parent.func, "id", None) != "len":
            if not (isinstance(parent.func, ast.Attribute) and parent.func.attr in {"extend", "join"}) \
                    and getattr(parent.func, "id", None) not in {"enumerate", "zip", "list"}:
                self._lower(items, self._ANY)
        elif isinstance(parent, ast.Subscript):
            top = parent
            while isinstance(self.parents.get(id(top)), ast.Subscript) and self.parents[id(top)].value is top:
                top = self.parents[id(top)]
            above = self.parents.get(id(top))
            if isinstance(above, ast.Assign) and top in above.targets:
                self._lower(items, self.lowest(above.value, scope))
            elif isinstance(above, ast.AugAssign) and above.target is top:
                if items in self.low:
                    self._lower(items, self._combined(above.op, self.low[items], above.value, scope))
            elif not isinstance(top.ctx, ast.Load):
                self._lower(items, self._ANY)

    def _list_low(self, value, scope):
        if isinstance(value, (ast.List, ast.Tuple)):
            return self._join(
                self._list_low(item, scope) if isinstance(item, (ast.List, ast.Tuple)) else self.lowest(item, scope)
                for item in value.elts)
        if isinstance(value, ast.Call) and value.args:
            value = value.args[0]
        if isinstance(value, ast.Subscript):
            value = value.value
        key = self.key(value, scope)
        return self._items_low(key) if key is not None else self._ANY

    def _combined(self, op, left, right_node, scope):
        """How low left op right can be, for a left side that is never below left."""
        right = self.lowest(right_node, scope)
        if isinstance(op, ast.Add):
            return left + right if -math.inf not in (left, right) else -math.inf
        if isinstance(op, ast.Sub):
            taken = _value_of(right_node)
            return left - taken if taken is not None else -math.inf
        if isinstance(op, ast.Mod):
            return 0 if right >= 0 else -math.inf
        if isinstance(op, (ast.Mult, ast.Div, ast.FloorDiv, ast.BitOr, ast.BitXor)):
            return 0 if left >= 0 and right >= 0 else -math.inf
        if isinstance(op, ast.BitAnd):
            return 0 if left >= 0 or right >= 0 else -math.inf
        if isinstance(op, (ast.LShift, ast.RShift)):
            return 0 if left >= 0 else -math.inf
        return -math.inf

    def lowest(self, node, scope):
        """A number that node is never below. Minus infinity when nothing is known, or when it may be text."""
        if isinstance(node, ast.Constant):
            return self._constant_low(node.value)
        if _value_of(node) is not None:
            return _value_of(node)
        key = self.key(node, scope)
        if key is not None:
            if key not in self.uses or key in self.kinds or not self._has_value(key):
                return -math.inf
            return max(self.low.get(key, math.inf), self.sure.get(id(node), -math.inf))
        if isinstance(node, ast.BinOp):
            return self._combined(node.op, self.lowest(node.left, scope), node.right, scope)
        if isinstance(node, (ast.Compare, ast.BoolOp)) or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
            return 0 if _boolean_expr(node) else -math.inf
        if isinstance(node, ast.IfExp):
            return min(self.lowest(node.body, scope), self.lowest(node.orelse, scope))
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            base = node.value
            while isinstance(base, ast.Subscript):
                base = base.value
            key = self.key(base, scope)
            return self._items_low(key) if key is not None else -math.inf
        if isinstance(node, ast.Call):
            fn = self.callee(node) if id(node) in self.where else None
            if fn is not None:
                if self._decorated_boolean(fn):
                    return 0
                if not any(isinstance(item, ast.Return) for item in _own_nodes(fn.body)):
                    return -math.inf
                # A path with no return gives 0.
                answer = self.low.get((id(fn), None, "answer"), math.inf)
                return answer if _always_returns(fn.body) else min(answer, 0)
            if isinstance(node.func, ast.Name) and not self._known_name(node.func):
                if node.func.id in {"len", "abs"}:
                    return 0
                if node.func.id in {"int", "round", "float"} and len(node.args) == 1:
                    low = self.lowest(node.args[0], scope)
                    return math.floor(low) if math.isfinite(low) else low
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and not self._known_name(node.func):
                if node.func.attr in {"random", "floor", "ceil", "sqrt"} and node.func.value.id != self.receiver and not node.keywords:
                    fits = bool(node.args) and all(self.lowest(arg, scope) >= 0 for arg in node.args)
                    return 0 if fits else -math.inf
        return -math.inf

    @staticmethod
    def _decorated_boolean(fn):
        return any(getattr(item, "attr", getattr(item, "id", None)) == "boolean" for item in fn.decorator_list)

    def _has_value(self, key):
        """Some statement or declaration gives this name a number. A name this file never sets is not trusted."""
        if key[0] is None:
            return key[1] in self.declared
        scope = self.scopes.get(key[0])
        return scope is not None and (key[1] in scope.names)

    def never_negative(self, node, fn):
        if fn is not None and id(fn) not in self.scopes:
            return False
        return self.lowest(node, self.scopes[id(fn)] if fn is not None else None) >= 0

    def possible_bits(self, node, fn):
        """A number with a 1 for every bit that node can have, or a negative number when nothing is known."""
        if self.bits is None or fn is not None and id(fn) not in self.scopes:
            return possible_bits(node)
        return self.bits.lowest(node, self.scopes[id(fn)] if fn is not None else None)


class _Bits(Plan):
    """The same questions as Plan asks about how low a name can be, about which bits it can have."""

    _NONE = 0
    _ANY = -1

    def __init__(self, plan):
        self.__dict__.update(plan.__dict__)
        self.bits = None
        self._find_lows()

    @staticmethod
    def _join(values):
        found = 0
        for value in values:
            found |= value
        return found

    def _lower(self, key, value):
        if key is None:
            return
        now = self.low.get(key)
        value |= now or 0
        if value >= self._MOST:
            value = -1  # it keeps growing
        if value != now:
            self.low[key] = value
            self._changed = True

    def _find_guards(self):
        """A test such as while j >= 0 says nothing about bits."""

    @staticmethod
    def _constant_low(value):
        if isinstance(value, bool):
            return 1
        return value if isinstance(value, int) and abs(value) <= 2 ** 53 else -1

    def _now(self, key, node):
        return self.low[key]

    def _count_low(self, start, scope):
        return -1

    def _range_low(self, args, step, scope):
        first, last = (args[0], args[1]) if len(args) > 1 else (None, args[0])
        begin = 0 if first is None else self.lowest(first, scope)
        if step < 0:
            end = whole_number(last)
            return _up_to(begin) if begin >= 0 and end is not None and end >= -1 else -1
        end = self.lowest(last, scope)
        if begin < 0 or end < 0:
            return -1
        limit = whole_number(last)
        return _up_to(max(begin, end if limit is None else limit - 1))

    def _combined(self, op, left, right_node, scope):
        return joined_bits(op, left, self.lowest(right_node, scope), whole_number(right_node))

    def lowest(self, node, scope):
        return possible_bits(node, lambda leaf: self._leaf(leaf, scope))

    def _leaf(self, node, scope):
        key = self.key(node, scope)
        if key is not None:
            if key not in self.uses or key in self.kinds or not self._has_value(key):
                return -1
            return self.low.get(key, 0)
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            base = node.value
            while isinstance(base, ast.Subscript):
                base = base.value
            key = self.key(base, scope)
            return self._items_low(key) if key is not None else -1
        if isinstance(node, ast.Call):
            fn = self.callee(node) if id(node) in self.where else None
            if fn is not None:
                if self._decorated_boolean(fn):
                    return 1
                if not any(isinstance(item, ast.Return) for item in _own_nodes(fn.body)):
                    return -1
                return self.low.get((id(fn), None, "answer"), 0)
            if isinstance(node.func, ast.Name) and not self._known_name(node.func) and node.func.id in {"int", "abs", "round"} and len(node.args) == 1:
                bits = self.lowest(node.args[0], scope)
                return bits if bits >= 0 else -1
            if (
                isinstance(node.func, ast.Attribute) and node.func.attr == "random" and len(node.args) == 2 and not node.keywords
                and isinstance(node.func.value, ast.Name) and node.func.value.id != self.receiver and not self._known_name(node.func)
            ):
                ends = [whole_number(arg) for arg in node.args]
                return _up_to(max(ends)) if None not in ends and min(ends) >= 0 else -1
        return -1


# ------------------------------------------------------------------ questions about one function

def _is_none(node):
    return isinstance(node, ast.Constant) and node.value == "None"


def always_returns(stmts):
    return _always_returns(stmts)


def stored_names(stmts):
    return _stored_names(stmts)


def mark_last_returns(stmts):
    """Note the returns that nothing follows. They need no block to leave the function."""
    if not stmts:
        return
    last = stmts[-1]
    if isinstance(last, ast.Return):
        last.kitty_last = True
    elif isinstance(last, ast.If):
        mark_last_returns(last.body)
        mark_last_returns(last.orelse)


def read_before_set(stmts):
    """Names these statements may read before they give them a value."""
    early = set()

    def reads(node, known):
        for item in _own_nodes(node):
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load) and item.id not in known:
                early.add(item.id)

    def run(body, known):
        """known: names that surely have a value. Returns it after the body, or None when the body never ends."""
        for stmt in body:
            if isinstance(stmt, ast.Assign):
                reads(stmt.value, known)
                for target in stmt.targets:
                    reads(target, known)
                known = known | _stored_names([stmt])
            elif isinstance(stmt, ast.AugAssign):
                reads(stmt.value, known)
                reads(stmt.target, known)
                if isinstance(stmt.target, ast.Name) and stmt.target.id not in known:
                    early.add(stmt.target.id)
            elif isinstance(stmt, ast.Return):
                if stmt.value is not None:
                    reads(stmt.value, known)
                return None
            elif isinstance(stmt, ast.If):
                reads(stmt.test, known)
                paths = [path for path in (run(stmt.body, known), run(stmt.orelse, known)) if path is not None]
                if not paths:
                    return None
                known = frozenset.intersection(*map(frozenset, paths))
            elif isinstance(stmt, ast.For):
                reads(stmt.iter, known)
                run(stmt.body, known | _stored_names([stmt.target]))
            elif isinstance(stmt, ast.While):
                reads(stmt.test, known)
                run(stmt.body, known)
            elif isinstance(stmt, ast.With):
                for item in stmt.items:
                    reads(item.context_expr, known)
                run(stmt.body, known)
            else:
                reads(stmt, known)
        return known

    run(stmts, frozenset())
    return early


def facts(trees):
    """What the whole project says: how often each text appears, and which names are used on something other than self."""
    strings = {}
    exposed = set()
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                strings[node.value] = strings.get(node.value, 0) + 1
            elif isinstance(node, ast.Attribute) and not (
                isinstance(node.value, ast.Name) and node.value.id in {"self", "kitty", "math"}
            ):
                exposed.add(node.attr)
    return strings, exposed
