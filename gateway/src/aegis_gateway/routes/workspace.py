"""
Workspace Routes — read/write workspace markdown files.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

router = APIRouter(prefix="/workspace", tags=["workspace"])

WORKSPACE = Path.home() / ".aegis" / "workspace"


class WorkspaceFileUpdate(BaseModel):
    content: str


@router.get("/files/{path:path}")
async def workspace_read(path: str):
    """Read a workspace file (e.g. IDENTITY.md, SOUL.md)."""
    file_path = WORKSPACE / path
    if not file_path.exists() or ".." in path:
        raise HTTPException(status_code=404, detail="File not found")
    return {"path": path, "content": file_path.read_text()}


@router.put("/files/{path:path}")
async def workspace_write(path: str, payload: WorkspaceFileUpdate):
    """Write/update a workspace file."""
    file_path = WORKSPACE / path
    if ".." in path:
        raise HTTPException(status_code=403, detail="Forbidden")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(payload.content)
    return {"path": path, "size": len(payload.content)}


@router.get("/files/")
async def workspace_list():
    """List all workspace files."""
    if not WORKSPACE.exists():
        return {"files": []}

    files = []
    for f in sorted(WORKSPACE.rglob("*")):
        if f.is_file() and not f.name.startswith("."):
            rel = f.relative_to(WORKSPACE)
            files.append({
                "path": str(rel),
                "size": f.stat().st_size,
            })
    return {"files": files}
