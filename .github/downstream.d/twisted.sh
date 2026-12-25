#!/bin/bash -ex

case "${1}" in
    install)
        git clone --filter=blob:none https://github.com/twisted/twisted
        git -C twisted checkout -q 33e9aa419b7abb35c832e196f8a9b51ebf06a0c1  # seal: pin to the last commit before the 43.0.3 release (2024-10-18); HEAD has moved on 2 years
        cd twisted
        git rev-parse HEAD
        pip install ".[all_non_platform]"
        # seal: give the suite what it otherwise skips for: GLib/GTK object
        # introspection for the GI reactor tests (PyGObject), an X display (Xvfb)
        # for the GTK and Tkinter tests, subunit for the SubunitReporter tests,
        # the es_AR.UTF-8 locale, and the MySQL database + driver
        # twisted.test.test_adbapi connects to as twisted_test/twisted_test.
        sudo apt-get update
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
            libgirepository1.0-dev libcairo2-dev gir1.2-glib-2.0 gir1.2-gtk-3.0 pkg-config \
            libmysqlclient-dev locales xvfb xauth
        sudo locale-gen es_AR.UTF-8
        pip install PyGObject python-subunit "psycopg[binary]" mysqlclient
        sudo systemctl start mysql.service
        mysql -uroot -proot -e "CREATE DATABASE twisted_test; CREATE USER 'twisted_test'@'localhost' IDENTIFIED BY 'twisted_test'; GRANT ALL PRIVILEGES ON twisted_test.* TO 'twisted_test'@'localhost'; FLUSH PRIVILEGES;"
        python -c "import MySQLdb; MySQLdb.connect(db='twisted_test', user='twisted_test', passwd='twisted_test').close(); print('MySQL twisted_test reachable')"
        # MySQL runs only for the serial test_adbapi pass (see run below).
        sudo systemctl stop mysql.service
        python -c "import gi; gi.require_version('GLib', '2.0'); from gi.repository import GLib; print('gi', gi.__version__)"
        ;;
    run)
        cd twisted
        # seal: twisted.names.test.test_examples locates docs/names/examples via
        # $TOX_INI_DIR (the repo root under tox).
        export TOX_INI_DIR="$PWD"
        # seal: tee the trial output, then repeat its totals and one line per skip
        # reason as the job's last output (trial's own [SKIPPED] blocks scroll far
        # above the end of the log). The step exits with trial's status.
        xvfb-run -a python -m twisted.trial -j4 src/twisted 2>&1 | tee /tmp/seal-twisted-trial.log
        status=${PIPESTATUS[0]}
        # seal: the MySQL ADBAPI tests share one twisted_test database and table,
        # so -j4 workers running MySQLADBAPITests and MySQLReconnectTests at once
        # drop/create each other's table; run test_adbapi again serially with the
        # MySQL server up (it is stopped during the parallel run above).
        sudo systemctl start mysql.service
        python -m twisted.trial twisted.test.test_adbapi 2>&1 | tee /tmp/seal-twisted-adbapi.log
        adbapi_status=${PIPESTATUS[0]}
        sudo systemctl stop mysql.service
        echo "seal: full suite (python -m twisted.trial -j4 src/twisted, MySQL server stopped):"
        python "${GITHUB_WORKSPACE}/.github/bin/seal_trial_report.py" /tmp/seal-twisted-trial.log
        echo "seal: twisted.test.test_adbapi, serial, MySQL server up (the MySQL 'Cannot access db' skips above run here):"
        python "${GITHUB_WORKSPACE}/.github/bin/seal_trial_report.py" /tmp/seal-twisted-adbapi.log
        python - <<'EOF'
import psycopg
try:
    psycopg.connect(database="twisted_test", user="twisted_test", password="twisted_test")
except psycopg.ProgrammingError as exc:
    print(f"seal: the Psycopg 'Cannot access db' skips are a twisted bug: its PsycopgConnector passes database=, which psycopg {psycopg.__version__} rejects before connecting ({exc})")
EOF
        echo "seal: the PyPgSQL, pysqlite2 and Firebird 'Cannot access db' skips need pyPgSQL, pysqlite2 and kinterbasdb, Python-2-only DB-API drivers with no Python 3 release; they cannot be installed on Python 3.12"
        [ "$status" -eq 0 ] && [ "$adbapi_status" -eq 0 ]
        ;;
    *)
        exit 1
        ;;
esac
