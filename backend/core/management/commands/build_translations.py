"""
Build the Shona and Ndebele catalogues without GNU gettext.

    python manage.py build_translations           # extract, merge, validate, compile
    python manage.py build_translations --check   # fail if any string is untranslated

Source of truth: locale/translations_*.py — rows of (English, chiShona, isiNdebele),
written to be easy for native speakers to review. Writes locale/<lang>/LC_MESSAGES/django.po/.mo
and locale/review_sheet.csv.
"""
import csv
import glob
import importlib.util
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

LANGS = {"sn": 1, "nd": 2}
PLACEHOLDER = re.compile(r"%\(\w+\)s|%%")
TAG = re.compile(r"</?\w+")


def unquote(lit):
    q = lit[0]
    return lit[1:-1].replace("\\" + q, q).replace("\\\\", "\\")


def block_to_msgid(body):
    out = []
    for part in re.split(r"(\{\{\s*[\w.]+\s*\}\})", body):
        m = re.fullmatch(r"\{\{\s*([\w.]+)\s*\}\}", part)
        out.append("%%(%s)s" % m.group(1) if m else part.replace("%", "%%"))
    return "".join(out)


def extract(base: Path):
    msgs = {}

    def add(mid, plural=None, ref=""):
        if mid.strip():
            e = msgs.setdefault(mid, {"plural": None, "refs": []})
            e["plural"] = plural or e["plural"]
            if ref not in e["refs"]:
                e["refs"].append(ref)

    for path in glob.glob(str(base / "core/templates/**/*.html"), recursive=True):
        rel = str(Path(path).relative_to(base))
        src = open(path, encoding="utf-8").read()
        for m in re.finditer(r"""\{%\s*(?:translate|trans)\s+("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')(?:\s+[^%]*)?%\}""", src):
            add(unquote(m.group(1)), ref=rel)
        for m in re.finditer(r"\{%\s*blocktranslate([^%]*)%\}(.*?)\{%\s*endblocktranslate\s*%\}", src, re.S):
            args, body = m.group(1), m.group(2)
            if "trimmed" in args:
                body = " ".join(body.split())
            if "{% plural %}" in body:
                sing, plur = body.split("{% plural %}")
                add(block_to_msgid(sing), block_to_msgid(plur), ref=rel)
            else:
                add(block_to_msgid(body), ref=rel)
    py = re.compile(r"""\b(?:_|_t|gettext|gettext_lazy)\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')\s*[),%]""")
    for path in glob.glob(str(base / "core/**/*.py"), recursive=True):
        if "/migrations/" in path or "tests" in path or "/management/" in path:
            continue
        for m in py.finditer(open(path, encoding="utf-8").read()):
            add(unquote(m.group(1)), ref=str(Path(path).relative_to(base)))
    return msgs


def load_rows(base: Path):
    rows = {}
    for path in sorted((base / "locale").glob("translations_*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for row in mod.ROWS:
            rows[row[0]] = row
    return rows


def same_shape(a, b):
    return sorted(PLACEHOLDER.findall(a)) == sorted(PLACEHOLDER.findall(b)) and sorted(TAG.findall(a)) == sorted(TAG.findall(b))


class Command(BaseCommand):
    help = "Extract, merge, validate and compile Shona and Ndebele translations (uses polib, no gettext needed)."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Exit with an error if anything is untranslated")

    def handle(self, *args, **opts):
        try:
            import polib
        except ImportError:
            raise CommandError("pip install polib")
        base = Path(settings.BASE_DIR)
        msgs, rows = extract(base), load_rows(base)
        problems, missing = [], []

        for code, col in LANGS.items():
            po = polib.POFile()
            po.metadata = {
                "Project-Id-Version": "smart-dzimbabwe", "Language": code,
                "MIME-Version": "1.0", "Content-Type": "text/plain; charset=UTF-8",
                "Content-Transfer-Encoding": "8bit", "Plural-Forms": "nplurals=2; plural=(n != 1);",
            }
            for mid, info in msgs.items():
                row = rows.get(mid)
                tr = row[col] if row else None
                occ = [(r, "") for r in info["refs"]]
                if info["plural"]:
                    sing, plur = (tr if isinstance(tr, (tuple, list)) else (tr, tr)) if tr else ("", "")
                    for t, src in ((sing, mid), (plur, info["plural"])):
                        if t and not same_shape(src, t):
                            problems.append(f"[{code}] {src!r} -> {t!r}")
                    po.append(polib.POEntry(msgid=mid, msgid_plural=info["plural"],
                                            msgstr_plural={0: sing or "", 1: plur or ""}, occurrences=occ))
                else:
                    t = tr[0] if isinstance(tr, (tuple, list)) else tr
                    if t and not same_shape(mid, t):
                        problems.append(f"[{code}] {mid!r} -> {t!r}")
                    po.append(polib.POEntry(msgid=mid, msgstr=t or "", occurrences=occ))
                if not row and code == "sn":
                    missing.append(mid)
            out = base / "locale" / code / "LC_MESSAGES"
            out.mkdir(parents=True, exist_ok=True)
            po.save(str(out / "django.po"))
            po.save_as_mofile(str(out / "django.mo"))
            self.stdout.write(f"{code}: {po.percent_translated()}% translated, {len(po)} strings")

        with open(base / "locale" / "review_sheet.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["English", "chiShona (draft)", "isiNdebele (draft)", "Reviewer notes"])
            for mid in msgs:
                row = rows.get(mid, (mid, "", ""))
                fmt = lambda v: " | ".join(v) if isinstance(v, (tuple, list)) else (v or "")
                w.writerow([mid, fmt(row[1]), fmt(row[2]), ""])

        unused = [k for k in rows if k not in msgs]
        if unused:
            self.stdout.write(self.style.WARNING(f"{len(unused)} rows no longer used: {unused[:5]}"))
        if problems:
            raise CommandError("Placeholder/HTML mismatches:\n" + "\n".join(problems))
        if missing:
            msg = f"{len(missing)} strings have no translation row: {missing[:8]}"
            if opts["check"]:
                raise CommandError(msg)
            self.stdout.write(self.style.WARNING(msg))
        self.stdout.write(self.style.SUCCESS("Catalogues compiled. Review sheet: locale/review_sheet.csv"))
