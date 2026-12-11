import os
import tempfile

_fd, _db_path = tempfile.mkstemp(suffix=".test.db")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine  # noqa: E402
import models  # noqa: E401, F401
from main import app  # noqa: E402

Base.metadata.create_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def limpar_banco(db_session):
    yield
    for tabela in reversed(Base.metadata.sorted_tables):
        db_session.execute(tabela.delete())
    db_session.commit()