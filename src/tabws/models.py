from pydantic import BaseModel, Field


class Tab(BaseModel):
    """One open tab, validated from the extension's JSON."""
    id: int
    window_id: int = Field(alias="windowId")
    index: int
    url: str
    title: str = ""
    active: bool
    pinned: bool
