from pydantic import BaseModel
from datetime import datetime

class TabItem(BaseModel):
    url: str
    title: str

class GitState(BaseModel): 
    branch: str
    head_commit: str
    status_summary: str
    recent_commits: list[str] = []
    stash_count: int = 0

class SnapshotCreate(BaseModel):
    project_name: str    
    note: str | None = None
    tabs: list[TabItem] = []
    git: GitState | None = None

class SnapshotOut(SnapshotCreate): 
    id: int
    created_at: datetime    