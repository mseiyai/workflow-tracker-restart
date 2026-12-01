"""Give each API request its own SQLAlchemy session."""

from fastapi import Request


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
