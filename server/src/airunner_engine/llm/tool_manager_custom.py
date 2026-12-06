"""Custom tool compilation & isolated subprocess execution for ToolManager."""

from __future__ import annotations

import ast
import json
import logging
import subprocess
import sys
import tempfile
import textwrap
import time
from typing import Any, Callable, Optional

_security_audit_logger = logging.getLogger("airunner.security.custom_tools")

CUSTOM_TOOL_EXEC_TIMEOUT_SECONDS = 10

_SUBPROCESS_RUNNER_CODE = textwrap.dedent("""
import builtins
import json
import sys

SAFE_BUILTINS = {
    "abs", "all", "any", "bin", "bool", "bytes", "callable", "chr",
    "complex", "dict", "divmod", "enumerate", "filter", "float", "format",
    "frozenset", "hasattr", "hash", "hex", "id", "int", "isinstance",
    "issubclass", "iter", "len", "list", "map", "max", "min", "next",
    "oct", "ord", "pow", "print", "range", "repr", "reversed", "round",
    "set", "slice", "sorted", "str", "sum", "tuple", "zip",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError",
    "RuntimeError", "StopIteration", "AttributeError",
}

def _make_safe_builtins():
    return {name: getattr(builtins, name) for name in SAFE_BUILTINS if hasattr(builtins, name)}

def _tool_decorator(*dargs, **dkwargs):
    return_direct = bool(dkwargs.get("return_direct", False))
    explicit_name = dkwargs.get("name")
    def _attach(fn):
        fn._is_custom_tool = True
        fn.name = explicit_name or fn.__name__
        fn.description = (fn.__doc__ or "").strip()
        fn.return_direct = return_direct
        return fn
    if len(dargs) == 1 and callable(dargs[0]) and not dkwargs:
        return _attach(dargs[0])
    return _attach

def main():
    payload = json.loads(sys.stdin.read())
    mode = payload["mode"]
    code = payload["code"]
    namespace = {
        "tool": _tool_decorator,
        "__name__": "__custom_tool__",
        "__builtins__": _make_safe_builtins(),
    }
    exec(compile(code, "<custom_tool>", "exec"), namespace)
    target = None
    for item in namespace.values():
        if callable(item) and getattr(item, "_is_custom_tool", False):
            target = item
            break
    if target is None:
        print(json.dumps({"ok": False, "error": "No @tool function found"}))
        return
    if mode == "compile":
        print(json.dumps({
            "ok": True,
            "name": target.name,
            "description": target.description,
            "return_direct": bool(getattr(target, "return_direct", False)),
        }))
        return
    args = payload.get("args") or []
    kwargs = payload.get("kwargs") or {}
    result = target(*args, **kwargs)
    print(json.dumps({"ok": True, "result": result}))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(1)
""").strip()


def _apply_subprocess_limits() -> None:
    """Apply POSIX resource limits inside the isolated custom-tool child."""
    try:
        import resource
    except ImportError:
        return
    limits = [
        (resource.RLIMIT_CPU, (CUSTOM_TOOL_EXEC_TIMEOUT_SECONDS, CUSTOM_TOOL_EXEC_TIMEOUT_SECONDS + 1)),
        (resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024)),
        (resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024)),
        (resource.RLIMIT_NOFILE, (64, 64)),
    ]
    for res, (soft, hard) in limits:
        try:
            resource.setrlimit(res, (soft, hard))
        except (ValueError, OSError):
            pass


def _run_custom_tool_subprocess(
    mode: str,
    code: str,
    *,
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    timeout: int = CUSTOM_TOOL_EXEC_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Execute custom tool compilation or invocation in an isolated subprocess."""
    payload = json.dumps(
        {
            "mode": mode,
            "code": code,
            "args": list(args),
            "kwargs": dict(kwargs or {}),
        }
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", _SUBPROCESS_RUNNER_CODE],
            input=payload,
            text=True,
            capture_output=True,
            env={},
            cwd=tempfile.gettempdir(),
            timeout=timeout,
            preexec_fn=_apply_subprocess_limits,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(
            f"Custom tool subprocess timed out after {timeout}s"
        ) from exc

    stdout = (proc.stdout or "").strip()
    if not stdout:
        stderr = (proc.stderr or "").strip()
        raise RuntimeError(
            f"Custom tool subprocess exited with code {proc.returncode}: {stderr}"
        )
    last_line = stdout.splitlines()[-1]
    data = json.loads(last_line)
    if not data.get("ok"):
        raise RuntimeError(data.get("error") or "Custom tool execution failed")
    return data


def _extract_ast_tool_metadata(code: str, fallback_name: str) -> dict[str, Any]:
    """Extract basic @tool function metadata via AST without executing code."""
    tree = ast.parse(code, mode="exec")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            doc = ast.get_docstring(node) or ""
            return {
                "name": node.name or fallback_name,
                "description": doc.strip(),
                "return_direct": False,
            }
    return {
        "name": fallback_name,
        "description": "",
        "return_direct": False,
    }


class ToolManagerCustomMixin:
    """Custom tool compilation and loading for ToolManager."""

    logger: Any
    _get_tool_by_name: Any
    _wrap_tool_with_dependencies: Any

    def _load_custom_tools(self) -> list[Callable]:
        """Load custom tools created by the agent from the database."""
        try:
            from airunner_engine.database.models.llm_tool import LLMTool

            enabled_tools = LLMTool.objects.filter_by(enabled=True) or []
            results = []
            for tool_record in enabled_tools:
                try:
                    if not getattr(tool_record, "safety_validated", False):
                        self.logger.warning(
                            "Skipping custom tool '%s': safety_validated "
                            "false",
                            tool_record.name,
                        )
                        continue
                    func = self._compile_custom_tool(tool_record)
                    if func:
                        results.append(func)
                except Exception as error:
                    self.logger.error(
                        "Error loading custom tool '%s': %s",
                        tool_record.name,
                        error,
                    )
            return results
        except Exception as error:
            self.logger.error("Error loading custom tools: %s", error)
            return []

    def _compile_custom_tool(self, tool_record) -> Optional[Callable]:
        """Validate and wrap one custom tool for isolated subprocess execution."""
        try:
            namespace: dict[str, Any] = {
                "__name__": f"custom_tool_{tool_record.name}",
                "_tool_record": tool_record,
            }
            self._exec_custom_code(tool_record.code, namespace)
            return self._find_and_wrap_tool(namespace, tool_record)
        except Exception as error:
            self.logger.error(
                "Error compiling tool '%s': %s",
                tool_record.name,
                error,
            )
            return None

    def _exec_custom_code(self, code: str, namespace: dict) -> None:
        """Validate AST and verify compilation in an isolated subprocess.

        No untrusted custom tool code is ever ``exec()``'d inside the API
        server process; compilation verification and runtime invocation
        both execute in a cleared-env, resource-limited subprocess.
        """
        from airunner_engine.llm.core.code_sandbox_ast import (
            validate_code_safety_ast,
        )

        ok, reason = validate_code_safety_ast(code)
        if not ok:
            _security_audit_logger.warning(
                "custom_tool_rejected reason=%s code_len=%d",
                reason,
                len(code),
            )
            raise ValueError(f"Unsafe custom tool code: {reason}")

        try:
            meta = _run_custom_tool_subprocess("compile", code)
        except TimeoutError as exc:
            raise RuntimeError(
                f"Custom tool compilation timed out after "
                f"{CUSTOM_TOOL_EXEC_TIMEOUT_SECONDS}s"
            ) from exc

        tool_name = str(
            meta.get("name")
            or _extract_ast_tool_metadata(code, "custom_tool")["name"]
        )

        def _subprocess_proxy(*args: Any, **kwargs: Any) -> Any:
            resp = _run_custom_tool_subprocess(
                "invoke",
                code,
                args=args,
                kwargs=kwargs,
            )
            return resp.get("result")

        _subprocess_proxy.name = tool_name
        _subprocess_proxy.description = str(meta.get("description") or "")
        _subprocess_proxy.return_direct = bool(meta.get("return_direct", False))
        namespace[tool_name] = _subprocess_proxy

    def _find_and_wrap_tool(
        self,
        namespace: dict,
        tool_record,
    ) -> Optional[Callable]:
        """Find the compiled tool in namespace and wrap with tracking."""
        for item in namespace.values():
            if not (callable(item) and hasattr(item, "name")):
                continue
            return self._make_tracked_tool(item, tool_record)
        return None

    def _make_tracked_tool(
        self,
        original_func: Callable,
        tool_record,
    ) -> Callable:
        """Wrap one tool function with audit logging and subprocess timeout."""

        def tracked_tool(*args, _func=original_func, **kwargs):
            _security_audit_logger.info(
                "custom_tool_invoked tool=%s ts=%s",
                tool_record.name,
                time.time(),
            )
            try:
                result = _func(*args, **kwargs)
                tool_record.increment_usage(success=True)
                return result
            except TimeoutError:
                tool_record.increment_usage(
                    success=False,
                    error="timeout",
                )
                raise RuntimeError(
                    f"Custom tool '{tool_record.name}' timed out"
                )
            except Exception as error:
                tool_record.increment_usage(
                    success=False,
                    error=str(error),
                )
                raise

        _copy_tool_metadata(tracked_tool, original_func)
        return tracked_tool


def _copy_tool_metadata(target: Callable, source: Callable) -> None:
    """Copy name, description, and return_direct metadata."""
    target.name = source.name
    target.description = source.description
    target.__name__ = getattr(source, "__name__", target.name)
    target.return_direct = getattr(source, "return_direct", False)
