"""Verify group cookie checks use the sender's private cookie file."""
import ast
import os
import sys
import types
from types import SimpleNamespace

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
SOURCE = os.path.join(ROOT, "COMMANDS", "cookies_cmd.py")

tree = ast.parse(open(SOURCE, encoding="utf-8").read())
functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
namespace = {
    "enums": SimpleNamespace(
        ChatType=SimpleNamespace(PRIVATE="private"),
        ParseMode=SimpleNamespace(DISABLED="disabled"),
    ),
    "safe_get_messages": lambda _user_id: SimpleNamespace(
        COOKIE_GROUP_PRIVATE_WARNING_MSG="Use the private chat.",
        COOKIES_YOUTUBE_TEST_START_MSG="Testing.",
    ),
}
for name in ("_cookie_owner_id", "_reject_group_cookie_upload"):
    exec(compile(ast.Module(body=[functions[name]], type_ignores=[]), SOURCE, "exec"), namespace)

safe_messenger = types.ModuleType("HELPERS.safe_messeger")
safe_messenger.safe_send_message = lambda chat_id, text, **kwargs: SimpleNamespace(id=9)
sys.modules["HELPERS.safe_messeger"] = safe_messenger


def check(name, condition):
    print(f"{'PASS' if condition else 'FAIL'} {name}")
    if not condition:
        raise AssertionError(name)


owner_id = namespace["_cookie_owner_id"]
check("group cookie owner is the command sender",
      owner_id(SimpleNamespace(chat=SimpleNamespace(id=-1001, type="supergroup"),
                               from_user=SimpleNamespace(id=42))) == "42")
check("private cookie owner is the private chat",
      owner_id(SimpleNamespace(chat=SimpleNamespace(id=42, type="private"),
                               from_user=SimpleNamespace(id=99))) == "42")
check("anonymous group messages cannot select a cookie owner",
      owner_id(SimpleNamespace(chat=SimpleNamespace(id=-1001, type="supergroup"),
                               from_user=None)) is None)


def selects_cookie_owner(function):
    return any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "user_id"
                for target in node.targets)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "_cookie_owner_id"
        for node in ast.walk(function)
    )


check("cookie menu uses the private owner ID",
      selects_cookie_owner(functions["download_cookie"]))
check("browser cookie menu uses the private owner ID",
      selects_cookie_owner(functions["cookies_from_browser"]))

diagnosed = []
sent = []
namespace.update({
    "os": os,
    "Config": SimpleNamespace(COOKIE_FILE_PATH="cookie.txt"),
    "_cookie_owner_id": owner_id,
    "_render_cookie_diagnostic": lambda _result, _user_id: "diagnostic",
    "diagnose_youtube_cookie_file": lambda path, user_id, url: diagnosed.append(
        (path, user_id, url)
    ) or "result",
    "safe_send_message": lambda chat_id, text, **kwargs: SimpleNamespace(id=9),
    "safe_edit_message_text": lambda chat_id, message_id, text, **kwargs: sent.append(
        (chat_id, message_id, text)
    ),
})
exec(compile(ast.Module(body=[functions["checking_cookie_file"]], type_ignores=[]),
             SOURCE, "exec"), namespace)
group_message = SimpleNamespace(
    chat=SimpleNamespace(id=-1001, type="supergroup"),
    from_user=SimpleNamespace(id=42),
    text="/check_cookie",
)
namespace["checking_cookie_file"](None, group_message)
check("group check reads users/<sender>/cookie.txt",
      diagnosed == [(os.path.join("users", "42", "cookie.txt"), "42", None)])
check("diagnostic remains in the originating group",
      sent == [(-1001, 9, "diagnostic")])

warning = []
namespace["safe_send_message"] = lambda chat_id, text, **kwargs: warning.append((chat_id, text))
reject_upload = namespace["_reject_group_cookie_upload"]
check("cookie uploads in a group are rejected before exposing secrets",
      reject_upload(group_message, "42") and warning == [(-1001, "Use the private chat.")])
check("private cookie uploads remain allowed",
      not reject_upload(SimpleNamespace(chat=SimpleNamespace(type="private")), "42"))
