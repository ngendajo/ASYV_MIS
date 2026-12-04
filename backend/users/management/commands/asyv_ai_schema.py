"""Build a local developer schema catalog using Django introspection."""
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from users.asyv_schema import build_catalog, search_concepts

class Command(BaseCommand):
    help = 'Inspect allowlisted ASYV reporting tables; no row data or database changes.'
    def add_arguments(self, parser):
        parser.add_argument('--output', default='ASYV_AI_SCHEMA_CATALOG.json')
        parser.add_argument('--question', default='')
    def handle(self, *args, **options):
        if connection.vendor != 'postgresql':
            raise CommandError('This catalog expects PostgreSQL.')
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION READ ONLY')
                cursor.execute("SET LOCAL statement_timeout = '10s'")
            catalog = build_catalog(connection)
        path = Path(options['output'])
        # Exclusive creation prevents overwriting an existing catalog or other file.
        try:
            with path.open('x', encoding='utf-8') as f:
                json.dump(catalog, f, indent=2, ensure_ascii=False)
        except FileExistsError:
            raise CommandError('Output exists; specify a new --output filename.')
        self.stdout.write(f"Catalog: {len(catalog['tables'])} tables, {len(catalog['concepts'])} concepts; {sum(len(v['relationships']) for v in catalog['tables'].values())} relationships")
        missing = sorted({t for v in catalog['concepts'].values() for t in v['missing_tables']})
        self.stdout.write('Missing expected tables: '+(', '.join(missing) if missing else 'none'))
        self.stdout.write(str(path.resolve()))
        if options['question']:
            self.stdout.write('Concept candidates (metadata only): '+', '.join(search_concepts(options['question'])))
