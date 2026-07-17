import psycopg2

# Holds the current user's analysed-database connection details.
# Set once when the user connects (via the API); read wherever a connection to the
# analysed database is needed (e.g. deep in the execution layer), so the details
# don't have to be threaded through every function.
# Prototype-level: a single module global. Production would use per-user sessions.
_current_details = {}


def set_user_details(details):
    """Store the current user's connection details (called on a successful connect)."""
    _current_details.clear()
    _current_details.update(details)


def get_user_details():
    """Return the stored connection details, or raise if none set yet."""
    if not _current_details:
        raise RuntimeError("No database connection details set. Connect first.")
    return dict(_current_details)


def get_user_db(dbname=None, user=None, password=None, host=None, port=5432):
    """Connect to the user's analysed database.

    Called with arguments  -> uses those (e.g. the /connect endpoint testing details).
    Called with no arguments -> uses the stored current details (set on connect),
    so callers deep in the stack (run_readonly, pipeline) don't need the details
    passed down to them.
    """
    if dbname is None:
        details = get_user_details()
        return psycopg2.connect(
            dbname=details["dbname"],
            user=details["user"],
            password=details["password"],
            host=details["host"],
            port=details.get("port", 5432),
        )
    return psycopg2.connect(
        dbname=dbname, user=user, password=password, host=host, port=port,
    )


def get_app_db():
    """Connect to the application's own database (fixed, ours)."""
    return psycopg2.connect(
        dbname="bi_app",
        user="postgres",
        password="postgres",
        host="localhost",
    )