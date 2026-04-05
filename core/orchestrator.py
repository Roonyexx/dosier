import importlib
import inspect
import pkgutil
from typing import Optional

from core.models import Dossier, Person
from modules.base import BaseSearchModule
import modules

class Orchestrator:
    def __init__(self):
        self.search_modules = []
        self._load_modules()

    def _load_modules(self):
        # Dynamically load all classes extending BaseSearchModule in the modules package
        package = modules
        prefix = package.__name__ + "."
        
        for importer, modname, ispkg in pkgutil.iter_modules(package.__path__, prefix):
            module = importlib.import_module(modname)
            for name, obj in inspect.getmembers(module, inspect.isclass):
                if issubclass(obj, BaseSearchModule) and obj is not BaseSearchModule:
                    self.search_modules.append(obj())
                    
    def run(self, name: str, city: Optional[str] = None) -> Dossier:
        dossier = Dossier(query_name=name, query_city=city)
        merged_person = Person(name=name)
        
        for search_module in self.search_modules:
            try:
                person = search_module.search(name, city)
                if person.city and not merged_person.city:
                    merged_person.city = person.city
                if person.country and not merged_person.country:
                    merged_person.country = person.country
                if person.hometown and not merged_person.hometown:
                    merged_person.hometown = person.hometown
                if person.gender and not merged_person.gender:
                    merged_person.gender = person.gender
                if person.birth_date and not merged_person.birth_date:
                    merged_person.birth_date = person.birth_date
                if person.age is not None and merged_person.age is None:
                    merged_person.age = person.age

                merged_person.links.extend(person.links)
                merged_person.workplaces.extend(person.workplaces)
                merged_person.findings.extend(person.findings)
            except Exception as e:
                pass
                
        # Remove duplicates while preserving order via dict to prevent unhashable errs if simple types, but strings are hashable:
        merged_person.links = list(dict.fromkeys(merged_person.links))
        merged_person.workplaces = list(dict.fromkeys(merged_person.workplaces))
        unique_findings = []
        finding_keys = set()
        for finding in merged_person.findings:
            key = (finding.source, finding.url, finding.title, finding.snippet)
            if key not in finding_keys:
                finding_keys.add(key)
                unique_findings.append(finding)
        merged_person.findings = unique_findings
        
        dossier.persons.append(merged_person)
        return dossier
