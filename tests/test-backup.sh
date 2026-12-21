# ABOUTME: Runs the Python backup tests through the repository test target.
# ABOUTME: Uses a temporary output directory for each filesystem test.
set -euo pipefail
python3 -B -m unittest discover -s tests -v
