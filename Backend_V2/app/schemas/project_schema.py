from pydantic import BaseModel
from typing import Optional


class ProjectCreate(BaseModel):
    project_name: str
    description: Optional[str] = None


class ProjectUpdate(BaseModel):
    project_name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class ProjectResponse(BaseModel):
    id: int
    project_name: str
    description: Optional[str] = None
    status: str

    class Config:
        from_attributes = True