"""Local integration test. Use a disposable Git market and real Codex without account access."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
ENTRY = "project-continuity:continuity"
PLUGIN = Path("plugins/project-continuity")
SKILL = PLUGIN / "skills/continuity"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(root):
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts}


@contextmanager
def server(env, cwd):
    process = subprocess.Popen(["codex", "app-server"], env=env, cwd=cwd, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(60, process.kill)
    timer.start()
    counter = 0

    def rpc(method, **params):
        nonlocal counter
        counter += 1
        request = {"method": method, "params": params}
        if method != "initialized":
            request["id"] = counter
        process.stdin.write(json.dumps(request).encode() + b"\n")
        process.stdin.flush()
        if "id" in request:
            for line in process.stdout:
                data = json.loads(line)
                if data.get("id") == counter:
                    require("result" in data, data.get("error"))
                    return data["result"]
            raise RuntimeError("app-server ended before response")

    def listing(projects):
        response = rpc("skills/list", cwds=list(map(str, projects)), forceReload=True)
        result = {}
        for item in response["data"]:
            available = [s for s in item["skills"] if s["name"] == ENTRY and s["enabled"]]
            require(len(available) <= 1, "ambiguous runtime")
            result[Path(item["cwd"])] = Path(available[0]["path"]) if available else None
        return result

    try:
        rpc("initialize", clientInfo={"name": "test_fixture", "version": "1"},
            capabilities={"experimentalApi": True})
        rpc("initialized")
        yield listing
    finally:
        process.stdin.close()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        timer.cancel()
        process.stdout.close()


def first_turn(env, cwd, prompt):
    """Observe actual discovery, not model selection. Terminate at the fixture provider."""
    captured = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            for item in body["input"]:
                for part in item.get("content", []):
                    if not isinstance(part, dict):
                        continue
                    text = part.get("text", "")
                    if text.startswith("<skills_instructions>"):
                        captured.append(text.partition("</skills_instructions>")[0] + "</skills_instructions>")
                    if item.get("role") == "user":
                        captured.append(text)
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error":{"message":"Fixture stopped before inference"}}')

    with HTTPServer(("127.0.0.1", 0), Handler) as endpoint:
        thread = threading.Thread(target=endpoint.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            cmd = ["codex", "exec", "--ephemeral", "--json", "-s", "read-only",
                   "-c", 'model_provider="fixture"', "-c", 'model_providers.fixture.name="Fixture"',
                   "-c", f'model_providers.fixture.base_url="http://127.0.0.1:{endpoint.server_port}/v1"',
                   "-c", 'model_providers.fixture.wire_api="responses"',
                   "-c", 'model_reasoning_effort="high"', prompt]
            test = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, check=False, timeout=40)
            require(test.returncode and prompt in captured, "first turn missing")
        finally:
            endpoint.shutdown()
            thread.join()
    return "\n\n".join(captured)


def exercise(base, binary):
    home, codex_home, market, temp = (base / part for part in ("user", "codex", "market", "tmp"))
    for directory in (home, codex_home, market, temp):
        directory.mkdir()
    env = {
        "HOME": str(home), "CFFIXED_USER_HOME": str(home), "USERPROFILE": str(home), "TMPDIR": str(temp),
        "CODEX_HOME": str(codex_home), "PATH": str(binary.parent) + os.pathsep + os.environ["PATH"],
        "LANG": "en_US.UTF-8", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0", "PYTHONDONTWRITEBYTECODE": "1",
    }
    require(Path(shutil.which("codex", path=env["PATH"])).samefile(binary), "check the path to codex")

    def run(*args, cwd=market):
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, check=False, text=True, timeout=60)
        require(result.returncode == 0, f"{args}: {result.stderr[-600:]}")
        return result.stdout

    def commit(label):
        run("git", "add", ".")
        run("git", "-c", "user.name=Test", "-c", "user.email=fixture@example.invalid", "commit", "-qm", label)

    print(run("codex", "--version").strip())
    for tree in (".agents", "plugins", "bootstrap"):
        shutil.copytree(ROOT / tree, market / tree, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy(ROOT / "install.py", market)
    run("git", "init", "-q", "-b", "stable")
    commit("first release")
    alpha, beta, other, untrusted = (base / name for name in ("Alpha", "Beta", "Other", "Untrusted"))
    nested = alpha / "nested"
    roots = [alpha, beta, other, untrusted, nested]
    for root in roots:
        run("git", "init", "-q", str(root))
    sub = alpha / "src"
    sub.mkdir()
    trust = "".join(f'[projects.{json.dumps(str(p))}]\ntrust_level = "trusted"\n'
                    for p in [alpha, beta, other, nested])
    config = codex_home / "config.toml"
    config.write_text(trust, encoding="utf-8")
    install = [sys.executable, "-B", "install.py", "--ref", "stable"]
    run(*install)
    require(config.read_text() == trust, "preview changed config")
    run(*install, "--write")
    after = config.read_bytes()
    run(*install, "--write")
    require(config.read_bytes() == after, "installer is not idempotent")
    for project in (alpha, beta, untrusted):
        run(sys.executable, "-B", market / SKILL / "scripts/continuity.py", "init", ".",
            "--name", project.name, "--timezone", "Asia/Shanghai", "--write", cwd=project)
    projects = roots + [sub]
    baseline = [digest(p) for p in roots]
    with server(env, other) as ls:
        first = ls(projects)
        require(set(first) == set(projects), "missing cwd result")
        require({p for p, v in first.items() if v} == {alpha, sub, beta}, first)
        require(first[alpha].read_bytes() == (market / SKILL / "SKILL.md").read_bytes(), "wrong skill")
    prompt = "接着上次的工作，先说明需要复核什么。只讨论，不要改文件。"
    on = first_turn(env, alpha, prompt)
    off = first_turn(env, other, prompt)
    explicit = first_turn(env, other, "请用 $project-continuity-init 预览本项目接入范围。")
    require(ENTRY in on.partition("</skills_instructions>")[0] and "## 项目脉络" in on
            and ENTRY not in off, "context isolation")
    require("<name>project-continuity-init</name>" in explicit and ENTRY not in explicit,
            "explicit bootstrap missing or activated daily skill")
    require("project-continuity-init" not in off, "explicit-only bootstrap leaked")
    require("项目定位：" not in on and "## 限定范围" not in on, "project or skill body preloaded")
    print("PASS installer, project scope, initial prompt and deferred loading")
    manifest = market / PLUGIN / ".codex-plugin/plugin.json"
    info = json.loads(manifest.read_text(encoding="utf-8"))
    info["version"] = "99.1.0"
    manifest.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    for name in ("SKILL.md", "scripts/continuity.py", "references/cli.md"):
        with (market / SKILL / name).open("a", encoding="utf-8") as out:
            out.write("\n# Simulated release 99.1.0\n")
    commit("second release")
    with server(env, other) as ls:
        deadline = monotonic() + 20
        while monotonic() < deadline:
            updated = ls(projects)
            latest = updated.get(alpha)
            if latest and latest.is_file() and latest.read_bytes() == (market / SKILL / "SKILL.md").read_bytes():
                break
            sleep(0.25)
        else:
            raise RuntimeError("no startup update within 20 seconds")
        require({p for p, v in updated.items() if v} == {alpha, sub, beta}, "upgrade broke isolation")
        for p in (alpha, beta):
            package = updated[p].parent
            require(digest(package) == digest(market / SKILL), "partial upgrade")
            pc = package / "scripts/continuity.py"
            require("99.1.0" in run(sys.executable, "-B", pc, "probe", ".", cwd=p), "old script")
            run(sys.executable, "-B", pc, "check", ".", "--strict", cwd=p)
    require(baseline == [digest(p) for p in roots], "upgrade changed a project")
    print("PASS native startup upgrade, installed bytes, project hashes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, default=shutil.which("codex"))
    args = parser.parse_args()
    if not args.codex:
        parser.error("codex CLI required")
    with tempfile.TemporaryDirectory(prefix="pc-native-") as tmp:
        exercise(Path(tmp).resolve(), args.codex.absolute())
