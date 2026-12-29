from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.pool import NullPool


def neon_engine(value: str, *, migration: bool = False) -> Engine:
    try:
        url = make_url(value)
    except ArgumentError:
        raise ValueError("Expected a Neon PostgreSQL connection URL") from None
    host = url.host or ""
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg"}
        or not host.endswith(".neon.tech")
        or host.split(".")[0].endswith("-pooler") == migration
        or not all((url.username, url.password, url.database))
        or url.port not in {None, 5432}
    ):
        kind = "direct migration" if migration else "pooled runtime"
        raise ValueError(f"Expected a {kind} Neon PostgreSQL URL")
    # Rebuild libpq options so the supplied URL cannot override TLS or the host.
    # NullPool leaves connection accounting and pooling with Neon.
    return create_engine(
        url.set(drivername="postgresql+psycopg", query={}),
        connect_args={
            "sslmode": "verify-full",
            "sslrootcert": "system",
            "channel_binding": "require",
            "connect_timeout": 10,
            "prepare_threshold": None,
        },
        poolclass=NullPool,
        hide_parameters=True,
    )
