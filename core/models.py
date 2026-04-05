from pydantic import BaseModel, Field
from typing import List, Optional

class SearchResultItem(BaseModel):
    source: str
    url: str
    title: str = ""
    snippet: str = ""

class Person(BaseModel):
    name: str
    city: Optional[str] = None
    country: Optional[str] = None
    hometown: Optional[str] = None
    gender: Optional[str] = None
    birth_date: Optional[str] = None
    age: Optional[int] = None
    links: List[str] = Field(default_factory=list)
    workplaces: List[str] = Field(default_factory=list)
    findings: List[SearchResultItem] = Field(default_factory=list)

class Dossier(BaseModel):
    query_name: str
    query_city: Optional[str] = None
    persons: List[Person] = Field(default_factory=list)
