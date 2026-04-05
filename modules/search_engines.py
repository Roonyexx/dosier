from typing import Optional
import warnings

try:
    from ddgs import DDGS
except ImportError:
    # Backward compatibility for environments with the old package.
    from duckduckgo_search import DDGS

from core.models import Person, SearchResultItem
from modules.base import BaseSearchModule

class SearchEngineModule(BaseSearchModule):
    def search(self, name: str, city: Optional[str] = None) -> Person:
        person = Person(name=name)
        query = f'"{name}"'
        if city:
            query += f' "{city}"'
            
        try:
            warnings.filterwarnings(
                "ignore",
                message="This package (`duckduckgo_search`) has been renamed to `ddgs`!",
            )
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=5))
                for res in results:
                    person.links.append(res.get('href', ''))
                    person.findings.append(SearchResultItem(
                        source="DuckDuckGo",
                        url=res.get('href', ''),
                        title=res.get('title', ''),
                        snippet=res.get('body', '')
                    ))
        except Exception as e:
            pass
            
        return person
