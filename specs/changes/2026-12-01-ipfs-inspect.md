# Inspect the shared change index

Implement IPFS-007 using the daemon's existing index reader and authenticated transport. Add CLI help, setup documentation, and coverage for directory contents, empty indexes and daemon discovery. Check the affected Python files and run IPFS tests, including live Kubo when available.

2026-12-01, Python 3.12. With Kubo on PATH and GC_TEST_KUBO=1, pytest -q on tests/test_ipfs.py and tests/test_interfaces.py passed all 28 tests from /tmp, including the live two-peer integration. Initial collection from pygc/ encountered the checkout's enrolled metadata and required a running daemon. Ruff lint and formatting passed on the five affected Python files. Mypy passed on src with the previously failing rules-merger-can-merge file excluded. git diff --check passed.
