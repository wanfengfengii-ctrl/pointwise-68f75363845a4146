"""Single runtime checklist entry.

The runtime manifest only accepts one argv command per ``verify``/``demo``
field, so this entry runs the preserved original checks/sample first and then
the turnback relay checks/demo, stopping with a non-zero code as soon as one
step fails.
"""
import argparse
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable

REGRESSION = [PYTHON, '-B', 'check_project.py']
TURNBACK_VERIFY = [PYTHON, '-B', '-m', 'examples.turnback_drill', 'verify']
WORKDAY_DEMO = [
    PYTHON, '-B', '-m', 'examples.workday',
    '--config', 'examples/demo-config.json',
    '--requests', 'examples/workday.json',
]
TURNBACK_DEMO = [PYTHON, '-B', '-m', 'examples.turnback_drill', 'demo']


def run_steps(steps) -> int:
    for label, argv in steps:
        print(f'=== {label}: {" ".join(argv)} ===', file=sys.stderr, flush=True)
        result = subprocess.run(argv, cwd=ROOT)
        if result.returncode != 0:
            print(f'--- {label} failed with exit code {result.returncode} ---', file=sys.stderr, flush=True)
            return result.returncode
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Run the corridor duty runtime checklist.')
    parser.add_argument('mode', choices=('verify', 'demo'))
    args = parser.parse_args(argv)
    if args.mode == 'verify':
        steps = (
            ('original regression (tests package)', REGRESSION),
            ('turnback two-gate relay verification', TURNBACK_VERIFY),
        )
    else:
        steps = (
            ('workday fixed-direction sample', WORKDAY_DEMO),
            ('turnback relay demo', TURNBACK_DEMO),
        )
    return run_steps(steps)


if __name__ == '__main__':
    raise SystemExit(main())
