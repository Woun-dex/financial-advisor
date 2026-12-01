"""Persistent checkpointing (AI-012): PostgreSQL in deployment, SQLite for local use."""

import sqlite3
from contextlib import contextmanager


@contextmanager
def checkpointer(database_url: str):
    if database_url.startswith("postgresql"):
        from langgraph.checkpoint.postgres import PostgresSaver

        url = "postgresql://" + database_url.split("://", 1)[1]
        with PostgresSaver.from_conn_string(url) as saver:
            saver.setup()
            yield saver
    elif database_url.startswith("sqlite:///"):
        from langgraph.checkpoint.sqlite import SqliteSaver

        connection = sqlite3.connect(database_url[len("sqlite:///"):], check_same_thread=False)
        try:
            yield SqliteSaver(connection)
        finally:
            connection.close()
    else:
        raise ValueError("Checkpointing needs a PostgreSQL or file-based SQLite database URL.")
