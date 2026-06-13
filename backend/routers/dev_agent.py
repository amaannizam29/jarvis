"""Dev Agent API endpoints."""
import os
from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/dev-agent", tags=["dev-agent"])


class BuildRequest(BaseModel):
    description: str = Field(..., min_length=10)
    language: str = "python"


@router.post("/build")
async def build_project(body: BuildRequest):
    """Build a complete project from a description. Returns file list + zip download URL."""
    from agents.dev_agent import build_project
    result = await build_project(body.description, body.language)
    if "error" in result:
        return result
    # Return the metadata; client downloads the zip separately
    return {
        "project_name": result["project_name"],
        "description": result["description"],
        "files": result["files_created"],
        "run_command": result["run_command"],
        "install_command": result["install_command"],
        "elapsed_s": result["elapsed_s"],
        "download_url": f"/dev-agent/download/{result['project_name']}",
        "zip_path": result["zip_path"],  # frontend uses this directly
    }


@router.get("/download/{project_name}")
async def download_project(project_name: str, zip_path: str):
    """Serve the built project zip. zip_path is returned from /build."""
    if not os.path.isfile(zip_path):
        return {"error": "zip not found — build first or path expired"}
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"{project_name}.zip",
    )
