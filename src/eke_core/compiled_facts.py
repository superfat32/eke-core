"""Source-aligned navigation for compiled facts with literal page spans."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time

FACT_SCHEMA_VERSION = 1
HANDOFF_FIELDS = ("section", "parameter", "value", "unit", "applicable_model",
                  "applicable_version", "conditions", "exceptions")
TOKENS = re.compile(r'[a-z]{2,}|\d+(?:\.\d+)?')
STOP = set('what does have with the from how much manual about its can specifications gen'.split())
def incompatible(query, text, pairs, *, word=False):
    def contains(term, value):
        return bool(re.search(r'\b' + re.escape(term) + r'\b', value)) if word else term in value
    for left, right in pairs:
        for requested, other in ((left, right), (right, left)):
            if contains(requested, query) and contains(other, text) and not contains(requested, text):
                return True
    return False


def attach(database, packet, body, terms, sources, audit, *, scope_pairs=(), value_pairs=(("minimum", "maximum"),)):
    """Only attach facts whose source and every literal span survived local retrieval."""
    started = time.perf_counter()
    cards = {c['record_id']: c for c in packet['evidence']}
    if not cards:
        return body
    navigation = {}
    trace = {}
    try:
        uri = Path(database).resolve().as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != FACT_SCHEMA_VERSION:
                raise ValueError('compiled index format')
            placeholders = ','.join('?' for _ in cards)
            rows = db.execute('SELECT DISTINCT f.id,f.source,f.data FROM fact f JOIN evidence e ON e.fact=f.id '
                              f'WHERE e.record IN ({placeholders})', tuple(cards))
            candidates = []
            for fid, source, data in rows:
                if source not in sources:
                    continue
                fact = json.loads(data)
                spans = fact['spans']
                if not spans or not all(
                        s['quote'].strip() and s['record_id'] in cards
                        and cards[s['record_id']]['source_hash'] == source
                        and 0 <= s['start'] < s['end'] <= len(cards[s['record_id']]['text'])
                        and cards[s['record_id']]['text'][s['start']:s['end']] == s['quote']
                        for s in spans):
                    continue
                text = ' '.join(s['quote'] for s in spans).lower()
                candidates.append((fid, fact, text, set(TOKENS.findall(text))))
        for tag, topic in packet['topics'].items():
            query = ' '.join([topic, *terms.get(tag, [])]).lower()
            keywords = set(TOKENS.findall(query)) - STOP
            allowed = packet.get('evidence_by_topic', {}).get(topic)
            ranked = []
            for fid, fact, text, words in candidates:
                if isinstance(allowed, list) and any(s['record_id'] not in allowed for s in fact['spans']):
                    continue
                if incompatible(query, fact['section'].lower(), scope_pairs) or incompatible(query, text, value_pairs, word=True):
                    continue
                overlap = keywords & words
                if any(len(t) > 2 and t.isalpha() for t in overlap):
                    score = sum(map(len, overlap)) / (1 + len(text) / 650)
                    ranked.append((-score, fid, fact))
            seen = set()
            for _, fid, fact in sorted(ranked, key=lambda row: row[:2]):
                positions = tuple((s['record_id'], s['start'], s['end']) for s in fact['spans'])
                if positions in seen:
                    continue
                seen.add(positions)
                trace.setdefault(tag, []).append(fid)
                navigation.setdefault(tag, []).append({
                    **{k: fact[k] for k in HANDOFF_FIELDS if k in fact and
                       (fact[k] is None or isinstance(fact[k], (str, int, float)))},
                    'spans': [{'record_id': s['record_id'], 'quote': s['quote']} for s in fact['spans']]
                })
                if len(seen) == 4:
                    break
    except (sqlite3.Error, OSError, TypeError, AttributeError, KeyError, ValueError) as exc:
        audit('fact_lookup', 'source_document', {'fallback': type(exc).__name__},
              {'schema_version': FACT_SCHEMA_VERSION}, 0, started)
        return body
    audit('fact_lookup', 'source_document', {'by_topic': trace},
          {'schema_version': FACT_SCHEMA_VERSION}, sum(map(len, trace.values())), started)
    return {**body, 'engineering_fact_navigation': navigation} if navigation else body
