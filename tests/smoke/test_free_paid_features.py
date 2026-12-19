"""Ensure paid media is disabled and every paid-delivery API path is gated."""
import ast
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
spec = importlib.util.spec_from_file_location(
    "limits_under_test", os.path.join(ROOT, "CONFIG", "limits.py")
)
limits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limits)
LimitsConfig = limits.LimitsConfig


def check(name, condition):
    print(f"{'PASS' if condition else 'FAIL'} {name}")
    if not condition:
        raise AssertionError(name)


check("paid media is disabled", LimitsConfig.PAID_MEDIA_ENABLED is False)
check("NSFW Stars cost is zero", LimitsConfig.NSFW_STAR_COST == 0)
check("subtitle burn costs are zero",
      all(cost == 0 for cost in LimitsConfig.SUB_BURN_STAR_COSTS.values()))
check("subtitle cost helper remains free",
      all(LimitsConfig.get_sub_burn_star_cost(quality) == 0
          for quality in LimitsConfig.SUB_BURN_STAR_COSTS))


def _contains_paid_gate(node):
    return any(isinstance(item, ast.Attribute) and item.attr == "PAID_MEDIA_ENABLED"
               for item in ast.walk(node))


def _paid_path_is_gated(path):
    source = open(os.path.join(ROOT, path), encoding="utf-8").read()
    tree = ast.parse(source)
    assignments = {}
    failures = []

    def walk(node, scope="<module>", guards=()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = node.name
        if isinstance(node, ast.If):
            guards = guards + (node.test,)
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and value is not None:
                    assignments.setdefault((scope, target.id), []).append((node.lineno, value))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "send_paid_media":
            calls.append((scope, node.lineno, guards))
        for child in ast.iter_child_nodes(node):
            walk(child, scope, guards)

    calls = []
    walk(tree)
    gated_names = {
        key for key, values in assignments.items()
        if any(_contains_paid_gate(expr) for _, expr in values)
    }
    changed = True
    while changed:
        changed = False
        for key, values in assignments.items():
            if key in gated_names:
                continue
            if any(
                any((key[0], item.id) in gated_names
                    for item in ast.walk(expr) if isinstance(item, ast.Name))
                for _, expr in values
            ):
                gated_names.add(key)
                changed = True
    for scope, line, guards in calls:
        if not any(
            _contains_paid_gate(test)
            or any((scope, item.id) in gated_names
                   for item in ast.walk(test) if isinstance(item, ast.Name))
            for test in guards
        ):
            failures.append(line)
    check(f"{path}: every send_paid_media call is behind the disabled switch",
          not failures)
    return not failures


check("image paid-media paths are gated", _paid_path_is_gated("COMMANDS/image_cmd.py"))
check("video paid-media paths are gated", _paid_path_is_gated("DOWN_AND_UP/sender.py"))
