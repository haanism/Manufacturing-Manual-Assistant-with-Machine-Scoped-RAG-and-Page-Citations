from django.core.management.base import BaseCommand
from ai_pipeline.ingestion import ingest_from_index_csv

class Command(BaseCommand):
    help = 'Ingests equipment manual PDFs using PyMuPDF and Google GenAI embeddings'

    def add_arguments(self, parser):
        parser.add_argument('--csv', type=str, help='Path to machine_manual_index.csv', default=None)
        parser.add_argument('--manuals', type=str, help='Path to directory containing PDF manuals', default=None)

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("Starting PyMuPDF manual ingestion..."))
        try:
            results = ingest_from_index_csv(csv_path=options.get('csv'), manuals_dir=options.get('manuals'))
            self.stdout.write(self.style.SUCCESS(f"Successfully processed {len(results)} manuals!"))
            for r in results:
                self.stdout.write(
                    f"  [+] Machine {r['machine_id']}: {r['document_id']} (Rev {r['revision']}) -> {r['chunks_count']} pages indexed"
                )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Ingestion failed: {e}"))
            raise e
