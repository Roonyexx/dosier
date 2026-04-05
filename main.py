import argparse
from core.orchestrator import Orchestrator
from core.exporter import Exporter

def main():
    parser = argparse.ArgumentParser(description="OSINT Dossier Generator")
    parser.add_argument("--name", type=str, required=True, help="Имя и Фамилия для поиска")
    parser.add_argument("--city", type=str, help="Город поиска (опционально)")
    parser.add_argument("--output", type=str, help="Файл для сохранения JSON (опционально)")
    
    args = parser.parse_args()
    
    print(f"Запуск сбора информации о: {args.name}" + (f" в городе {args.city}" if args.city else ""))
    
    orchestrator = Orchestrator()
    dossier = orchestrator.run(args.name, args.city)
    
    Exporter.print_console(dossier)
    
    if args.output:
        Exporter.export_json(dossier, args.output)
        print(f"\nРезультаты сохранены в: {args.output}")

if __name__ == "__main__":
    main()