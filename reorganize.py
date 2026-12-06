"""Move each phase's code into a src/ folder, without changing how anything runs.

Run it once from the repository root:

    py reorganize.py            # show what would move, then do it
    py reorganize.py --dry-run  # only show what would move

What moves into "Phase N/src": the .py files, templates/, static/, the package
folders (monitoring, reports, sensors), the SQL in database/, and Phase 2's loose
web pages. What stays in the phase folder: README, requirements, .env, .gitignore,
docs/, esp32/, Fritzing/, barcodes/, the task description, and the live database.

A one-line app.py launcher is written at the phase root, so "python app.py" keeps
working exactly as before. Running the script twice is harmless.
"""

import os
import subprocess
import sys

DRY_RUN = "--dry-run" in sys.argv
ROOT = os.path.dirname(os.path.abspath(__file__))
PHASES = ("Phase 1", "Phase 2", "Phase 3", "Phase 4")
KEEP_IN_PHASE_FOLDER = {
    "README.md", "requirements.txt", "requirements-windows.txt", ".env", ".env.example",
    ".gitignore", "docs", "esp32", "Fritzing", "barcodes", "venv", "__pycache__",
    "TasksDescription", "src", "reorganize.py",
}
CODE_FOLDERS = {"templates", "static", "monitoring", "reports", "sensors"}

LAUNCHER = '''"""Start {title}.

The application code lives in src/; this launcher keeps `python app.py` working
from the phase folder, so run commands, the Raspberry Pi service and the README
stay the same after the move.
"""

import os
import runpy
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
sys.path.insert(0, SRC)
runpy.run_path(os.path.join(SRC, "app.py"), run_name="__main__")
'''

TITLES = {
    "Phase 1": "Phase 1 (registration, LEDs and buzzer)",
    "Phase 2": "Phase 2 (refrigerator monitoring)",
    "Phase 3": "Phase 3 (the store and self-checkout)",
    "Phase 4": "Phase 4 (the whole smart store)",
}

# The live database and .env stay in the phase folder, so an existing database is
# still found after the code moves one level down.
PATCHES = [
    ("Phase 1/src/app.py",
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n'
     'DATABASE_PATH = os.path.join(BASE_DIR, "database", "smartstore.db")',
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))     # src/: the code, pages and styles\n'
     'PROJECT_DIR = os.path.dirname(BASE_DIR)                  # the phase folder: the database lives here\n'
     'DATABASE_PATH = os.path.join(PROJECT_DIR, "database", "smartstore.db")'),
    ("Phase 1/src/app.py",
     'os.makedirs(os.path.join(BASE_DIR, "database"), exist_ok=True)',
     'os.makedirs(os.path.join(PROJECT_DIR, "database"), exist_ok=True)'),
    ("Phase 2/src/app.py",
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n'
     'DATABASE_PATH = os.path.join(BASE_DIR, "phase2.db")',
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))     # src/: the code and the web pages\n'
     'PROJECT_DIR = os.path.dirname(BASE_DIR)                  # the phase folder: the database and .env\n'
     'DATABASE_PATH = os.path.join(PROJECT_DIR, "phase2.db")'),
    ("Phase 3/src/db.py",
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n'
     'DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "smartstore.db"))',
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))          # src/: the code and the SQL\n'
     'PROJECT_DIR = os.path.dirname(BASE_DIR)                       # the phase folder: data and .env\n'
     'DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(PROJECT_DIR, "smartstore.db"))'),
    ("Phase 4/src/db.py",
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n'
     'DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "smartstore.db"))',
     'BASE_DIR = os.path.dirname(os.path.abspath(__file__))          # src/: the code and the SQL\n'
     'PROJECT_DIR = os.path.dirname(BASE_DIR)                       # the phase folder: data and .env\n'
     'DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(PROJECT_DIR, "smartstore.db"))'),
    ("Phase 4/src/config.py",
     'BASE_DIR = Path(__file__).resolve().parent\n'
     '# Must run before db.py is imported: db.py reads DATABASE_PATH from the environment.\n'
     'load_dotenv(BASE_DIR / ".env")',
     'BASE_DIR = Path(__file__).resolve().parent        # src/\n'
     'PROJECT_DIR = BASE_DIR.parent                    # the phase folder, where .env sits\n'
     '# Must run before db.py is imported: db.py reads DATABASE_PATH from the environment.\n'
     '# The file next to the README is the normal place; one inside src/ also works.\n'
     'load_dotenv(PROJECT_DIR / ".env")\n'
     'load_dotenv(BASE_DIR / ".env")'),
]


def moves_for(phase):
    """Every entry of this phase folder that belongs in src/."""
    folder = os.path.join(ROOT, phase)
    chosen = []
    for name in sorted(os.listdir(folder)):
        if name in KEEP_IN_PHASE_FOLDER or name.endswith((".docx", ".pdf", ".db")):
            continue
        if os.path.exists(os.path.join(folder, "src", name)):
            continue  # already moved; what is left at the root is the launcher
        if name == "database":
            # Only when it holds the SQL; a folder with just the live database stays put.
            if not any(f.endswith(".sql") for f in os.listdir(os.path.join(folder, name))):
                continue
        elif name not in CODE_FOLDERS and not name.endswith((".py", ".html", ".css", ".js")):
            continue
        chosen.append(name)
    return chosen


def tracked(path):
    return subprocess.run(["git", "ls-files", "--error-unmatch", path],
                          cwd=ROOT, capture_output=True).returncode == 0


def main():
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        sys.exit("Run this from the Smart-store folder (the one with the .git folder in it).")
    for phase in PHASES:
        if not os.path.isdir(os.path.join(ROOT, phase)):
            continue
        names = moves_for(phase)
        if not names:
            print(f"{phase}: already organized")
        else:
            print(f"{phase}: moving {len(names)} item(s) into src/ -> {', '.join(names)}")
        if DRY_RUN:
            continue
        src = os.path.join(ROOT, phase, "src")
        os.makedirs(src, exist_ok=True)
        for name in names:
            source = os.path.join(phase, name)
            target = os.path.join(phase, "src", name)
            if tracked(source):
                subprocess.run(["git", "mv", source, target], cwd=ROOT, check=True)
            else:
                os.rename(os.path.join(ROOT, source), os.path.join(ROOT, target))
        launcher = os.path.join(ROOT, phase, "app.py")
        with open(launcher, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(LAUNCHER.format(title=TITLES[phase]))

    if DRY_RUN:
        print("\nDry run: nothing was moved.")
        return

    for path, old, new in PATCHES:
        full = os.path.join(ROOT, path)
        if not os.path.exists(full):
            continue
        text = open(full, encoding="utf-8").read()
        if new in text:
            continue
        if old not in text:
            print(f"  ! {path}: could not apply the database-path fix; tell Claude so it can be done by hand")
            continue
        open(full, "w", encoding="utf-8", newline="\n").write(text.replace(old, new, 1))
        print(f"  patched {path}")

    print("\nDone. Check it, then commit:")
    print("   python \"Phase 4/app.py\"      (Ctrl+C to stop)")
    print("   git add -A && git commit -m \"Move each phase's code into src/\" && git push")


if __name__ == "__main__":
    main()
