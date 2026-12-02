"""Rank metrics for versioned local engineering judgements; no network or model dependency."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping, Sequence


@dataclass(frozen=True)
class Judgement:
    case_id: str
    query: str
    target: str
    relevance: Mapping[str, int]
    answerable: bool
    group: str
    review_status: str
    filters: Mapping[str, str]

    @classmethod
    def parse(cls, data):
        target = data.get("target", "record")
        if target not in {"record", "document"}:
            raise ValueError("target must be record or document")
        rel = data.get("relevance", {})
        if not isinstance(rel, dict) or any(not isinstance(k, str) or type(v) is not int or not 1<=v<=3
                                            for k,v in rel.items()):
            raise ValueError("relevance must map IDs to grades 1..3")
        if type(data.get("answerable")) is not bool or bool(rel) != data["answerable"]:
            raise ValueError("answerable cases require positive judgements")
        if not all(isinstance(data.get(k),str) and data[k].strip() for k in ("id","query","group","review_status")):
            raise ValueError("missing case identity, text, group or review status")
        filters=data.get("filters",{})
        if not isinstance(filters,dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in filters.items()):
            raise ValueError("invalid filters")
        return cls(data["id"],data["query"],target,rel,data["answerable"],data["group"],data["review_status"],filters)


def ranked_metrics(case: Judgement, ranking: Sequence[str]):
    ids=list(dict.fromkeys(ranking))[:10]
    if not case.answerable:
        return {"abstained": float(not ranking)}
    grades=[case.relevance.get(record,0) for record in ids]
    def dcg(values):
        return sum((2**grade-1)/math.log2(i+2) for i,grade in enumerate(values))
    ideal=sorted(case.relevance.values(),reverse=True)[:10]
    return {"recall@5":sum(v>0 for v in grades[:5])/len(case.relevance),
            "recall@10":sum(v>0 for v in grades)/len(case.relevance),
            "mrr@10":next((1/(i+1) for i,v in enumerate(grades) if v),0.),
            "ndcg@10":dcg(grades)/dcg(ideal)}


def summarize(rows):
    """Keep unavailable backends separate instead of scoring fallback as that backend."""
    groups={}
    for row in rows:
        key=(row["requested"],row["used"],row["group"],row["review_status"])
        groups.setdefault(key,[]).append(row)
    result=[]
    for (requested,used,group,review), group_rows in sorted(groups.items()):
        latency=sorted(row["ms"] for row in group_rows)
        output={"requested":requested,"used":used,"group":group,"review_status":review,
                "n":len(group_rows),"p50_ms":round(latency[math.ceil(len(latency)*.5)-1],3),
                "p95_ms":round(latency[math.ceil(len(latency)*.95)-1],3)}
        for metric in ("recall@5","recall@10","mrr@10","ndcg@10","abstained"):
            values=[row["metrics"][metric] for row in group_rows if metric in row["metrics"]]
            if values:output[metric]=round(sum(values)/len(values),5)
        result.append(output)
    return result
