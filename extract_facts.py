#!/usr/bin/env python3
"""
extract_facts.py - builds a small "knowledge pack" (Markdown files) about a FastAPI + React project.

It only READS source code. It never reads .env files, never prints secret values,
and uses only the Python standard library (no need to install anything, no need to run the app).

Usage (from any folder):
    python extract_facts.py --backend E:\\PlayGov\\backend --frontend E:\\PlayGov\\frontend --out E:\\PlayGov\\docs\\knowledge

Output files (all small text):
    00_overview.md        size, languages, folder tree with line counts
    01_api_routes.md      every endpoint: method, URL, who can call it, function, file
    02_database.md        every table, column, type, key, relationship
    03_backend_map.md     every backend file: what is inside + which files it imports
    04_frontend_routes.md every page URL, allowed roles, component
    05_frontend_api_map.md which page/file calls which API endpoint
    06_frontend_map.md    every frontend file: components, hooks, imports
    07_config_names.md    names of environment variables (values are NEVER read)
    08_screen_to_api.md   one table connecting screens to endpoints to tables (best effort)
"""
import argparse
import ast
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

SKIP_DIRS = {
    "node_modules", "venv", ".venv", "env", "__pycache__", ".git", "dist", "build", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "media", "uploads", "private_face_references", "private_uploads",
    ".idea", ".vscode", "coverage", "htmlcov", "site-packages", ".next", ".vite",
}
SKIP_FILES = {".env", ".env.local", ".env.production"}
HTTP = {"get", "post", "put", "patch", "delete"}


def walk(root: Path, exts):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if f in SKIP_FILES:
                continue
            p = Path(dp) / f
            if p.suffix.lower() in exts:
                yield p


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def nlines(p: Path) -> int:
    return read(p).count("\n") + 1


def first_doc(node) -> str:
    d = ast.get_docstring(node)
    return d.strip().splitlines()[0] if d else ""


def src(node, text):
    try:
        return ast.get_source_segment(text, node) or ""
    except Exception:
        return ""


# ---------------------------------------------------------------- overview
def overview(backend: Path, frontend: Path, out: Path):
    lines = ["# 00 Overview", ""]
    for label, root, exts in (("Backend", backend, {".py"}), ("Frontend", frontend, {".js", ".jsx", ".ts", ".tsx", ".css", ".html"})):
        files = sorted(walk(root, exts)) if root.exists() else []
        total = sum(nlines(f) for f in files)
        lines += [f"## {label}: {root}", f"Files: {len(files)}, total lines: {total}", "", "| File | Lines |", "|---|---|"]
        for f in files:
            lines.append(f"| {f.relative_to(root).as_posix()} | {nlines(f)} |")
        lines.append("")
    (out / "00_overview.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- backend routes
def router_prefixes(backend: Path):
    """Find include_router(x, prefix=...) in main.py and APIRouter(prefix=...) in each router file."""
    main_prefix = {}
    main = None
    for cand in (backend / "app" / "main.py", backend / "main.py"):
        if cand.exists():
            main = cand
            break
    if main:
        txt = read(main)
        for m in re.finditer(r"include_router\(\s*([A-Za-z_0-9]+)\s*,\s*prefix\s*=\s*['\"]([^'\"]*)['\"]", txt):
            main_prefix[m.group(1)] = m.group(2)
        # alias map: "from app.api.v1.auth import router as auth_router"
        alias = {}
        for m in re.finditer(r"from\s+([\w\.]+)\s+import\s+router\s+as\s+(\w+)", txt):
            alias[m.group(2)] = m.group(1).split(".")[-1]
        return {alias.get(k, k): v for k, v in main_prefix.items()}
    return {}


def dep_names(func: ast.FunctionDef, deco_call: ast.Call, text: str):
    deps = []
    for default in list(func.args.defaults) + list(func.args.kw_defaults):
        if isinstance(default, ast.Call) and getattr(default.func, "id", "") == "Depends" and default.args:
            deps.append(src(default.args[0], text))
    for kw in deco_call.keywords:
        if kw.arg == "dependencies":
            for el in getattr(kw.value, "elts", []):
                if isinstance(el, ast.Call) and getattr(el.func, "id", "") == "Depends" and el.args:
                    deps.append(src(el.args[0], text))
    return deps


def who_can_call(deps):
    s = " ".join(deps)
    if "super_admin" in s:
        return "super_admin only"
    if "complex_manager" in s or "manager" in s or "get_current_admin" in s:
        return "complex_manager (own complex) or super_admin"
    if "get_current_user" in s or "get_current_active" in s:
        return "any logged-in user (role checked in code)"
    if "get_optional_user" in s:
        return "public (optional login)"
    return "public / see code"


def api_routes(backend: Path, out: Path):
    prefixes = router_prefixes(backend)
    api_dir = None
    for cand in (backend / "app" / "api", backend / "api"):
        if cand.exists():
            api_dir = cand
            break
    rows = []
    if api_dir:
        for f in sorted(walk(api_dir, {".py"})):
            text = read(f)
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            router_prefix = ""
            m = re.search(r"APIRouter\(([^)]*)\)", text)
            if m:
                pm = re.search(r"prefix\s*=\s*['\"]([^'\"]*)['\"]", m.group(1))
                if pm:
                    router_prefix = pm.group(1)
            main_prefix = prefixes.get(f.stem, "/api/v1")
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for deco in node.decorator_list:
                        if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr in HTTP:
                            path = ""
                            if deco.args and isinstance(deco.args[0], ast.Constant):
                                path = str(deco.args[0].value)
                            status = ""
                            resp = ""
                            for kw in deco.keywords:
                                if kw.arg == "status_code":
                                    status = src(kw.value, text)
                                if kw.arg == "response_model":
                                    resp = src(kw.value, text)
                            deps = dep_names(node, deco, text)
                            full = (main_prefix + router_prefix + path).replace("//", "/")
                            rows.append((full, deco.func.attr.upper(), who_can_call(deps), node.name, first_doc(node),
                                         ", ".join(deps), resp, status, f"{f.relative_to(backend).as_posix()}:{node.lineno}"))
    rows.sort()
    lines = ["# 01 API routes", "", f"Total endpoints: {len(rows)}", "",
             "| Method | URL | Who can call | Function | What it does | Dependencies | Response | Status | File:line |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r[1]} | `{r[0]}` | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} | {r[7]} | {r[8]} |")
    (out / "01_api_routes.md").write_text("\n".join(lines), encoding="utf-8")
    return rows


# ---------------------------------------------------------------- database
def database(backend: Path, out: Path):
    models_dir = None
    for cand in (backend / "app" / "models", backend / "models"):
        if cand.exists():
            models_dir = cand
            break
    lines = ["# 02 Database (from SQLAlchemy models)", ""]
    tables = {}
    if models_dir:
        for f in sorted(walk(models_dir, {".py"})):
            text = read(f)
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
                tname = None
                cols = []
                extra = []
                for st in cls.body:
                    if isinstance(st, ast.Assign) and any(getattr(t, "id", "") == "__tablename__" for t in st.targets):
                        tname = getattr(st.value, "value", None)
                    elif isinstance(st, ast.Assign) and any(getattr(t, "id", "") == "__table_args__" for t in st.targets):
                        extra.append(src(st.value, text).replace("\n", " ")[:300])
                    elif isinstance(st, (ast.Assign, ast.AnnAssign)):
                        value = st.value
                        name = None
                        if isinstance(st, ast.Assign) and st.targets and isinstance(st.targets[0], ast.Name):
                            name = st.targets[0].id
                        elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                            name = st.target.id
                        if name and isinstance(value, ast.Call):
                            fn = src(value.func, text)
                            if fn.endswith("Column") or fn.endswith("mapped_column"):
                                seg = src(value, text).replace("\n", " ")
                                cols.append((name, seg[:200]))
                            elif fn.endswith("relationship"):
                                extra.append(f"relationship {name}: {src(value, text)[:140]}")
                if tname:
                    tables[tname] = (cls.name, f.relative_to(backend).as_posix(), cols, extra)
    lines.append(f"Total tables: {len(tables)}")
    lines.append("")
    for t, (cls, file, cols, extra) in sorted(tables.items()):
        lines += [f"## {t}  (class {cls}, {file})", "", "| Column | Definition |", "|---|---|"]
        for c, seg in cols:
            lines.append(f"| {c} | `{seg}` |")
        for e in extra:
            lines.append(f"- {e}")
        lines.append("")
    # alembic summary
    for cand in (backend / "alembic" / "versions", backend / "migrations" / "versions"):
        if cand.exists():
            lines.append("## Migrations (in order of file name)")
            for f in sorted(cand.glob("*.py")):
                doc = ""
                m = re.search(r'"""(.*?)"""', read(f), re.S)
                if m:
                    doc = m.group(1).strip().splitlines()[0]
                lines.append(f"- {f.name}: {doc}")
    (out / "02_database.md").write_text("\n".join(lines), encoding="utf-8")
    return tables


# ---------------------------------------------------------------- backend map
def backend_map(backend: Path, out: Path):
    lines = ["# 03 Backend map: what is in each file and what it imports", ""]
    for f in sorted(walk(backend, {".py"})):
        rel = f.relative_to(backend).as_posix()
        if rel.startswith(("tests/", "alembic/")):
            continue
        text = read(f)
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        imports = sorted({
            (n.module if isinstance(n, ast.ImportFrom) and n.module else "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
        } - {""})
        local = [i for i in imports if i.startswith("app") or i.startswith(".")]
        lines += [f"## {rel}  ({nlines(f)} lines)", ""]
        mod_doc = ast.get_docstring(tree)
        if mod_doc:
            lines.append(f"Purpose: {mod_doc.splitlines()[0]}")
        items = []
        for n in tree.body:
            if isinstance(n, ast.ClassDef):
                items.append(f"- class `{n.name}`: {first_doc(n)}")
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = ", ".join(a.arg for a in n.args.args)
                items.append(f"- def `{n.name}({args})` line {n.lineno}: {first_doc(n)}")
        lines += items
        if local:
            lines.append(f"- Imports from our own code: {', '.join(local)}")
        lines.append("")
    (out / "03_backend_map.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- frontend
API_CALL = re.compile(r"""(?:api|apiClient|client)\s*\.\s*(get|post|put|patch|delete|getBlob|upload|postForm)\s*\(\s*([`'"])(.*?)\2""", re.S)
FETCH_CALL = re.compile(r"""fetch\(\s*([`'"])(.*?)\1""", re.S)


def frontend_routes(frontend: Path, out: Path):
    lines = ["# 04 Frontend routes (pages)", "", "| URL | Allowed roles | Public-only | Component | Source |", "|---|---|---|---|---|"]
    rows = []
    for f in walk(frontend, {".js", ".jsx", ".tsx"}):
        text = read(f)
        if "<Route" not in text:
            continue
        for m in re.finditer(r"<Route\s+path=\"([^\"]*)\"\s+element=\{(.*?)\}\s*/>", text, re.S):
            path, el = m.group(1), re.sub(r"\s+", " ", m.group(2))
            roles = re.search(r"allowedRoles=\{\[(.*?)\]\}", el)
            comps = re.findall(r"<([A-Z][A-Za-z0-9]+)", el)
            guard = [c for c in comps if c in ("ProtectedRoute", "PublicOnlyRoute")]
            comp = [c for c in comps if c not in ("ProtectedRoute", "PublicOnlyRoute", "Suspense")]
            rows.append((path, roles.group(1).replace("'", "").replace('"', "") if roles else ("any logged-in" if "ProtectedRoute" in guard else "public"),
                         "yes" if "PublicOnlyRoute" in guard else "no", ", ".join(comp), f.relative_to(frontend).as_posix()))
    for r in rows:
        lines.append(f"| `{r[0]}` | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    (out / "04_frontend_routes.md").write_text("\n".join(lines), encoding="utf-8")
    return rows


def frontend_api_map(frontend: Path, out: Path):
    calls = []
    for f in sorted(walk(frontend, {".js", ".jsx", ".tsx"})):
        text = read(f)
        rel = f.relative_to(frontend).as_posix()
        for m in API_CALL.finditer(text):
            line = text[:m.start()].count("\n") + 1
            calls.append((rel, line, m.group(1).upper(), m.group(3)))
        for m in FETCH_CALL.finditer(text):
            line = text[:m.start()].count("\n") + 1
            calls.append((rel, line, "FETCH", m.group(2)))
    lines = ["# 05 Frontend API calls", "", f"Total calls found: {len(calls)}", "", "| File:line | Method | Endpoint (as written in code) |", "|---|---|---|"]
    for rel, line, meth, ep in calls:
        lines.append(f"| {rel}:{line} | {meth} | `{ep}` |")
    (out / "05_frontend_api_map.md").write_text("\n".join(lines), encoding="utf-8")
    return calls


def frontend_map(frontend: Path, out: Path):
    lines = ["# 06 Frontend map", ""]
    hook_re = re.compile(r"\b(use[A-Z][A-Za-z]+)\s*\(")
    for f in sorted(walk(frontend, {".js", ".jsx", ".tsx"})):
        text = read(f)
        rel = f.relative_to(frontend).as_posix()
        imports = re.findall(r"import\s+(?:.+?)\s+from\s+['\"]([^'\"]+)['\"]", text)
        local = [i for i in imports if i.startswith(".")]
        comps = sorted(set(re.findall(r"(?:function|const)\s+([A-Z][A-Za-z0-9]+)\s*(?:=|\()", text)))
        hooks = sorted({h for h in hook_re.findall(text) if h not in ("useState", "useEffect", "useRef", "useMemo", "useCallback")})
        keys = sorted(set(re.findall(r"queryKey:\s*\[([^\]]*)\]", text)))
        lines += [f"## {rel}  ({nlines(f)} lines)", ""]
        if comps:
            lines.append(f"- Components/functions defined: {', '.join(comps)}")
        if hooks:
            lines.append(f"- Hooks used: {', '.join(hooks)}")
        if keys:
            lines.append(f"- React Query keys: {'; '.join(keys)}")
        if local:
            lines.append(f"- Imports our own files: {', '.join(local)}")
        lines.append("")
    (out / "06_frontend_map.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- config names only
def config_names(backend: Path, out: Path):
    lines = ["# 07 Configuration names (values are never read)", ""]
    cfg = None
    for cand in (backend / "app" / "core" / "config.py", backend / "core" / "config.py"):
        if cand.exists():
            cfg = cand
            break
    if cfg:
        text = read(cfg)
        tree = ast.parse(text)
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            lines.append(f"## class {cls.name} ({cfg.relative_to(backend).as_posix()})")
            for st in cls.body:
                if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                    lines.append(f"- `{st.target.id}`: {src(st.annotation, text)}")
    env_example = backend / ".env.example"
    if env_example.exists():
        lines += ["", "## .env.example variable names"]
        for ln in read(env_example).splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                lines.append(f"- `{ln.split('=', 1)[0].strip()}`")
    (out / "07_config_names.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- screen -> api -> file
def screen_to_api(calls, routes_rows, api_rows, out: Path):
    def norm(ep: str):
        ep = ep.split("?")[0]
        ep = re.sub(r"\$\{[^}]*\}", "{x}", ep)
        ep = re.sub(r"\{[^}]*\}", "{x}", ep)
        return ep.rstrip("/")

    backend_index = defaultdict(list)
    for r in api_rows:
        backend_index[(r[1], norm(r[0]))].append(r)
    lines = ["# 08 Screen to API connection (best effort, check by hand)", "",
             "| Frontend file | Call | Backend function | Who can call | Backend file |", "|---|---|---|---|---|"]
    unmatched = []
    for rel, line, meth, ep in calls:
        e = norm(ep)
        if not e.startswith("/api") and e.startswith("/"):
            e = "/api/v1" + e
        hit = None
        if meth in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            hit = backend_index.get((meth, e))
        if hit:
            for h in hit:
                lines.append(f"| {rel}:{line} | {meth} `{ep}` | {h[3]} | {h[2]} | {h[8]} |")
        else:
            unmatched.append((rel, line, meth, ep))
    lines += ["", "## Calls I could not match automatically (dynamic URLs or helper methods)", ""]
    for rel, line, meth, ep in unmatched:
        lines.append(f"- {rel}:{line} {meth} `{ep}`")
    used = {(m, norm(e if e.startswith('/api') else '/api/v1' + e)) for _, _, m, e in calls if e.startswith('/')}
    lines += ["", "## Backend endpoints that no frontend call matched (may be unused, or called dynamically)", ""]
    for (m, p), rs in sorted(backend_index.items(), key=lambda x: x[0][1]):
        if (m, p) not in used:
            lines.append(f"- {m} `{p}` ({rs[0][3]}, {rs[0][8]})")
    (out / "08_screen_to_api.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True)
    ap.add_argument("--frontend", required=True)
    ap.add_argument("--out", default="knowledge")
    a = ap.parse_args()
    backend, frontend, out = Path(a.backend), Path(a.frontend), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not backend.exists() or not frontend.exists():
        sys.exit("Backend or frontend folder not found. Check the paths.")
    overview(backend, frontend, out)
    api_rows = api_routes(backend, out)
    database(backend, out)
    backend_map(backend, out)
    routes_rows = frontend_routes(frontend, out)
    calls = frontend_api_map(frontend, out)
    frontend_map(frontend, out)
    config_names(backend, out)
    screen_to_api(calls, routes_rows, api_rows, out)
    total = sum(f.stat().st_size for f in out.glob("*.md"))
    print(f"Done. {len(api_rows)} endpoints, {len(calls)} frontend API calls. Wrote {len(list(out.glob('*.md')))} files ({total // 1024} KB) to {out}")


if __name__ == "__main__":
    main()
