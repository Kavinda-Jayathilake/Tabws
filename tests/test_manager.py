import pytest

from tabws import db, manager
from tabws.models import Tab


def tab(window=7, index=0, **extra):
    return Tab(window_id=window, index=index, url="https://example.com",
               active=False, pinned=False, **extra)


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(tmp_path / "test.db")
    yield connection
    connection.close()


def test_save_skips_private_tabs_and_renumbers_windows(conn):
    tabs = [tab(window=7), tab(window=42), tab(window=50, incognito=True)]
    assert manager.save(conn, "net", tabs) == 2
    assert [t.window_id for t in db.read_tabs(conn, "net")] == [0, 1]


def test_overwrite_needs_force(conn):
    manager.save(conn, "net", [tab(), tab(index=1)])
    with pytest.raises(manager.WorkspaceError):
        manager.save(conn, "net", [tab()])
    manager.save(conn, "net", [tab()], force=True)
    assert db.list_workspaces(conn)[0][3] == 1


def test_delete_removes_workspace_and_tabs(conn):
    manager.save(conn, "net", [tab()])
    db.delete_workspace(conn, "net")
    assert not db.exists(conn, "net")
    assert db.read_tabs(conn, "net") == []
