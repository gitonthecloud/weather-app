#!/bin/sh
# This script verifies that the package can be built and installed cleanly.
# It is intended to be run from the root of the repository, packages/weatherlib.

# Stop the script if any command fails
set -e

stepMarker='------------> '

echo "${stepMarker} Removing existing weather library installation..."
python -m pip uninstall weatherlib

# Abort the script if user chooses not to uninstall the existing weatherlib package
# or if the uninstallation fails for any reason.
python -m pip show weatherlib >/dev/null 2>&1 && {
    echo "weatherlib still exists, aborting."
    exit 1
}

echo "${stepMarker} Removing existing build artifacts..."
rm -fr ./dist ./build ./weatherlib.egg-info /tmp/clean

# Use the pip that is associated with the current Python interpreter to install build and pytest
echo "${stepMarker} Installing build and pytest..."
python -m pip install build pytest

# editable install for development
echo "${stepMarker} Installing the package in editable mode for development..."
python -m pip install -e ".[dev]"

# tests against the source tree
echo "${stepMarker} Running tests against the source tree..."
pytest

# creates dist/*.whl and dist/*.tar.gz
echo "${stepMarker} Building the package..."
python -m build

echo "${stepMarker} Testing installation of built package..."
python -m venv /tmp/clean && /tmp/clean/bin/pip install "dist/weatherlib-0.1.0-py3-none-any.whl[dev]"

# cd /tmp && /tmp/clean/bin/python -c "import weatherlib; print(weatherlib.__version__)"
echo "${stepMarker} Verifying the installed package..."
cd /tmp && /tmp/clean/bin/python -c "
import weatherlib
print('module=', weatherlib)
print('file=', weatherlib.__file__)
print('has_version=', hasattr(weatherlib, '__version__'))
"

echo "${stepMarker} Running tests against the installed package..."
cd - && /tmp/clean/bin/python -m pytest

# If the script reaches this point, it means that the package was built, installed, and tested successfully.
echo "${stepMarker} All tests passed. The package can be built and installed cleanly."

echo "${stepMarker} Cleaning up..."
python -m pip uninstall -y weatherlib
rm -fr ./dist ./build ./weatherlib.egg-info /tmp/clean
