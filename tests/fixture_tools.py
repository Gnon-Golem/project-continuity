"""在同一进程调用真实的命令解析与业务逻辑，仅在安装和进程边界测试启动子进程。"""

import io
import sys
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/project-continuity/skills/continuity"
sys.path.insert(0, str(SKILL / "scripts"))
try:
    import continuity
finally:
    sys.path.pop(0)


def invoke(root, command, *args, code=0, cwd=None):
    root = root.resolve()
    output = io.StringIO()
    with chdir(cwd or root), redirect_stdout(output), redirect_stderr(output):
        try:
            status = continuity.main([command, str(root), *args])
        except SystemExit as exc:
            status = exc.code
    if status != code:
        raise AssertionError(f"{command} returned {status}, expected {code}\n{output.getvalue()}")
    return output.getvalue()
