from abc import ABC, abstractmethod
from typing import Optional

from core.models import Person

class BaseSearchModule(ABC):
    @abstractmethod
    def search(self, name: str, city: Optional[str] = None) -> Person:
        """
        Ищет информацию о человеке и возвращает объект Person.
        """
        pass
