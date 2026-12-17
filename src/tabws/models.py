from pydantic import BaseModel, ConfigDict, Field


class Tab(BaseModel):
    """One tab, as sent by the extension or loaded from the database."""
    model_config = ConfigDict(populate_by_name=True)  # accept window_id too

    window_id: int = Field(alias="windowId")
    index: int
    url: str
    title: str = ""
    active: bool
    pinned: bool
    incognito: bool = False
