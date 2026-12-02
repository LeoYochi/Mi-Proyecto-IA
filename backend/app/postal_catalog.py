import csv
from pathlib import Path
from sqlalchemy import insert, select
from .database import SessionLocal
from .models import State, Municipality, PostalCode, Colony


def import_catalog(path: Path):
    """Importa el TXT oficial de SEPOMEX; conserva IDs y evita duplicados."""
    raw = path.read_bytes()
    try: content = raw.decode('utf-8-sig')
    except UnicodeDecodeError: content = raw.decode('cp1252')
    lines = content.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith('d_codigo|'))
    rows = list(csv.DictReader(lines[start:], delimiter='|'))
    with SessionLocal.begin() as db:
        states = {r['c_estado'].zfill(2): r['d_estado'] for r in rows}
        existing = set(db.scalars(select(State.id)))
        for key, name in states.items():
            if key not in existing: db.add(State(id=key, name=name))
        db.flush()
        municipalities = {(r['c_estado'].zfill(2), r['c_mnpio'].zfill(3)): r['D_mnpio'] for r in rows}
        existing = {(m.state_id, m.code): m.id for m in db.scalars(select(Municipality))}
        for (state, code), name in municipalities.items():
            if (state, code) not in existing: db.add(Municipality(state_id=state, code=code, name=name))
        db.flush()
        municipalities = {(m.state_id, m.code): m.id for m in db.scalars(select(Municipality))}
        codes = {r['d_codigo'].zfill(5) for r in rows} - set(db.scalars(select(PostalCode.code)))
        if codes: db.execute(insert(PostalCode), [{'code': c} for c in codes])
        existing = set(db.execute(select(Colony.postal_code, Colony.municipality_id, Colony.source_id)))
        batch = []
        for r in rows:
            cp = r['d_codigo'].zfill(5)
            municipality = municipalities[(r['c_estado'].zfill(2), r['c_mnpio'].zfill(3))]
            key = (cp, municipality, r['id_asenta_cpcons'])
            if key in existing: continue
            existing.add(key)
            batch.append(dict(postal_code=cp, municipality_id=municipality, source_id=key[2], name=r['d_asenta']))
            if len(batch) == 1000: db.execute(insert(Colony), batch); batch.clear()
        if batch: db.execute(insert(Colony), batch)
    print(f'Catálogo importado: {len(rows)} asentamientos procesados')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Importar TXT oficial SEPOMEX')
    parser.add_argument('archivo', type=Path)
    import_catalog(parser.parse_args().archivo)
