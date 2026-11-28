"""Field task / activity calendar router.

Endpoints:
  GET  /api/fields/{field_id}/tasks          — list tasks
  POST /api/fields/{field_id}/tasks          — create task
  PATCH /api/fields/{field_id}/tasks/{id}    — update task (title/done/due_date)
  DELETE /api/fields/{field_id}/tasks/{id}   — delete task
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import get_current_user, get_current_user_optional
from ..database import get_db
from ..models import FieldTask
from ..schemas import TaskCreate, TaskOut, TaskUpdate
from .health import _owned_field

router = APIRouter(prefix="/api/fields/{field_id}/tasks", tags=["tasks"])


@router.get("", response_model=List[TaskOut])
def list_tasks(
    field_id: int,
    done: Optional[bool] = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return tasks for *field_id* owned by the current user, optionally filtered by *done*."""
    field = _owned_field(field_id, user, db)
    q = db.query(FieldTask).filter(FieldTask.field_id == field.id)
    if done is not None:
        q = q.filter(FieldTask.done == done)
    return q.order_by(FieldTask.due_date.asc().nullslast(), FieldTask.created_at.asc()).all()


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    field_id: int,
    body: TaskCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Create a new task for *field_id*."""
    field = _owned_field(field_id, user, db)
    task = FieldTask(
        title=body.title,
        description=body.description,
        due_date=body.due_date,
        done=False,
        field_id=field.id,
        created_at=datetime.utcnow(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    field_id: int,
    task_id: int,
    body: TaskUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Partially update a task (title, description, due_date, done)."""
    field = _owned_field(field_id, user, db)
    task: Optional[FieldTask] = (
        db.query(FieldTask)
        .filter(FieldTask.id == task_id, FieldTask.field_id == field.id)
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(task, key, val)
    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    field_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Delete a task permanently."""
    field = _owned_field(field_id, user, db)
    task: Optional[FieldTask] = (
        db.query(FieldTask)
        .filter(FieldTask.id == task_id, FieldTask.field_id == field.id)
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
