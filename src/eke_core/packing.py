"""Reversible evidence packing with literal citations."""
from collections import defaultdict
from copy import deepcopy
import re

from . import evidence_density as pages
from .tokens import wire, _text_tokens


NAV_NOTE = (' bindings 中的 quote_lines 指同一 id 正文从第几行到第几行（含两端）；'
            'atoms 列出同一来源、同一内容的多个内部索引号。辅助候选只作导航。')
LAYOUT_NOTE = (' tail_defaults 指第4条起省略的字段：rank 是本包顺序（从1起），'
               'location 是 record_id 末段的 PDF 页号。引用仍用完整 record_id。')
EDGE = re.compile(r'copyright|all rights reserved|hardware description|user manual|'
                  r'product documentation|alarm reference|\bissue\s+(?:\d|draft)', re.I)


def size(value):
    return _text_tokens(wire(value))


def literal_range(text, quote):
    if not isinstance(quote,str) or len(quote) < 120 or not quote.strip():
        return None
    start = text.find(quote)
    end = start + len(quote)
    if (start < 0 or text.find(quote,start+1) >= 0
            or start and text[start-1] != '\n'
            or end < len(text) and text[end] not in '\r\n'
            or quote.endswith(('\r','\n'))):
        return None
    return [text.count('\n',0,start)+1, text.count('\n',0,end)+1]


def quote_at(text, bounds):
    lo, hi = bounds
    lines = text.split('\n')
    if not 1 <= lo <= hi <= len(lines):
        raise ValueError('Invalid navigation range')
    return '\n'.join(lines[lo-1:hi]).removesuffix('\r')


def pack_bindings(bindings, literal):
    if not isinstance(bindings,dict):
        return bindings,False
    result = {}
    changed = False
    for topic, binding in bindings.items():
        if not isinstance(binding,dict) or not isinstance(binding.get('references'),list):
            result[topic] = binding
            continue
        refs = binding['references']
        if any(not isinstance(r,dict) or 'quote_lines' in r or 'atoms' in r for r in refs):
            return bindings,False
        packed = []
        previous = None
        for ref in refs:
            fields = {k:v for k,v in ref.items() if k != 'atom'}
            if 'atom' in ref and previous == fields:
                last = packed[-1]
                if 'atoms' not in last:
                    last['atoms'] = [last.pop('atom')]
                last['atoms'].append(ref['atom'])
                changed = True
                continue
            previous = fields if 'atom' in ref else None
            item = dict(ref)
            text = literal.get(ref.get('id'))
            if text and ref.get('status') == '辅助候选':
                bounds = literal_range(text, ref.get('quote'))
                if bounds and quote_at(text,bounds) == ref['quote']:
                    del item['quote']
                    item['quote_lines'] = bounds
                    changed = True
            packed.append(item)
        result[topic] = dict(binding,references=packed)
    return result,changed


def expand(packet):
    restored = pages.expand(packet)
    if 'tail_defaults' in restored:
        restored = dict(restored)
        fields = restored.pop('tail_defaults')
        cards = list(restored['evidence'])
        for i in range(3,len(cards)):
            card = dict(cards[i])
            for key in fields:
                card[key] = tail_value(key,i,card)
            cards[i] = card
        restored['evidence'] = cards
    if 'density_navigation' not in restored:
        return restored
    if restored['density_navigation'] != 1:
        raise ValueError('Unknown navigation format')
    result = dict(restored)
    del result['density_navigation']
    bindings = deepcopy(result['bindings'])
    by_id = {c['record_id']:c['text'] for c in result['evidence']}
    for binding in bindings.values():
        if not isinstance(binding,dict) or not isinstance(binding.get('references'),list):
            continue
        out = []
        for ref in binding['references']:
            if 'quote_lines' in ref:
                ref['quote'] = quote_at(by_id[ref['id']],ref.pop('quote_lines'))
            if 'atoms' in ref:
                atoms = ref.pop('atoms')
                out.extend(dict(ref,atom=a) for a in atoms)
            else:
                out.append(ref)
        binding['references'] = out
    result['bindings'] = bindings
    return result


def tail_value(field,i,card):
    if field == 'rank':
        return i+1
    if field == 'location' and pages.manual_id(card):
        return 'PDF 第 '+card['record_id'].rsplit('-',1)[1]+' 页'
    raise ValueError('Unknown page layout')


def factor_layout(packet):
    cards = packet['evidence']
    if len(cards)<=3 or not all(pages.manual_id(c) for c in cards[3:]):
        return packet
    def matches(field,index,card):
        expected = tail_value(field,index,card)
        value = card.get(field)
        return type(value) is type(expected) and value == expected
    fields = [k for k in ('location','rank') if all(matches(k,i,c) for i,c in enumerate(cards[3:],3))]
    if not fields:
        return packet
    tail = [{k:v for k,v in c.items() if k not in fields} for c in cards[3:]]
    return dict(packet,tail_defaults=fields,evidence=cards[:3]+tail)


def refine_cards(originals, packed):
    donors = defaultdict(list)
    result = []
    for i,(src,base) in enumerate(zip(originals,packed)):
        key = pages.manual_id(src)
        lines = src['text'].splitlines(keepends=True)
        card = dict(base)
        card.pop('text_parts',None)
        card['text'] = src['text']
        eligible = key and len(lines) <= pages.MAX_DIFF_LINES
        if eligible and i >= 3:
            pieces = pages.repeated_parts(lines,donors[key],min_chars=64)
            if pieces:
                chosen = []
                pos = 0
                for piece in pieces:
                    if isinstance(piece,str):
                        segment = piece
                        count = len(piece.splitlines(keepends=True))
                    else:
                        _,lo,hi = piece['same_lines']
                        count = hi-lo+1
                        segment = ''.join(lines[pos:pos+count])
                        # Short repeats qualify only at the page edges with publication metadata.
                        near_edge = pos < 4 or pos+count >= len(lines)-4
                        if len(segment)>=pages.MIN_CHARS or (near_edge and EDGE.search(segment)):
                            if size(piece)<size(segment):
                                segment = piece
                    if isinstance(segment,str) and chosen and isinstance(chosen[-1],str):
                        chosen[-1] += segment
                    else:
                        chosen.append(segment)
                    pos += count
                if any(isinstance(p,dict) for p in chosen) and size(chosen)+6<size(src['text']):
                    del card['text']
                    card['text_parts'] = chosen
        if eligible and 'text' in card and len(donors[key]) < pages.MAX_DONORS:
            donors[key].append((src['record_id'],lines))
        result.append(card)
    return result


def prepare(packet,instruction):
    prior_prompt, prior = pages.prepare(packet,instruction)
    orig = packet.get('evidence',[])
    if ('density_navigation' in packet or 'density_format' in packet or 'manual_defaults' in packet or 'tail_defaults' in packet
            or not orig or any(not isinstance(c.get('record_id'),str)
                or not isinstance(c.get('text'),str) or 'text_parts' in c or 'manual_ref' in c for c in orig)
            or len({c['record_id'] for c in orig}) != len(orig)):
        return prior_prompt,prior
    best_prompt,best = prior_prompt, prior
    best_size = _text_tokens(prior_prompt)+size(prior)
    def consider(prompt,candidate):
        nonlocal best_prompt,best,best_size
        n = _text_tokens(prompt)+size(candidate)
        if n < best_size and expand(candidate)==packet:
            best_prompt,best,best_size = prompt,candidate,n
    body = dict(prior,evidence=refine_cards(orig,prior['evidence']))
    if body['evidence']!=prior['evidence']:
        if 'density_format' not in body:
            body.update(density_format=1,manual_defaults={})
        consider(instruction+pages.NOTE,body)
    if packet.get('bindings'):
        literal = {c['record_id']:c['text'] for c in best['evidence'] if 'text' in c}
        bindings, changed = pack_bindings(packet['bindings'],literal)
        if changed:
            consider(best_prompt+NAV_NOTE,dict(best,bindings=bindings,density_navigation=1))
    layout = factor_layout(best)
    if layout is not best:
        consider(best_prompt+LAYOUT_NOTE,layout)
    return best_prompt,best
