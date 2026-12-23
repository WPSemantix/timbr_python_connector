"""Offline tests: they need Java, but no Timbr server."""
import datetime
import threading
import time

import jpype
import pandas as pd
import pytest

import pytimbr
from pytimbr import timbr_connector, timbr_jdbapi


class StubResultSet:
  """Behaves like a JDBC result set. Each column is a (name, java.sql.Types name) pair."""

  def __init__(self, columns, rows):
    self.columns = columns
    self.rows = rows
    self.index = -1
    self.last_value = None

  def next(self):
    self.index += 1
    return self.index < len(self.rows)

  def _get(self, col):
    self.last_value = self.rows[self.index][col - 1]
    return self.last_value

  getString = getBoolean = getByte = getShort = getInt = getLong = getDouble = _get
  getTimestamp = getTime = getDate = getBigDecimal = _get

  def wasNull(self):
    return self.last_value is None

  def setFetchSize(self, size):
    pass

  def close(self):
    pass

  def getMetaData(self):
    return self

  def getColumnCount(self):
    return len(self.columns)

  def getColumnName(self, col):
    return self.columns[col - 1][0]

  def getColumnType(self, col):
    return getattr(jpype.java.sql.Types, self.columns[col - 1][1])

  def getColumnDisplaySize(self, col):
    return 10

  getPrecision = getScale = isNullable = getColumnDisplaySize


class StubJdbcConnection:
  """Stands in for the JDBC connection and its prepared statement."""

  def __init__(self, columns, rows):
    self.columns = columns
    self.rows = rows
    self.queries = []
    self.parameters = {}
    self.closed = False

  def prepareStatement(self, query):
    self.queries.append(query)
    return self

  def setObject(self, position, value):
    self.parameters[position] = value

  def execute(self):
    return True

  def getResultSet(self):
    return StubResultSet(self.columns, self.rows)

  def rollback(self):
    pass

  def close(self):
    self.closed = True


def connect_to_closed_port():
  """Loads the real driver. Nothing listens on port 1, so connecting must fail."""
  with pytest.raises(Exception) as error:
    pytimbr.get_connection("127.0.0.1", "1", "my_ontology", "my_user", "my_password", "false")
  return str(error.value)


@pytest.fixture(scope="module", autouse=True)
def java():
  connect_to_closed_port()


def stub_connection(columns, rows):
  return timbr_jdbapi.Connection(StubJdbcConnection(columns, rows), timbr_jdbapi._converters)


def fetch_value(type_name, value):
  with stub_connection([("value", type_name)], [(value,)]).cursor() as curs:
    curs.execute("SELECT 1")
    return curs.fetchone()[0]


# Connection functions

@pytest.fixture
def connect_calls(monkeypatch):
  calls = []
  monkeypatch.setattr(timbr_jdbapi, "connect", lambda *args: calls.append(args) or "connection")
  return calls

@pytest.mark.parametrize("function_name", ["get_connection", "getConnection"])
def test_connection_url(connect_calls, function_name):
  connection = getattr(pytimbr, function_name)(
    "example.com", "11000", "my_ontology", "my_user", "my_password", "false", "/my-path")

  assert connection == "connection"
  assert connect_calls == [(
    timbr_connector.jdbc_driver,
    "jdbc:hive2://example.com:11000/my_ontology;transportMode=http;ssl=false;httpPath=/my-path",
    ["my_user", "my_password"],
    timbr_connector.jars_path,
  )]

@pytest.mark.parametrize("function_name", ["get_connection", "getConnection"])
def test_connection_defaults_use_ssl(connect_calls, function_name):
  getattr(pytimbr, function_name)("example.com", "443", "my_ontology", "my_user", "my_password")

  # The legacy function sends "True"; the driver ignores case
  assert connect_calls[0][1].lower().endswith(";ssl=true;httppath=/timbr-server")

@pytest.mark.parametrize("function_name", ["get_jdbc_connection", "getJdbcConnection"])
def test_jdbc_url_is_not_changed(connect_calls, function_name):
  getattr(pytimbr, function_name)("jdbc:hive2://example.com:443/my_ontology", "my_user", "my_password")

  assert connect_calls[0][1:3] == ("jdbc:hive2://example.com:443/my_ontology", ["my_user", "my_password"])


# Driver, threads and errors

def test_bundled_driver_loads():
  assert "Could not open client transport" in connect_to_closed_port()

# A deprecated JPype call would raise here, and replace the expected driver error
@pytest.mark.filterwarnings("error")
def test_connect_from_another_thread():
  errors = []
  def connect():
    try:
      pytimbr.get_connection("127.0.0.1", "1", "my_ontology", "my_user", "my_password", "false")
    except Exception as error:
      errors.append(str(error))

  thread = threading.Thread(target=connect)
  thread.start()
  thread.join()

  assert len(errors) == 1
  assert "Could not open client transport" in errors[0]

@pytest.mark.parametrize("message", [
  "failed: user=my_user;password=my_password;",
  "failed: USER 'my_user', PASSWORD 'my_password'",
])
def test_credentials_are_masked_in_errors(monkeypatch, message):
  def fail(*args):
    raise RuntimeError(message)
  monkeypatch.setattr(timbr_jdbapi, "_jdbc_connect", fail)

  with pytest.raises(Exception) as error:
    pytimbr.get_connection("example.com", "443", "my_ontology", "my_user", "my_password")

  assert "XXXXXXXXXX" in str(error.value)
  assert "my_user" not in str(error.value)
  assert "my_password" not in str(error.value)


# Cursor and pandas

COLUMNS = [("name", "VARCHAR"), ("amount", "INTEGER")]
ROWS = [("first", 1), ("second", 2), ("third", None)]

def test_cursor_fetch_and_description():
  with stub_connection(COLUMNS, ROWS).cursor() as curs:
    curs.execute("SELECT * FROM my_table")
    assert [(col[0], col[1]) for col in curs.description] == [
      ("name", timbr_jdbapi.STRING), ("amount", timbr_jdbapi.NUMBER)]
    assert curs.fetchone() == ["first", 1]
    assert curs.fetchall() == [["second", 2], ["third", None]]

    curs.execute("SELECT * FROM my_table")
    assert curs.fetchmany(2) == [["first", 1], ["second", 2]]

def test_query_parameters():
  connection = stub_connection(COLUMNS, ROWS)
  with connection.cursor() as curs:
    curs.execute("SELECT * FROM my_table WHERE name = ? AND amount = ?", ("first", 1))

  assert connection.jconn.queries == ["SELECT * FROM my_table WHERE name = ? AND amount = ?"]
  assert connection.jconn.parameters == {1: "first", 2: 1}

def test_closed_connection_rejects_queries():
  with stub_connection(COLUMNS, ROWS) as connection:
    curs = connection.cursor()

  assert connection.jconn.closed
  with pytest.raises(timbr_jdbapi.Error):
    curs.execute("SELECT 1")

def test_pandas_read_sql():
  df = pd.read_sql("SELECT * FROM my_table", stub_connection(COLUMNS, ROWS[:2]))

  assert df.to_dict("list") == {"name": ["first", "second"], "amount": [1, 2]}


# Type conversion

@pytest.mark.parametrize("value, expected", [
  ("2024-01-02 03:04:05", "2024-01-02 03:04:05"),
  ("2024-01-02 03:04:05.5", "2024-01-02 03:04:05.500000"),
  ("2024-01-02 03:04:05.005", "2024-01-02 03:04:05.005000"),
  ("2024-01-02 03:04:05.000001", "2024-01-02 03:04:05.000001"),
  ("2024-01-02 03:04:05.123456789", "2024-01-02 03:04:05.123456"),
])
def test_timestamp(value, expected):
  assert fetch_value("TIMESTAMP", jpype.java.sql.Timestamp.valueOf(value)) == expected

def test_other_types():
  assert fetch_value("DATE", jpype.java.sql.Date.valueOf("2024-01-02")) == "2024-01-02"
  assert fetch_value("TIME", jpype.java.sql.Time.valueOf("03:04:05")) == "03:04:05"
  assert fetch_value("DECIMAL", jpype.java.math.BigDecimal("1.25")) == 1.25
  assert fetch_value("DECIMAL", jpype.java.math.BigDecimal("7")) == 7
  assert fetch_value("BOOLEAN", True) == 1
  assert fetch_value("DOUBLE", 1.5) == 1.5

@pytest.mark.parametrize("type_name", ["VARCHAR", "INTEGER", "TIMESTAMP", "DATE", "TIME", "DECIMAL"])
def test_null(type_name):
  assert fetch_value(type_name, None) is None

def test_values_from_ticks():
  moment = datetime.datetime(2024, 1, 2, 3, 4, 5)
  ticks = time.mktime(moment.timetuple())

  assert timbr_jdbapi.DateFromTicks(ticks) == "2024-01-02"
  assert timbr_jdbapi.TimeFromTicks(ticks) == "03:04:05"
  assert timbr_jdbapi.TimestampFromTicks(ticks) == "2024-01-02 03:04:05"
