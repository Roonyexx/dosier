import json
from core.models import Dossier

class Exporter:
    @staticmethod
    def export_json(dossier: Dossier, filename: str):
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(dossier.model_dump(), f, ensure_ascii=False, indent=4)
            
    @staticmethod
    def print_console(dossier: Dossier):
        print("==============================")
        print(f"ДОСЬЕ: {dossier.query_name}")
        if dossier.query_city:
            print(f"Город: {dossier.query_city}")
        print("==============================\n")
        
        for i, person in enumerate(dossier.persons, 1):
            print(f"--- Найденная персона #{i} ---")
            print(f"Имя: {person.name}")
            if person.gender:
                print(f"Пол: {person.gender}")
            if person.age is not None:
                print(f"Возраст: {person.age}")
            if person.birth_date:
                print(f"Дата рождения: {person.birth_date}")
            if person.city:
                print(f"Город: {person.city}")
            if person.country:
                print(f"Страна: {person.country}")
            if person.hometown:
                print(f"Родной город: {person.hometown}")

            print(f"Возможные места работы ({len(person.workplaces)}):")
            for wp in person.workplaces:
                print(f"  - {wp}")
                
            print(f"\nСсылки ({len(person.links)}):")
            for link in person.links:
                print(f"  - {link}")
                
            print(f"\nУпоминания / Находки ({len(person.findings)}):")
            for finding in person.findings:
                print(f"  [{finding.source}] {finding.title}")
                print(f"  URL: {finding.url}")
                print(f"  Snippet: {finding.snippet[:150]}...\n")
