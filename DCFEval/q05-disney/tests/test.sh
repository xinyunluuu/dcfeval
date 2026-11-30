#!/bin/bash
set -eu
mkdir -p /logs/verifier
exec /usr/bin/python3 /tests/grade.py
