"""
FastAPI ToDo List API
--------------------
Simple CRUD web application for managing todo items.
Uses SQLite for local persistence and follows PEP-8 style.
"""

import sqlite3
from contextlib import asynccontextmanager, contextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

try:
    from fastapi_mcp import FastApiMCP
except ImportError:
    FastApiMCP = None  # optional: MCP only when fastapi-mcp is installed

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DB_PATH = "todos.db"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run startup (init DB) and optionally shutdown logic."""
    init_db()
    yield


app = FastAPI(title="ToDo API", version="1.0.0", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Pydantic models for request/response validation
# ---------------------------------------------------------------------------
class TodoCreate(BaseModel):
    """Schema for creating a new todo."""

    content: str
    completed: bool = False


class TodoUpdate(BaseModel):
    """Schema for updating an existing todo (all fields optional)."""

    content: Optional[str] = None
    completed: Optional[bool] = None


class TodoResponse(BaseModel):
    """Schema for todo in API responses."""

    todo_id: int
    content: str
    completed: bool


# ---------------------------------------------------------------------------
# Database setup and helpers
# ---------------------------------------------------------------------------
@contextmanager
def get_db():
    """Context manager for SQLite connections; ensures commit/rollback."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the todos table if it does not exist."""
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                todo_id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def row_to_todo(row: sqlite3.Row) -> TodoResponse:
    """Convert a database row to a TodoResponse model."""
    return TodoResponse(
        todo_id=row["todo_id"],
        content=row["content"],
        completed=bool(row["completed"]),
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/")
def root() -> dict:
    """Root route: return a simple welcome message."""
    return {"message": "Welcome to the ToDo API. Use /docs for interactive docs."}


@app.get("/todos", response_model=list[TodoResponse], operation_id="get_all_todos")
def get_all_todos() -> list[TodoResponse]:
    """Return all todo items."""
    with get_db() as conn:
        cur = conn.execute("SELECT todo_id, content, completed FROM todos ORDER BY todo_id")
        rows = cur.fetchall()
    return [row_to_todo(row) for row in rows]


@app.get("/todos/{todo_id}", response_model=TodoResponse, operation_id="get_todo")
def get_todo(todo_id: int) -> TodoResponse:
    """Return a single todo by todo_id. Raises 404 if not found."""
    with get_db() as conn:
        cur = conn.execute(
            "SELECT todo_id, content, completed FROM todos WHERE todo_id = ?",
            (todo_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Todo not found")
    return row_to_todo(row)


@app.post("/todos", response_model=TodoResponse, status_code=201, operation_id="create_todo")
def create_todo(todo: TodoCreate) -> TodoResponse:
    """Create a new todo and return it with its assigned todo_id."""
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO todos (content, completed) VALUES (?, ?)",
            (todo.content, 1 if todo.completed else 0),
        )
        todo_id = cur.lastrowid
    return TodoResponse(
        todo_id=todo_id, content=todo.content, completed=todo.completed
    )


@app.put("/todos/{todo_id}", response_model=TodoResponse, operation_id="update_todo")
def update_todo(todo_id: int, payload: TodoUpdate) -> TodoResponse:
    """Update an existing todo by todo_id. Raises 404 if not found."""
    with get_db() as conn:
        cur = conn.execute(
            "SELECT todo_id, content, completed FROM todos WHERE todo_id = ?",
            (todo_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Todo not found")

    content = payload.content if payload.content is not None else row["content"]
    completed = payload.completed if payload.completed is not None else bool(row["completed"])

    with get_db() as conn:
        conn.execute(
            "UPDATE todos SET content = ?, completed = ? WHERE todo_id = ?",
            (content, 1 if completed else 0, todo_id),
        )
    return TodoResponse(todo_id=todo_id, content=content, completed=completed)


@app.delete("/todos/{todo_id}", operation_id="delete_todo")
def delete_todo(todo_id: int) -> None:
    """Delete a todo by todo_id. Raises 404 if not found."""
    with get_db() as conn:
        cur = conn.execute("DELETE FROM todos WHERE todo_id = ?", (todo_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Todo not found")



if __name__ == "__main__":
    import uvicorn

    if FastApiMCP is not None:
        mcp = FastApiMCP(
            app,
            include_operations=[
                "get_all_todos",
                "get_todo",
                "create_todo",
                "update_todo",
                "delete_todo",
            ],
        )
        mcp.mount_http()
    host, port = "127.0.0.1", 8000
    print(f"Starting server at http://{host}:{port}")
    print(f"API docs: http://{host}:{port}/docs  |  MCP: http://{host}:{port}/mcp")
    uvicorn.run(app, host=host, port=port)

