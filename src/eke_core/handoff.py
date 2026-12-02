"""Build a source-bounded evidence packet that a caller can send to its chosen model."""
from . import compiled_facts, packing, routing
from .tokens import _text_tokens, wire


def prepare(index, question, topics, *, sources, terms=None, fact_db=None,
            relations=(), relationship=False, live=False, limit=8, axes=routing.AXES):
    if not topics or len(set(topics.values())) != len(topics):
        raise ValueError("Supply distinct subquestions with stable IDs")
    sources = frozenset(sources)
    terms = terms or {}
    cards, ids, documents, per_topic = {}, {}, {}, {}
    for tag, topic in topics.items():
        query = " ".join((topic, *terms.get(tag, ())))
        hits = index.search(query, sources=sources, limit=limit)
        per_topic[tag] = hits
        ids[topic] = [hit["record_id"] for hit in hits]
        documents[tag] = {hit["source_hash"] for hit in hits}
        for hit in hits:
            cards.setdefault(hit["record_id"], hit)
    packet = dict(question=question, topics=dict(topics), evidence=list(cards.values()),
                  evidence_by_topic=ids)
    trace = []
    def audit(stage, action, detail, usage, changes, started):
        trace.append({"stage": stage, "detail": detail})
    if fact_db is not None:
        packet = compiled_facts.attach(fact_db, packet, packet, terms, sources, audit)
    decision = routing.route(topics, terms, documents,
                               packet.get("engineering_fact_navigation", {}),
                               relationship=relationship, live=live, axes=axes)
    if decision["active"]:
        authorized = [edge for edge in relations if edge.get("document_hash") in sources]
        packet, selection = routing.select(packet, topics, terms, decision, authorized,
            lambda body: _text_tokens(wire(body)), constrain=True, axes=axes, source_cards=per_topic)
        trace.append({"stage": "graph_selection", "detail": selection})
    instruction = "Answer each subquestion using its cited source pages."
    if live:
        packet["evidence_status"] = "requires_live_data"
        instruction += " Current state is unknown. Cite manual values only as specifications and request an observation."
    system, packed = packing.prepare(packet, instruction)
    return {"messages": [{"role":"system","content":system},{"role":"user","content":wire(packed)}],
            "packet":packet, "route":decision, "trace":trace}
