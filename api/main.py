from core.schemas import SnapshotCreate, SnapshotOut
from fastapi import FastAPI
from datetime import datetime, timezone
app = FastAPI()
snapshots: list[SnapshotOut] = []
@app.get('/health')
def health():
    return {"status": "ok"}   

@app.post('/snapshots', status_code=201)
def create_snapshots(payload: SnapshotCreate): 
    snap = SnapshotOut(id = len(snapshots) + 1,
    created_at=datetime.now(timezone.utc), project_name=payload.project_name, note= payload.note, tabs =payload.tabs,git = payload.git)
    snapshots.append(snap)
    return snap
    

@app.get("/snapshots") 
def view_snapshots():
    return snapshots   
