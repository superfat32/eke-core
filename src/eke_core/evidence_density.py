"""Lossless packing of authorized source pages."""
from collections import defaultdict
from difflib import SequenceMatcher
import re

from .tokens import wire, _text_tokens


NOTE = (' evidence 中 manual_ref 继承 manual_defaults 的共同字段。text_parts 依次组成该页原文，'
        '其中 same_lines 为[同手册原文记录ID,起始行,结束行]，行号从1起且包含两端。'
        '仅复用所指文字，型号、表头、工况及引文出处均按当前页判断。')
SHARED = ('title', 'channels', 'model_terms', 'verified_quotes')
MIN_CHARS = 220
# Bound diff work on unusually long pages; complete source text stays inline.
MAX_DIFF_LINES = 350
MAX_DONORS = 16
PAGE_ID = re.compile(r'([0-9a-f]{20,64})-pdf-[0-9]+\Z')


def manual_id(card):
    match = PAGE_ID.fullmatch(card['record_id'])
    return match[1] if match else None


def shared_fields(cards):
    groups = defaultdict(list)
    for card in cards:
        if manual_id(card):
            groups[manual_id(card)].append(card)
    result = {}
    for key, group in groups.items():
        if len(group) < 2:
            continue
        common = {name:group[0][name] for name in SHARED if name in group[0]
                  and all(name in c and c[name] == group[0][name] for c in group)}
        if common:
            result[key] = common
    return result


def repeated_parts(lines, donors, min_chars=MIN_CHARS):
    """Reuse only whole contiguous lines of a literal earlier page. No chains."""
    runs = []
    for rid, other in donors:
        for start, old, count in SequenceMatcher(None, lines, other, autojunk=False).get_matching_blocks():
            block = ''.join(lines[start:start + count])
            if len(block) >= min_chars and '\n[…]\n' not in block:
                runs.append((start, start + count, rid, old))
    pos = 0
    parts = []
    for start, end, rid, old in sorted(runs, key=lambda r:(r[0], -r[1])):
        if start < pos:
            continue
        if pos < start:
            parts.append(''.join(lines[pos:start]))
        parts.append({'same_lines':[rid, old + 1, old + end - start]})
        pos = end
    if not parts:
        return None
    if pos < len(lines):
        parts.append(''.join(lines[pos:]))
    return parts


def expand(packet):
    if 'density_format' not in packet:
        return packet
    if packet['density_format'] != 1:
        raise ValueError('Unknown evidence encoding')
    originals = {}
    cards = []
    for src in packet['evidence']:
        card = dict(src)
        if 'manual_ref' in card:
            card.update(packet['manual_defaults'][card.pop('manual_ref')])
        if 'text_parts' in card:
            pieces = []
            for part in card.pop('text_parts'):
                if isinstance(part, str):
                    pieces.append(part)
                    continue
                rid, lo, hi = part['same_lines']
                source, lines = originals[rid]
                if source != manual_id(card) or not 1 <= lo <= hi <= len(lines):
                    raise ValueError('Invalid evidence source or line range')
                pieces.extend(lines[lo - 1:hi])
            card['text'] = ''.join(pieces)
        else:
            originals[card['record_id']] = (manual_id(card), card['text'].splitlines(keepends=True))
        cards.append(card)
    return {**{k:v for k,v in packet.items() if k not in ('density_format','manual_defaults')},
            'evidence':cards}


def prepare(packet, instruction):
    cards = packet.get('evidence', [])
    if (len(cards) < 2 or 'density_format' in packet or 'manual_defaults' in packet
            or any(not isinstance(c.get('record_id'), str) or not isinstance(c.get('text'), str)
                   or 'text_parts' in c or 'manual_ref' in c for c in cards)
            or len({c['record_id'] for c in cards}) != len(cards)):
        return instruction, packet
    defaults = shared_fields(cards)
    refs = {key:f'M{i}' for i,key in enumerate(defaults,1)}
    donors = defaultdict(list)
    packed = []
    for i, src in enumerate(cards):
        key = manual_id(src)
        card = dict(src)
        if key in defaults:
            for field in defaults[key]:
                del card[field]
            card['manual_ref'] = refs[key]
        lines = src['text'].splitlines(keepends=True)
        # Keep the three highest-ranked records directly readable, even for identical text.
        eligible = bool(key and len(lines) <= MAX_DIFF_LINES)
        parts = repeated_parts(lines, donors[key]) if eligible and i >= 3 else None
        if parts:
            del card['text']
            card['text_parts'] = parts
        elif eligible and len(donors[key]) < MAX_DONORS:
            donors[key].append((src['record_id'], lines))
        packed.append(card)
    result = {'question':packet['question'], 'topics':packet['topics']}
    if packet.get('source_readings'):
        result['source_readings'] = packet['source_readings']
    result.update(density_format=1, manual_defaults={refs[k]:v for k,v in defaults.items()})
    result.update(packet)
    result['evidence'] = packed
    if expand(result) != packet:
        raise ValueError('Evidence packet did not round-trip')
    if _text_tokens(wire(result)) + _text_tokens(NOTE) >= _text_tokens(wire(packet)):
        return instruction, packet
    return instruction + NOTE, result
