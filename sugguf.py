#!/usr/bin/env python3
"""SUGGUF, a chat template reviewer for local models. This is the file to run: python sugguf.py --help"""
import sys

if sys.version_info < (3, 9):
    sys.exit("Python 3.9 or later is needed. This one is " + sys.version.split()[0])
from importlib.util import find_spec
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # The isolated process of a template starts without it.
from model_reviewer import render

if render.FLAG in sys.argv[1:2]:
    render.main()
if not (find_spec("textual") and find_spec("jinja2")):
    sys.exit("Its libraries are missing. Install them once, in this folder:\n  " + (
        "python -m pip install -r requirements.txt" if os.name == "nt" else
        "python3 -m venv .venv\n  .venv/bin/python -m pip install -r requirements.txt\nThen start it with:\n  .venv/bin/python sugguf.py"))
from model_reviewer import cli

sys.exit(cli.main())
