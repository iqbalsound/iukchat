"""Run all tests, then exit without Qt's shutdown clean-up, which can crash. SPDX-License-Identifier: MIT"""
import os, sys, unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
suite = unittest.defaultTestLoader.discover(os.path.dirname(os.path.abspath(__file__)))
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.stdout.flush()
sys.stderr.flush()
os._exit(0 if result.wasSuccessful() else 1)
