"""Skill execution log store, backed by SQLite (async via aiosqlite).

Logging runs on the SQLite worker, never on the control path, and a failed log
write must not break safety stop logic (the engine swallows log errors).
"""

import aiosqlite

from ..core import ErrorCode
from .models import ExecutionStatus, SkillExecution


class SkillExecutionLogStore:
    def __init__(self, path: str = ":memory:") -> None:
        self._path = path
        self._db: aiosqlite.Connection | None = None

    async def _ensure(self) -> aiosqlite.Connection:
        if self._db is None:
            self._db = await aiosqlite.connect(self._path)
            await self._db.execute(
                """
                CREATE TABLE IF NOT EXISTS skill_executions (
                    execution_id TEXT PRIMARY KEY,
                    robot_id TEXT,
                    skill_id TEXT,
                    skill_version TEXT,
                    start_time_ms INTEGER,
                    end_time_ms INTEGER,
                    execution_status TEXT,
                    error_code INTEGER,
                    error_message TEXT
                )
                """
            )
            await self._db.commit()
        return self._db

    async def record(self, execution: SkillExecution) -> None:
        db = await self._ensure()
        await db.execute(
            """
            INSERT OR REPLACE INTO skill_executions
            (execution_id, robot_id, skill_id, skill_version, start_time_ms,
             end_time_ms, execution_status, error_code, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                execution.execution_id,
                execution.robot_id,
                execution.skill_id,
                execution.skill_version,
                execution.start_time_ms,
                execution.end_time_ms,
                execution.status.value,
                int(execution.error_code) if execution.error_code is not None else None,
                execution.error_message,
            ),
        )
        await db.commit()

    async def query(self, robot_id: str | None = None) -> list[SkillExecution]:
        db = await self._ensure()
        if robot_id is None:
            cursor = await db.execute(
                "SELECT * FROM skill_executions ORDER BY start_time_ms"
            )
        else:
            cursor = await db.execute(
                "SELECT * FROM skill_executions WHERE robot_id = ? ORDER BY start_time_ms",
                (robot_id,),
            )
        rows = await cursor.fetchall()
        return [
            SkillExecution(
                execution_id=row[0],
                robot_id=row[1],
                skill_id=row[2],
                skill_version=row[3],
                start_time_ms=row[4],
                end_time_ms=row[5],
                status=ExecutionStatus(row[6]),
                error_code=ErrorCode(row[7]) if row[7] is not None else None,
                error_message=row[8],
            )
            for row in rows
        ]

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None
