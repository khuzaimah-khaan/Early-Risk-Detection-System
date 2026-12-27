from pydantic import BaseModel, Field
from typing import Optional


class ProjectCreate(BaseModel):
    project_name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)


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