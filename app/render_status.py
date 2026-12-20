from contextlib import contextmanager


@contextmanager
def track(output,role):
    """Called under the shared render lock. Keep counters across service restarts."""
    path=output/('.failures-'+role)
    try:
        yield
    except Exception:
        n=int(path.read_text()) if path.exists() else 0
        tmp=path.with_suffix('.tmp')
        tmp.write_text(str(n+1))
        tmp.replace(path)
        raise
    else:
        path.unlink(missing_ok=True)
