#!/usr/bin/env sh
set -eu
case $0 in
    */*) script_dir=${0%/*} ;;
    *) script_dir=. ;;
esac
script_dir=$(CDPATH='' cd -P -- "$script_dir" && pwd)
exec "${ACADEMIC_REPORT_PYTHON:-python3}" "$script_dir/manage_skill.py" install "$@"
